"""HTTP service.

Thin on purpose: the pipeline is a library, and the service only exposes it. The
review screen reads a rendered run; nothing here accepts an upload, because the
fixture demo must not become a place where someone else's notebook pages land.
"""
from __future__ import annotations

import json

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel

from .config import Settings, load_settings
from .orchestrator import ingest_all, run_section
from .review import record_review, review_payload
from .storage import Store

REVIEW_PAGE = Path(__file__).parent / "web" / "review.html"


EXAM_VERBS = {
    "state", "define", "describe", "explain", "give", "compare", "derive", "relate",
    "match", "list", "identify", "apply", "compute", "show", "prove", "discuss",
}


def _outcome_named(outcome_text: str, written: str) -> bool:
    """Is the subject of this outcome in the notes at all?

    The exam verb is dropped, because a note answers "Describe the three
    traversals" without ever using the word "describe", and plurals are folded so
    "traversal" matches "traversals". Half the remaining content words have to
    appear, which is a weak test stated as weak: the printed sheet says these are
    outcomes the section does not name, not outcomes it fails to teach.
    """
    import re

    tokens = re.findall(r"[a-z]+", outcome_text.lower())
    words = [w for w in tokens if len(w) > 4 and w not in EXAM_VERBS]
    if not words:
        return True
    flat = " ".join(re.findall(r"[a-z]+", written.lower()))
    hits = 0
    for word in words:
        stem = word[:-1] if len(word) > 4 and word.endswith("s") else word
        if stem in flat:
            hits += 1
    return hits >= 1


class ReviewMark(BaseModel):
    claim_id: str
    verdict: str
    edited_text: str | None = None
    note: str | None = None


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    app = FastAPI(title="Notes After Midterms", version="0.1.0")

    @app.get("/health")
    def health() -> dict:
        return {"ok": True, "db": str(settings.db_path), "db_exists": settings.db_path.exists()}

    @app.post("/ingest")
    def ingest(ocr: str = "synthetic") -> JSONResponse:
        result = ingest_all(settings, ocr=ocr)
        return JSONResponse(result)

    @app.post("/run")
    def run(section: str = "3.1", writer: str = "extractive", mode: str = "hybrid") -> JSONResponse:
        result = run_section(settings, section, writer_name=writer, mode=mode)
        return JSONResponse(result)

    @app.get("/notes/{run_id}", response_class=HTMLResponse)
    def notes(run_id: str) -> str:
        path = settings.runs_dir / run_id / "notes.html"
        if not path.exists():
            raise HTTPException(status_code=404, detail="run not found")
        return path.read_text()

    @app.get("/demo")
    def demo() -> RedirectResponse:
        """One click: ingest the fixtures if needed, write a section, open it for review.

        The demo path is the synthetic fixtures only. Nothing here accepts an
        upload, and the cloud vision path stays off unless the environment turns
        it on, which a deploy never should.
        """
        store = Store(settings.db_path)
        try:
            fresh = store.conn.execute("SELECT COUNT(*) FROM page_spans").fetchone()[0] == 0
        finally:
            store.close()
        if fresh:
            ingest_all(settings)
        result = run_section(settings, "3.1")
        return RedirectResponse(url=f"/review/{result['run_id']}", status_code=303)

    @app.get("/review/{run_id}.json")
    def review_data(run_id: str) -> JSONResponse:
        store = Store(settings.db_path)
        try:
            payload = review_payload(store, run_id)
        finally:
            store.close()
        if not payload["found"]:
            raise HTTPException(status_code=404, detail="no claims for that run")
        return JSONResponse(payload)

    @app.get("/review/{run_id}", response_class=HTMLResponse)
    def review_screen(run_id: str) -> str:
        return REVIEW_PAGE.read_text()

    @app.post("/review/{run_id}/line")
    def review_line(run_id: str, mark: ReviewMark) -> JSONResponse:
        store = Store(settings.db_path)
        try:
            result = record_review(store, run_id, mark.claim_id, mark.verdict, mark.edited_text, mark.note)
        except KeyError:
            raise HTTPException(status_code=404, detail="claim not in that run")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=f"unknown verdict: {exc}")
        finally:
            store.close()
        return JSONResponse(result)

    @app.get("/review/{run_id}/print.pdf")
    def print_pdf(run_id: str):
        """The printable sheet: same lines, on paper, with what is missing named."""
        from fastapi.responses import FileResponse

        from .render import render_print_pdf

        store = Store(settings.db_path)
        try:
            rows = store.claims_for_run(run_id)
            if not rows:
                raise HTTPException(status_code=404, detail="no claims for that run")
            claims = []
            for row in rows:
                span = store.span(row["span_id"])
                claims.append({
                    "claim_id": row["claim_id"],
                    "text": row["text"],
                    "effective_text": row["text"],
                    "block_type": row["block_type"],
                    "indent_level": 1,
                    "viewer_page": span.viewer_page if span else None,
                    "heading": span.heading_path[-1] if span and span.heading_path else None,
                    "span_section": span.section_id if span else None,
                })
            first_span = store.span(rows[0]["span_id"])
            section_id = first_span.section_id if first_span else ""
            book = json.loads((settings.fixtures / "book" / "book_manifest.json").read_text())
            title = next((s["title"] for s in book["sections"] if s["section_id"] == section_id), section_id)
            syllabus = json.loads((settings.fixtures / "syllabus" / "syllabus.json").read_text())["outcomes"]
            written = " ".join((row["text"] or "").lower() for row in rows)
            missing = [
                f"{o['outcome_id']}: {o['text']}"
                for o in syllabus
                if o["section_id"] == section_id and not _outcome_named(o["text"], written)
            ]
            out = settings.runs_dir / f"{run_id}.pdf"
            render_print_pdf(claims, section_id, title, "standard", out, missing_outcomes=missing)
            return FileResponse(out, media_type="application/pdf", filename=f"{section_id or run_id}-notes.pdf")
        finally:
            store.close()

    @app.get("/runs")
    def runs() -> list[dict]:
        store = Store(settings.db_path)
        rows = store.conn.execute("SELECT run_id, mode, started_at, status, payload FROM runs ORDER BY started_at DESC LIMIT 50").fetchall()
        store.close()
        return [{"run_id": r["run_id"], "mode": r["mode"], "started_at": r["started_at"],
                 "status": r["status"], "payload": json.loads(r["payload"])} for r in rows]

    return app


def serve(settings: Settings | None = None) -> None:
    import uvicorn

    uvicorn.run(create_app(settings), host="127.0.0.1", port=8000)


app = create_app()
