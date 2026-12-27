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


def test_the_three_parsers_are_now_within_one_row_of_each_other():
    """D103 rejected two parsers on 30/27/24 and concluded the set could no longer choose between them. On the
    2026-12-27 re-run, with the two sentence guards in the checker, the same three parse the same stored replies
    to 31/31/30: the ordering that separated them is gone, which is the point D103 made, made stronger."""
    shipped, variant_b, marker_aware = (_kept("refusal-outcomes-v2.jsonl"),
                                        _kept("refusal-outcomes-v2b.jsonl"),
                                        _kept("refusal-outcomes-v2c.jsonl"))
    assert (shipped, variant_b, marker_aware) == (31, 31, 30)
    assert max(shipped, variant_b, marker_aware) - min(shipped, variant_b, marker_aware) <= 1


def test_the_set_is_recorded_as_unable_to_choose_between_parsers():
    """D103's point was that three defensible parsers rank in an order none of the reasoning predicted, so the
    set can rank variants but cannot say which parser is right. On the 2026-12-27 re-run the three rank 31/31/30:
    two of them now tie outright, which is that point made stronger, not a reason to prefer the shipped one. A
    later round must not read the winner as correct on a set that has been used three times."""
    variants = [_kept("refusal-outcomes-v2.jsonl"), _kept("refusal-outcomes-v2b.jsonl"),
                _kept("refusal-outcomes-v2c.jsonl")]
    assert len(set(variants)) < 3, "a spread would mean the set separates the parsers again; rewrite this note"
    assert max(variants) - min(variants) <= 1
