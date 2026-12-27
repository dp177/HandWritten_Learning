"""Three parsers on the same stored replies, and the two that lost (round 73, D103)."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

import _runfiles  # noqa: E402

pytestmark = _runfiles.skip_mark(
    ('refusal-outcomes-v2.jsonl', 'refusal-outcomes-v2b.jsonl', 'refusal-outcomes-v2c.jsonl'),
    command='python scripts/measure_outcomes_v2.py, then scripts/reparse_outcomes.py and scripts/reparse_outcomes_v2c.py',
)


def _kept(name: str) -> int:
    rows = [json.loads(line) for line in (ROOT / "runs" / name).read_text().splitlines() if line.strip()]
    return sum(1 for row in rows if row["outcome"] == "kept")


def test_the_shipped_parser_is_the_best_of_three_on_this_set():
    assert _kept("refusal-outcomes-v2.jsonl") == 30
    assert _kept("refusal-outcomes-v2b.jsonl") == 27
    assert _kept("refusal-outcomes-v2c.jsonl") == 24


def test_the_set_is_recorded_as_unable_to_choose_between_parsers():
    """The number that matters is that three defensible parsers rank 30/27/24 in an order none of the
    reasoning predicted. A later round must not read the winner as correct, only as the best on a set
    that has now been used three times."""
    variants = [_kept("refusal-outcomes-v2.jsonl"), _kept("refusal-outcomes-v2b.jsonl"),
                _kept("refusal-outcomes-v2c.jsonl")]
    assert len(set(variants)) == 3, "if two variants ever tie, this note needs rewriting"
    assert max(variants) - min(variants) >= 5
