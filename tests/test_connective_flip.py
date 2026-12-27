"""A swapped causal connective reverses the explanation (round 66, D95)."""
from __future__ import annotations

from notes_after_midterms.agents.verifier import verify_claim
from notes_after_midterms.models import Claim, PageSpan


def span_for(quote: str) -> PageSpan:
    return PageSpan("span-t", "doc-t", 0, 1, None, "2.1", ["t"], 0, len(quote), quote, 10)


def check(claim_text: str, quote: str):
    return verify_claim(Claim("c", "b", claim_text, "span-t", quote), span_for(quote), {"span-t"})


def test_because_replaced_by_despite_is_contradicted():
    quote = "The array is reallocated because it is full."
    claim = "The array is reallocated despite it being full."
    result = check(claim, quote)
    assert result.verdict == "contradicted"
    assert result.checks["connective_flip"]["claim"] == "despite"


def test_a_quote_repeated_whole_is_supported():
    quote = "The array is reallocated because it is full."
    assert check(quote, quote).verdict == "supported"


def test_a_claim_that_keeps_the_quote_connective_and_adds_nothing_is_not_a_flip():
    quote = "Search is fast because the tree stays balanced."
    claim = "Search is fast because the tree stays balanced, and lookups cost O(log n)."
    assert check(claim, quote).checks.get("connective_flip", {"flip": False})["flip"] is False
