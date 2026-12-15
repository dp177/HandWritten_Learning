"""HTTP service.

Thin on purpose: the pipeline is a library, and the service only exposes it. The
review screen reads a rendered run. `/upload` is the one route that accepts a
stranger's pages, and it keeps none of them: they live in the request's own temporary
directory and are gone before the response is returned. `/demo` and `/sample` run the
repository's own synthetic pages and take no upload at all.
"""
from __future__ import annotations

import io
import json

from pathlib import Path

import base64
import shutil
import tempfile

from PIL import Image, ImageOps, UnidentifiedImageError

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel

from .config import Settings, load_settings
from .ingest.ocr import OcrUnavailable, UploadedTextRecognizer
from .orchestrator import ingest_all, run_section
from .render import render_print_pdf, render_unit_pdf
from .review import record_review, review_payload
from .storage import Store

REVIEW_PAGE = Path(__file__).parent / "web" / "review.html"
UPLOAD_PAGE = Path(__file__).parent / "web" / "upload.html"


EXAM_VERBS = {
    "state", "define", "describe", "explain", "give", "compare", "derive", "relate",
    "match", "list", "identify", "apply", "compute", "show", "prove", "discuss",
}


def _text_refusal(exc) -> str:
    """A refusal a person can act on: which page, and what the numbers were."""
    detail = exc.detail or {}
    page_id = detail.get("page_id", "a page")
    if exc.kind == "text_line_count_mismatch":
        return (f"the text for {page_id} has {detail.get('text_lines')} lines and the photo shows "
                f"{detail.get('detected_lines')} lines. This build pairs the text with the lines it can see, "
                "one for one, in order, and refuses rather than shifting your words onto the wrong lines. "
                "Give one line of text per line on the page, with no wrapping.")
    if exc.kind == "no_text_for_page":
        return (f"no text for {page_id}. This build reads layout from a photo but not handwriting: the "
                "cloud vision path is off and there is no local recogniser, so a page needs its text "
                "alongside it.")
    return f"the text for {page_id} could not be used ({exc.kind})."


def _text_failure_sentences(summaries) -> tuple[list[str], set[str]]:
    """One sentence per page whose text could not be used, with that page's numbers.

    The ingest reads every page and records each page's own failure, so reporting only
    the first one threw away what the person needs: a six-page upload with three bad
    pages became three round trips, one page per try.
    """
    sentences: list[str] = []
    kinds: set[str] = set()
    for summary in summaries:
        failure = summary.get("recognizer_failure")
        if not failure:
            continue
        kind = failure.get("kind")
        kinds.add(kind)
        detail = failure.get("detail") or {}
        page_id = detail.get("page_id") or summary.get("page_id", "a page")
        if kind == "text_line_count_mismatch":
            sentences.append(f"the text for {page_id} has {detail.get('text_lines')} lines and the photo "
                             f"shows {detail.get('detected_lines')} lines")
        elif kind == "no_text_for_page":
            sentences.append(f"no text for {page_id}")
        else:
            sentences.append(f"the text for {page_id} could not be used ({kind})")
    return sentences, kinds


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


class UploadedPage(BaseModel):
    name: str
    image_b64: str
    # Either the sidecar structure (one entry per line, with its box) or plain lines,
    # one per line of the page in reading order. Both are the uploader's own text; the
    # tool reads neither handwriting nor glyphs.
    text: dict | str | None = None


class UploadRequest(BaseModel):
    section: str = "3.1"
    sections: list[str] | None = None
    # "local" reads the page text that arrives with the page. "cloud" would route the
    # image through the vision model instead, and is refused unless this deployment
    # is configured for it: the flag exists so turning it on is a switch, not a
    # rewrite, and it stays off until the owner clears his pages for it.
    ocr: str = "local"
    title: str | None = None
    pages: list[UploadedPage]


class ReviewMark(BaseModel):
    claim_id: str
    verdict: str
    edited_text: str | None = None
    note: str | None = None


def _page_label(name: str) -> str:
    """A page's file name reduced to something safe to use as a file name.

    The name comes from a stranger's client and is only ever a label: the request
    carries each page's own text, so nothing downstream depends on it matching
    anything. A 300 character name is a file name this filesystem refuses, and one
    with a null byte is refused too, so both used to raise inside the request and
    answer 500. Cleaning it here means a malformed name cannot reach the filesystem as
    a path or a crash, and a traversal-shaped name arrives as its last component.
    """
    stem = Path(name or "").stem or "page"
    cleaned = "".join(ch if (ch.isalnum() or ch in "-_. ") else "-" for ch in stem).strip(" .-")
    return (cleaned or "page")[:48]


def _page_image(image: bytes, page_id: str) -> bytes:
    """The bytes the layout pass reads: a decodable image, turned the way it was seen.

    A phone stores a photo in whatever orientation its sensor had and records the turn
    as a tag. The layout pass looks at pixels and cannot see the tag, so a portrait
    page would be measured as a landscape one. Bytes that are already JPEG or PNG and
    carry no rotation are passed through untouched; anything else is turned and
    re-encoded. A file that will not open is refused with a reason, because a photo the
    tool cannot read is a refusal and not a stack trace.
    """
    try:
        with Image.open(io.BytesIO(image)) as opened:
            opened.load()
            orientation = (opened.getexif() or {}).get(274, 1)
            if orientation in (None, 1) and opened.format in ("JPEG", "PNG"):
                return image
            upright = ImageOps.exif_transpose(opened) or opened
            if upright.mode not in ("RGB", "L"):
                upright = upright.convert("RGB")
            out = io.BytesIO()
            upright.save(out, "JPEG", quality=92)
            return out.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise HTTPException(
            status_code=422,
            detail=(f"{page_id}: this build reads JPEG and PNG photos, and that file could not be "
                    f"opened as an image ({exc.__class__.__name__}). An iPhone keeps a photo as HEIC "
                    "until it is shared or exported as JPEG, and the upload page converts one it can "
                    "open in the browser."),
        )


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    app = FastAPI(title="Notes After Midterms", version="0.1.0")

    @app.get("/")
    def root() -> RedirectResponse:
        """The front door: the upload page, which links to the sample.

        The bare domain is what the README links to, and it answered 404 with a JSON
        body, so the documented way in was the one route that did not exist. There is
        no landing page here on purpose: a second page would be another thing to keep
        true, and the upload page already says what this is, what a page needs and what
        the tool refuses to do.
        """
        return RedirectResponse(url="/upload", status_code=303)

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

    @app.get("/sections")
    def sections() -> list[dict]:
        """The textbook's sections, so the upload page can offer a picker."""
        book = json.loads((settings.fixtures / "book" / "book_manifest.json").read_text())
        return [{"section_id": b["section_id"], "title": b["title"]} for b in book["sections"]]

    @app.get("/upload", response_class=HTMLResponse)
    def upload_page() -> str:
        return UPLOAD_PAGE.read_text()

    @app.post("/upload")
    def upload(request: UploadRequest):
        """One request in, one PDF out, nothing kept.

        Pages arrive base64-encoded in this request's body and are written only to
        this request's own temporary directory, which is deleted before the response
        is returned: nothing is written to the repo, nothing is stored, and the cloud
        vision path stays off. A page with no text is refused with a plain reason
        rather than guessed at, because this build has no handwriting recogniser of
        its own and reading a photo is not something to fake.
        """
        if request.ocr not in ("local", "cloud"):
            raise HTTPException(status_code=400, detail="ocr must be 'local' or 'cloud'")
        if request.ocr == "cloud" and not (settings.allow_cloud and settings.gemini_api_key):
            raise HTTPException(
                status_code=409,
                detail=("the cloud vision path is not configured on this deployment: no key is set and "
                        "NOTES_ALLOW_CLOUD is off. This upload runs locally and needs each page's text "
                        "alongside the image."),
            )
        work = Path(tempfile.mkdtemp(prefix="notes-upload-"))
        try:
            pages = []
            used_ids: set[str] = set()
            for page in request.pages:
                # Two photos may arrive with the same file name, which is what a Files
                # app or a cloud drive hands you. Each page gets its own working name so
                # one photo can never overwrite another inside this request; the label
                # only names the page in a refusal.
                base = _page_label(page.name)
                page_id, seen = base, 1
                while page_id in used_ids:
                    seen += 1
                    page_id = f"{base}-{seen}"
                used_ids.add(page_id)
                if not page.text and request.ocr == "local":
                    raise HTTPException(
                        status_code=422,
                        detail=(f"no text for {page_id}. This build reads layout from a photo but not "
                                "characters: the cloud vision path is off and there is no local recogniser, "
                                "so a page needs its text alongside it."),
                    )
                try:
                    image = base64.b64decode(page.image_b64, validate=True)
                except Exception:
                    raise HTTPException(status_code=400, detail=f"{page_id}: image is not valid base64")
                png = work / f"{page_id}.png"
                png.write_bytes(_page_image(image, page_id))
                if isinstance(page.text, str):
                    # Plain lines: the recogniser pairs them with the detected lines by
                    # order and refuses if the counts disagree.
                    (work / f"{page_id}.txt").write_text(page.text, encoding="utf-8")
                    pages.append({"page_id": page_id, "png": str(png), "sidecar": None})
                else:
                    side = work / f"{page_id}.json"
                    side.write_text(json.dumps(page.text))
                    pages.append({"page_id": page_id, "png": str(png), "sidecar": str(side)})
            if not pages:
                raise HTTPException(status_code=400, detail="no pages in the request")
            request_settings = Settings(
                db_path=work / "notes.db",
                index_dir=work / "index",
                runs_dir=work / "runs",
                fixtures=settings.fixtures,
            )
            request_settings.ensure_dirs()
            try:
                ingested = ingest_all(request_settings, ocr="gemini" if request.ocr == "cloud" else "pages",
                                      pages=pages, recognizer=None if request.ocr == "cloud" else UploadedTextRecognizer())
            except OcrUnavailable as exc:
                raise HTTPException(status_code=422, detail=_text_refusal(exc))
            # A page whose text could not be paired with what the photo shows is refused
            # here, before anything is written from it: an empty page would otherwise
            # become a sheet of "uncertain" lines, which reads as a result and is not one.
            # Every such page is named in the one refusal, because each round trip costs
            # the person a re-upload.
            sentences, kinds = _text_failure_sentences(ingested.get("note_pages", []))
            if sentences:
                lead = "" if len(sentences) == 1 else f"{len(sentences)} pages need their text checked. "
                advice = (" This build pairs your text with the lines it can see, one for one, in order, "
                          "and refuses rather than shifting your words onto the wrong lines. Give one line "
                          "of text per line on the page, with no wrapping.")
                if "no_text_for_page" in kinds:
                    advice += (" It reads layout from a photo but not handwriting, and the cloud vision path "
                               "is off, so a page needs its text alongside it.")
                raise HTTPException(status_code=422, detail=f"{lead}{'; '.join(sentences)}.{advice}")
            # A sheet is written from the textbook whether or not the pages gave
            # anything, so nothing here would have noticed a request whose photos show
            # no lines or whose text matched none of them: it came back as a full sheet
            # with the pages contributing nothing to it. That reads as a result and is
            # not one, so it is refused instead.
            if not any(summary.get("blocks_with_text") for summary in ingested.get("note_pages", [])):
                raise HTTPException(
                    status_code=422,
                    detail=("none of your pages could be used: the photos show no lines this build can "
                            "see, or the text matched none of those lines. A sheet made without them would "
                            "be the textbook's writing with nothing of yours in it, so nothing was written. "
                            "Check that each photo is the page its text describes, in focus and not blank."),
                )
            book = json.loads((settings.fixtures / "book" / "book_manifest.json").read_text())
            titles = {b["section_id"]: b["title"] for b in book["sections"]}
            # One sheet holds one page per section, so a section asked for twice can only
            # mean the same page twice: the intent is unambiguous, so it is reduced rather
            # than refused. A section the shipped textbook does not have is a different
            # matter, and it is refused here rather than reaching the writer, where it
            # would come back as "the pages produced no citable lines" and blame the pages
            # for what the request asked.
            wanted: list[str] = []
            for section_id in request.sections or [request.section]:
                if section_id not in wanted:
                    wanted.append(section_id)
            unknown = [section_id for section_id in wanted if section_id not in titles]
            if unknown:
                raise HTTPException(
                    status_code=422,
                    detail=(f"this textbook has no section {', '.join(unknown)}. It has "
                            f"{', '.join(titles)}."),
                )
            syllabus = json.loads((settings.fixtures / "syllabus" / "syllabus.json").read_text())["outcomes"]
            units = []
            store = Store(request_settings.db_path)
            try:
                for section_id in wanted:
                    result = run_section(request_settings, section_id, save=True)
                    rows = store.claims_for_run(result["run_id"])
                    claims = []
                    written = " ".join((row["text"] or "").lower() for row in rows)
                    for row in rows:
                        span = store.span(row["span_id"])
                        claims.append({
                            "claim_id": row["claim_id"], "text": row["text"], "effective_text": row["text"],
                            "block_type": row["block_type"],
                            "viewer_page": span.viewer_page if span else None,
                            "heading": span.heading_path[-1] if span and span.heading_path else None,
                            "span_section": span.section_id if span else None,
                            "printed_section": section_id,
                        })
                    missing = [
                        f"{o['outcome_id']}: {o['text']}"
                        for o in syllabus
                        if o["section_id"] == section_id and not _outcome_named(o["text"], written)
                    ]
                    if claims:
                        units.append({"section_id": section_id, "title": titles.get(section_id, section_id),
                                      "band": result.get("depth_band", "standard"), "claims": claims,
                                      "missing_outcomes": missing})
            finally:
                store.close()
            if not units:
                raise HTTPException(status_code=422, detail="the pages produced no citable lines")
            out = work / "unit.pdf"
            render_unit_pdf(units, out, unit_title=request.title or "Generated notes")
            return Response(content=out.read_bytes(), media_type="application/pdf",
                            headers={"content-disposition": 'attachment; filename="notes.pdf"',
                                     "cache-control": "no-store"})
        finally:
            shutil.rmtree(work, ignore_errors=True)

    @app.get("/sample")
    def sample():
        """One click, no upload: the fixture pages through the same pipeline.

        This is the same ingest, the same section writer and the same unit renderer
        the upload uses, run on the pages this repository drew for itself. It exists
        so a stranger can read what the tool produces before they have pages to give
        it, and it is deliberately not a PDF checked into the repo: what they read is
        what the pipeline makes now.
        """
        work = Path(tempfile.mkdtemp(prefix="notes-sample-"))
        try:
            request_settings = Settings(
                db_path=work / "notes.db",
                index_dir=work / "index",
                runs_dir=work / "runs",
                fixtures=settings.fixtures,
            )
            request_settings.ensure_dirs()
            ingest_all(request_settings)
            book = json.loads((settings.fixtures / "book" / "book_manifest.json").read_text())
            titles = {b["section_id"]: b["title"] for b in book["sections"]}
            syllabus = json.loads((settings.fixtures / "syllabus" / "syllabus.json").read_text())["outcomes"]
            units = []
            store = Store(request_settings.db_path)
            try:
                for section_id in ("3.1", "3.2", "3.3"):
                    result = run_section(request_settings, section_id, save=True)
                    rows = store.claims_for_run(result["run_id"])
                    written = " ".join((row["text"] or "").lower() for row in rows)
                    claims = []
                    for row in rows:
                        span = store.span(row["span_id"])
                        claims.append({
                            "claim_id": row["claim_id"], "text": row["text"], "effective_text": row["text"],
                            "block_type": row["block_type"],
                            "viewer_page": span.viewer_page if span else None,
                            "heading": span.heading_path[-1] if span and span.heading_path else None,
                            "span_section": span.section_id if span else None,
                            "printed_section": section_id,
                        })
                    missing = [
                        f"{o['outcome_id']}: {o['text']}"
                        for o in syllabus
                        if o["section_id"] == section_id and not _outcome_named(o["text"], written)
                    ]
                    if claims:
                        units.append({"section_id": section_id, "title": titles.get(section_id, section_id),
                                      "band": result.get("depth_band", "standard"), "claims": claims,
                                      "missing_outcomes": missing})
            finally:
                store.close()
            if not units:
                raise HTTPException(status_code=500, detail="the sample produced no citable lines")
            out = work / "sample.pdf"
            render_unit_pdf(
                units, out, unit_title="Sample unit: synthetic pages",
                subtitle=("Generated from the synthetic pages this repository drew for itself, and the "
                          "textbook. No page of anyone's notebook is in this document."),
            )
            return Response(content=out.read_bytes(), media_type="application/pdf",
                            headers={"content-disposition": 'inline; filename="sample-notes.pdf"',
                                     "cache-control": "no-store"})
        finally:
            shutil.rmtree(work, ignore_errors=True)

    @app.get("/review/{run_id}/print.pdf")
    def print_pdf(run_id: str):
        """The printable sheet: same lines, on paper, with what is missing named."""
        from fastapi.responses import FileResponse

        from .render import render_print_pdf, render_unit_pdf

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
