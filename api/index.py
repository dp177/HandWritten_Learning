"""Hosted entry point.

Vercel runs this file as one serverless function; the service itself lives in
``src/notes_after_midterms/api.py``. The only work done here is putting the
package on the import path and re-exporting the app, so the local container and
the hosted deploy serve the same code.

State goes to /tmp because the function's own directory is read-only. A hosted
demo therefore rebuilds its fixtures and run on a cold start; it accepts no
uploads and leaves the cloud vision path off.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

os.environ.setdefault("NOTES_VAR_DIR", "/tmp/var")
os.environ.setdefault("NOTES_RUNS_DIR", "/tmp/runs")
os.environ.setdefault("NOTES_ALLOW_CLOUD", "0")

from notes_after_midterms.api import app  # noqa: E402


class RestoreRewrittenPath:
    """Undo the rewrite.

    The host sends every rewritten request to this function as ``/api/index`` and
    carries the original path in a query parameter, because a plain rewrite would
    hand the service a path it never routes. The parameter is lifted back into the
    request path here and dropped from the query string before the app sees it.
    """

    PARAM = b"__path="

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            query = scope.get("query_string") or b""
            path = None
            kept = []
            for part in query.split(b"&"):
                if part.startswith(self.PARAM):
                    path = unquote(part[len(self.PARAM):].decode()).encode()
                elif part:
                    kept.append(part)
            if path:
                scope = dict(scope)
                scope["path"] = path.decode()
                scope["raw_path"] = path
                scope["query_string"] = b"&".join(kept)
        await self.inner(scope, receive, send)


app = RestoreRewrittenPath(app)

__all__ = ["app"]
