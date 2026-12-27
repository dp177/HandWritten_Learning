"""The frozen refusal set and its first measurement (round 69, D99)."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

import _runfiles  # noqa: E402

pytestmark = _runfiles.skip_mark(
    ('refusal-summary.json',),
    command='python scripts/measure_refusal.py',
)
SET = ROOT / "fixtures" / "probes" / "refusal_set.json"
SUMMARY = ROOT / "runs" / "refusal-summary.json"


def test_the_set_is_frozen_with_matched_halves():
    payload = json.loads(SET.read_text())
    assert payload["counts"] == {"missing_evidence": 40, "supported": 40}
    assert payload["hash"]
    rows = payload["rows"]
    assert len(rows) == 80
    for row in rows:
        assert row["requirement"] and row["evidence"], row["probe_id"]
        assert len(row["retrieved_span_ids"]) == 3, row["probe_id"]
        assert row["expected"] in {"refuse", "supported"}


def test_the_answerable_half_is_not_given_its_own_quote_as_evidence():
    """The trap this set exists to avoid: if the answerable rows carried their exact quote and the
    unanswerable ones carried a retrieval, a writer could score well by spotting the difference in the
    evidence rather than by judging sufficiency."""
    payload = json.loads(SET.read_text())
    for row in payload["rows"]:
        assert row["evidence"].count("\n") == 2, row["probe_id"]  # three spans, both halves


def test_the_first_measurement_clears_both_halves():
    """Recorded from the CPU floor run. Both halves, because a writer that always refuses scores 40/0."""
    summary = json.loads(SUMMARY.read_text())
    assert summary["set_hash"] == json.loads(SET.read_text())["hash"]
    assert "1.5B" in summary["model"], "the model must be named, and it is not the target 7B"
    assert summary["missing_evidence"]["refused"] == 40
    assert summary["supported"]["accepted"] == 40
