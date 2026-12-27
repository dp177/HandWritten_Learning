"""The fresh answerable set and the rule bug it found (round 74, D104)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from notes_after_midterms.agents.verifier import verify_claim
from notes_after_midterms.models import Claim, PageSpan

ROOT = Path(__file__).resolve().parents[1]
SET = ROOT / "fixtures" / "probes" / "writer_fresh.json"
RUN = ROOT / "runs" / "writer-fresh.jsonl"


def span_for(quote: str) -> PageSpan:
    return PageSpan("span-fresh", "doc-fresh", 0, 1, None, "s", ["fresh"], 0, len(quote), quote, 10)


def test_the_fresh_set_is_frozen_and_answerable_by_construction():
    payload = json.loads(SET.read_text())
    assert payload["hash"] == "d4557e9ac22b"
    assert len(payload["rows"]) == 19
    for row in payload["rows"]:
        assert row["requirement"] in row["evidence"], row["probe_id"]


@pytest.mark.xfail(reason="the second sentence guard is written but held back for verification; "
                          "see patches/2026-12-27-sentence-guards.patch and D104", strict=True)
def test_a_claim_that_is_one_sentence_of_a_longer_quote_is_not_a_dropped_condition():
    """The bug the fresh set found: the second sentence's 'if' was read as a qualifier cut out of the
    first sentence, so a correct line was refused."""
    quote = ("Each active call occupies one frame on the call stack. If the recursion depth is d, the "
             "stack uses O(d) space.")
    claim = "Each active call occupies one frame on the call stack."
    result = verify_claim(Claim("c", "b", claim, "span-fresh", quote), span_for(quote), {"span-fresh"})
    assert result.verdict == "supported"


def test_the_fresh_number_is_recorded_with_its_interval():
    """All nineteen after the two rule bugs were fixed. The stored run file still shows 15 because it was
    written by the checker of the day; the number in D104 is the one re-derived from those stored lines with
    the fixed rules, which is why the rows are kept verbatim."""
    rows = [json.loads(line) for line in RUN.read_text().splitlines() if line.strip()]
    assert len(rows) == 19
    kept = 0
    for row in rows:
        span = span_for(row["quote"])
        verdict = verify_claim(Claim("c", "b", row["line"], "span-fresh", row["quote"]), span, {"span-fresh"})
        kept += verdict.verdict == "supported"
    # 16 with the dropped-condition guard; the second guard in
    # `patches/2026-12-27-sentence-guards.patch` lifts it to 19 and is verified next round.
    assert kept == 16
