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


def test_the_four_configurations_are_computed_from_the_stored_runs():
    """Round 79: the table is derived from the stored outcome, forced and refusal runs, so it cannot disagree
    with the rows it is built from. The numbers moved with the two sentence guards: the checker now withholds
    31/40 answerable rows instead of 30, and accepts 3/40 forced unsupported lines instead of 1."""
    summary = json.loads(SUMMARY.read_text())
    ans, unans = summary["answerable_half"], summary["unanswerable_half"]
    assert (ans["n"], unans["n"]) == (40, 40)
    assert ans["A_writer_alone_kept"] == 40 and ans["B_writer_plus_checker_kept"] == 31
    assert ans["C_refusal_kept"] == 40 and ans["D_refusal_plus_checker_kept"] == 31
    assert unans["A_writer_alone_kept"] == 40 and unans["B_writer_plus_checker_kept"] == 3
    assert unans["C_refusal_kept"] == 0 and unans["D_refusal_plus_checker_kept"] == 0
    assert unans["checker_caught"] == 37
    assert summary["refusal"] == {"refused": 40, "accepted": 40}
    assert "no new generation" in summary["derivation"]
