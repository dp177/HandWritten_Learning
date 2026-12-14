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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

os.environ.setdefault("NOTES_VAR_DIR", "/tmp/var")
os.environ.setdefault("NOTES_RUNS_DIR", "/tmp/runs")
os.environ.setdefault("NOTES_ALLOW_CLOUD", "0")

from notes_after_midterms.api import app  # noqa: E402

PREFIX = "/api/index"


class StripFunctionPrefix:
    """Undo the rewrite.

    Vercel sends every rewritten request to this function as ``/api/index``, so
    the service would see a path it never routes. The prefix is removed here and
    the original path restored before the app looks at it.
    """

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            path = scope.get("path") or "/"
            if path == PREFIX:
                path = "/"
            elif path.startswith(PREFIX + "/"):
                path = path[len(PREFIX):]
            scope = dict(scope)
            scope["path"] = path
            scope["raw_path"] = path.encode()
        await self.inner(scope, receive, send)


app = StripFunctionPrefix(app)

__all__ = ["app"]
