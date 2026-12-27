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


def test_the_reproduced_forced_run_records_what_it_measured_and_says_where_it_diverges():
    """D102 recorded the checker catching 39 of 40 forced unsupported lines, on a run made before the two
    sentence guards shipped; the re-run on 2026-12-27 (round 78) catches 37, which is what those guards predict
    because they accept a claim that matches a sentence of a longer quote. The four-configuration table is
    D102's record and the run file does not carry it, so RESULTS.md does not reprint it (D108)."""
    summary = json.loads(SUMMARY.read_text())
    assert summary["forced_rows"] == 40
    assert summary["checker_withheld"] == 37, "if this moves, the divergence from D102 needs re-explaining"
    assert "1.5B" in summary["model"]
