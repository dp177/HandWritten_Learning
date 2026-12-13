"""HTTP service.

Thin on purpose: the pipeline is a library, and the service only exposes it. The
review screen reads a rendered run; nothing here accepts an upload, because the
fixture demo must not become a place where someone else's notebook pages land.
"""
from __future__ import annotations

import json

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse

from .config import Settings, load_settings
from .orchestrator import ingest_all, run_section
from .storage import Store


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
