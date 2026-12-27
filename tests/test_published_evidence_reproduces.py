"""The committed run files are evidence only if the shipped code still produces them.

`RESULTS.md` is generated from `runs/*.json`. Most of those files cannot be in the repo (the run that writes
them needs a local model file), but the two families that can be checked without a model are committed:
`probes-baseline.json` and the nine `family-v*-baseline.json`. This file recomputes them from the committed
fixtures with the shipped checker and fails if the stored numbers have drifted, so a stale artefact cannot sit
in the repo looking like a measurement (round 77).

It also pins the generator's honesty rule: a missing input is named and turned into a non-zero exit, never
silently skipped, because the first version printed the fresh set's row count as its "verified" count.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "fixtures" / "probes"
RUNS = ROOT / "runs"

sys.path.insert(0, str(ROOT / "src"))

from notes_after_midterms.agents.verifier import verify_claim  # noqa: E402
from notes_after_midterms.models import Claim, PageSpan  # noqa: E402


def _score(probes: list[dict], missing_evidence_is_a_writer_failure: bool) -> dict[str, dict]:
    per_category: dict[str, dict[str, int]] = {}
    for probe in probes:
        if missing_evidence_is_a_writer_failure and probe["category"] == "missing_evidence":
            outcome = "unsupported_accepted"
        else:
            span = PageSpan("span-probe", "doc-probe", 0, 1, None, "s", ["probe"], 0,
                            len(probe["quote"]), probe["quote"], 10)
            verdict = verify_claim(Claim("c", "b", probe["claim"], "span-probe", probe["quote"]),
                                   span, {"span-probe"})
            accepted = verdict.verdict == "supported"
            if probe["category"] == "supported":
                outcome = "correct_answer" if accepted else "incorrect_refusal"
            else:
                outcome = "unsupported_accepted" if accepted else "correct_refusal"
        bucket = per_category.setdefault(probe["category"], {})
        bucket[outcome] = bucket.get(outcome, 0) + 1
    return per_category


def _stored_counts(stored: dict) -> dict[str, dict[str, int]]:
    return {category: stats["counts"] for category, stats in stored["summary"].items()}


def test_the_committed_probe_run_file_is_what_the_shipped_checker_produces():
    probes = json.loads((FIX / "probes_v1.json").read_text())["probes"]
    stored = json.loads((RUNS / "probes-baseline.json").read_text())
    assert _score(probes, missing_evidence_is_a_writer_failure=True) == _stored_counts(stored)
    total = sum(stats["n"] for stats in stored["summary"].values())
    correct = sum(stats["correct"] for stats in stored["summary"].values())
    assert (correct, total) == (stored["overall"]["correct"], stored["overall"]["n"])


@pytest.mark.parametrize("family", [f"family_v{n}.json" for n in range(2, 10)])
def test_the_committed_family_run_files_are_what_the_shipped_checker_produces(family: str):
    payload = json.loads((FIX / family).read_text())
    key = family.split("_")[-1].removesuffix(".json")
    stored = json.loads((RUNS / f"family-{key}-baseline.json").read_text())
    assert stored["hash"] == payload["hash"]
    assert _score(payload["probes"], missing_evidence_is_a_writer_failure=False) == _stored_counts(stored)


def test_the_generator_names_a_missing_input_and_exits_non_zero():
    """No input may be skipped quietly: a page that looks complete while a file is absent is the failure the
    generator exists to prevent."""
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        out = subprocess.run([sys.executable, str(ROOT / "scripts" / "make_results.py"),
                              "--out", str(Path(tmp) / "RESULTS.md")],
                             capture_output=True, text=True)
    absent = [row["file"] for row in _inputs() if not (RUNS / row["file"]).exists()]
    assert out.returncode == (2 if absent else 0), out.stdout + out.stderr
    for name in absent:
        assert f"runs/{name}" in out.stdout, name
    if absent:
        assert "missing" in out.stdout.lower()


def _inputs() -> list[dict]:
    """Read the generator's own input list rather than restating it, so the two cannot drift."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("make_results", ROOT / "scripts" / "make_results.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.INPUTS
