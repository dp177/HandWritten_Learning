"""Run files under `runs/` are gitignored, and most of them need a local model to produce.

A test that asserts a stored number can only do that where the file exists. On a clone without it these
tests skip with the command that produces the file, so `pytest -q` on a fresh clone reports what it could not
check instead of looking broken (round 77: thirteen of them failed on a clean clone, and every one of them was
a missing run file rather than a defect in the code).

A skip is not evidence. The tests that can be checked from the repo alone are the ones that recompute the
committed run files; `tests/test_published_evidence_reproduces.py` holds those.
"""
from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def missing(*names: str) -> list[str]:
    return [name for name in names if not (ROOT / "runs" / name).exists()]


def skip_mark(names: tuple[str, ...], command: str):
    """A module-level skip for tests that assert numbers stored in model-run files."""
    absent = missing(*names)
    reason = ("not in the repo: " + ", ".join(f"runs/{name}" for name in absent)
              + f"; produce with `{command}` (runs/ is gitignored because the run needs a local model)")
    return pytest.mark.skipif(bool(absent), reason=reason)
