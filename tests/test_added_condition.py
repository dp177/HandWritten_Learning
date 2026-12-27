"""A condition the quote does not state makes the claim narrower than its evidence (round 62)."""
from __future__ import annotations

from notes_after_midterms.agents.verifier import verify_claim
from notes_after_midterms.models import Claim, PageSpan


def span_for(quote: str) -> PageSpan:
    return PageSpan("span-t", "doc-t", 0, 1, None, "2.1", ["t"], 0, len(quote), quote, 10)


def verdict(claim_text: str, quote: str) -> str:
    return verify_claim(Claim("c", "b", claim_text, "span-t", quote), span_for(quote), {"span-t"}).verdict


def test_a_condition_the_quote_does_not_state_is_insufficient():
    quote = "Merging two sorted halves costs O(n) per level."
    claim = "Merging two sorted halves costs O(n) per level, provided the tree stays balanced."
    assert verdict(claim, quote) == "insufficient"


def test_a_condition_the_quote_does_state_is_left_alone():
    """The control: the quote's own condition is not an addition."""
    quote = "Both operations cost O(1) when the stack is implemented over a dynamic array."
    assert verdict(quote, quote) == "supported"


def test_a_condition_in_a_text_that_does_not_restate_the_quote_is_not_an_addition():
    """Overlap guard: two texts that share a word are not a claim and its evidence."""
    quote = "Popping a stack costs O(1)."
    claim = ("A heap supports extract-min in log n time if the graph is stored as an adjacency list, "
             "which is a different question entirely.")
    from notes_after_midterms.agents.verifier import verify_claim as check
    from notes_after_midterms.models import Claim

    result = check(Claim("c", "b", claim, "span-t", quote), span_for(quote), {"span-t"})
    assert result.checks["added_condition"]["added"] is False
