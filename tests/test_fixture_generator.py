"""Regenerating the fixtures must change nothing when the content module has not changed.

The generator used to rewrite every artifact on every run, which overwrote files that
are maintained by hand (the retrieval prompts) and made every diff noisy. These tests
pin the two properties that keep it honest: a second run is a no-op, and the retrieval
prompts in the committed file are the ones the content module produces.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _hashes(directory: Path) -> dict[str, str]:
    return {str(p.relative_to(directory)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(directory.rglob("*")) if p.is_file()}


def _run(scripts: Path, fixtures: Path) -> subprocess.CompletedProcess:
    env = {**os.environ, "HWL_FIXTURES_DIR": str(fixtures), "PYTHONPATH": str(ROOT / "src")}
    return subprocess.run([sys.executable, "make_fixtures.py"], cwd=scripts, env=env,
                          capture_output=True, text=True, timeout=600)


@pytest.fixture(scope="module")
def scratch(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("fixtures")
    fixtures = tmp / "fixtures"
    shutil.copytree(ROOT / "fixtures", fixtures)
    scripts = tmp / "scripts"
    shutil.copytree(ROOT / "scripts", scripts, ignore=shutil.ignore_patterns("__pycache__"))
    return scripts, fixtures


def test_a_second_run_changes_no_file(scratch):
    scripts, fixtures = scratch
    first = _run(scripts, fixtures)
    assert first.returncode == 0, first.stderr[-3000:]
    before = _hashes(fixtures)
    second = _run(scripts, fixtures)
    assert second.returncode == 0, second.stderr[-3000:]
    after = _hashes(fixtures)
    changed = sorted(k for k in before if before[k] != after.get(k))
    assert changed == [], f"regeneration rewrote {changed}"


def test_the_content_module_is_the_source_of_the_retrieval_prompts():
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        import fixture_content as C
    finally:
        sys.path.pop(0)
    committed = json.loads((ROOT / "fixtures" / "retrieval_prompts.json").read_text())["prompts"]
    assert [p["prompt_id"] for p in committed] == [p[0] for p in C.RETRIEVAL_PROMPTS]
    assert len(committed) == 36
