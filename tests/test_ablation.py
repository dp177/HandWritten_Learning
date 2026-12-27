"""The ablation on the frozen rows (round 72, D102)."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

import _runfiles  # noqa: E402

pytestmark = _runfiles.skip_mark(
    ('ablation-summary.json', 'ablation-forced.jsonl'),
    command='python scripts/measure_ablation.py',
)
SUMMARY = ROOT / "runs" / "ablation-summary.json"
FORCED = ROOT / "runs" / "ablation-forced.jsonl"


def test_every_unanswerable_row_was_forced_to_produce_a_line():
    rows = [json.loads(line) for line in FORCED.read_text().splitlines() if line.strip()]
    assert len(rows) == 40
    assert all(row["line"] for row in rows)


def test_the_ablation_numbers_and_what_they_mean():
    """Refusal removes all 40 unsupported lines at no cost; the checker catches 39 of 40 but withholds a
    quarter of the answerable rows. If a later model or rule changes either, this test should fail and the
    decision in D102 should be revisited."""
    summary = json.loads(SUMMARY.read_text())
    ans, unans = summary["answerable_half"], summary["unanswerable_half"]
    assert ans["A_writer_alone_kept"] == 40 and ans["B_writer_plus_checker_kept"] == 30
    assert ans["false_rejection_rate"] == 0.25
    assert unans["A_writer_alone_kept"] == 40 and unans["B_writer_plus_checker_kept"] == 1
    assert unans["checker_caught"] == 39
    assert unans["C_refusal_kept"] == 0 and unans["D_refusal_plus_checker_kept"] == 0
    assert summary["refusal"] == {"refused": 40, "accepted": 40}
