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

__all__ = ["app"]
