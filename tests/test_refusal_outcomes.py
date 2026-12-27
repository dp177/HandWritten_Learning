"""Three-way outcomes on the frozen set, and the diagnosis behind the number (round 70, D100)."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

import _runfiles  # noqa: E402

pytestmark = _runfiles.skip_mark(
    ('refusal-outcomes.jsonl', 'refusal-outcomes-summary.json'),
    command='python scripts/measure_outcomes.py',
)
OUTCOMES = ROOT / "runs" / "refusal-outcomes.jsonl"
SUMMARY = ROOT / "runs" / "refusal-outcomes-summary.json"


def _rows() -> list[dict]:
    return [json.loads(line) for line in OUTCOMES.read_text().splitlines() if line.strip()]


def test_every_answerable_row_has_a_countable_outcome():
    rows = _rows()
    assert len(rows) == 40
    for row in rows:
        assert row["outcome"] in {"kept", "withheld"}
        assert row["verdict"] in {"supported", "insufficient", "contradicted"}
        assert row["line"], row["probe_id"]


def test_the_number_and_its_cause_are_both_recorded():
    """15/40 kept against a 36/40 target. The cause is instruction-following, not evidence: almost every
    output is multi-sentence, and every single-sentence output was kept. If a later model follows the
    format, this test should fail and the reason in the log should change with it."""
    rows = _rows()
    kept = sum(1 for row in rows if row["outcome"] == "kept")
    assert kept == 15
    multi = [row for row in rows if len(re.findall(r"[.!?]", row["line"])) > 1]
    assert len(multi) >= 30
    single = [row for row in rows if len(re.findall(r"[.!?]", row["line"])) <= 1]
    assert all(row["outcome"] == "kept" for row in single)


def test_the_summary_names_the_model_and_both_halves():
    summary = json.loads(SUMMARY.read_text())
    assert "1.5B" in summary["model"]
    assert summary["counts"]["missing_evidence"]["refused"] == 40
    assert summary["counts"]["supported"]["kept"] == 15
