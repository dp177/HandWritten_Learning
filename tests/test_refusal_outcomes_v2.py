"""The second harness, its number, and the parser change that was rejected (round 71, D101)."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

import _runfiles  # noqa: E402

pytestmark = _runfiles.skip_mark(
    ('refusal-outcomes.jsonl', 'refusal-outcomes-v2.jsonl', 'refusal-outcomes-v2b.jsonl'),
    command='python scripts/measure_outcomes.py then scripts/measure_outcomes_v2.py',
)
V1 = ROOT / "runs" / "refusal-outcomes.jsonl"
V2 = ROOT / "runs" / "refusal-outcomes-v2.jsonl"
V2B = ROOT / "runs" / "refusal-outcomes-v2b.jsonl"


def _count(path: Path, outcome: str) -> int:
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    return sum(1 for row in rows if row["outcome"] == outcome)


def test_the_harness_fix_doubled_the_row_without_touching_the_model():
    assert _count(V1, "kept") == 15
    # 31 on the 2026-12-27 re-run (round 78): D101's 30 was measured before the two sentence guards.
    assert _count(V2, "kept") == 31
    assert len(V2.read_text().splitlines()) == 40


def test_the_rejected_parser_is_no_longer_worse_than_the_shipped_one():
    """D101 rejected this parser on 27/40 against 30/40. On the 2026-12-27 re-run of the same stored replies
    with the two sentence guards in the checker it scores 31/40, the same as the shipped parser: the reason it
    was rejected no longer exists on this set, and the rejection stands on D103's ground instead (three parsers
    within a row of each other cannot choose), not on it being worse."""
    assert _count(V2B, "kept") == 31
    assert _count(V2B, "kept") == _count(V2, "kept")


def test_most_quotes_still_fall_back_to_the_heuristic():
    """The model's own citation is only usable when it is verbatim in the evidence, and a 1.5B model
    manages that 14 times in 40. That is a model limit, recorded next to the number it explains."""
    rows = [json.loads(line) for line in V2.read_text().splitlines() if line.strip()]
    from_model = sum(1 for row in rows if row.get("quote_source") == "model")
    assert from_model == 14
