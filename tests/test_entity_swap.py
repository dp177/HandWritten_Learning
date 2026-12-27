"""An entity swap is a contradiction: the claim names a structure the quote does not (round 59)."""
from __future__ import annotations

from notes_after_midterms.agents.verifier import verify_claim
from notes_after_midterms.models import Claim, PageSpan


def span_for(quote: str) -> PageSpan:
    return PageSpan("span-t", "doc-t", 0, 1, None, "2.1", ["t"], 0, len(quote), quote, 10)


def verdict(claim_text: str, quote: str) -> str:
    return verify_claim(Claim("c", "b", claim_text, "span-t", quote), span_for(quote), {"span-t"}).verdict


def test_a_claim_that_swaps_the_structure_its_quote_names_is_contradicted():
    cases = [
        ("When the linked list is full, the array is reallocated and copied, which costs O(n) for that single insertion.",
         "When the array is full, the array is reallocated and copied, which costs O(n) for that single insertion."),
        ("Both operations cost O(1) when the stack is implemented over a dynamic queue or a linked list.",
         "Both operations cost O(1) when the stack is implemented over a dynamic array or a linked list."),
        ("Merge sort splits the linked list at the midpoint, so the recursion tree has log n levels.",
         "Merge sort splits the array at the midpoint, so the recursion tree has log n levels."),
    ]
    for claim_text, quote in cases:
        assert verdict(claim_text, quote) == "contradicted", claim_text


def test_a_claim_that_mentions_a_second_structure_the_quote_also_mentions_is_supported():
    """The positive control: overlap is high and both structures are in the quote, so nothing is
    introduced. A rule that rejected this would reject most real notes."""
    quote = ("An array gives O(1) indexing while a linked list gives O(1) insertion at the head, "
             "so the choice depends on which operation dominates.")
    claim = ("An array gives O(1) indexing while a linked list gives O(1) insertion at the head, so "
             "the choice depends on which operation dominates.")
    assert verdict(claim, quote) == "supported"


def test_the_entity_rule_does_not_fire_on_a_claim_that_is_not_restating_its_quote():
    """Overlap guard: the new rule must not fire on a long claim that happens to name a structure.
    The verdict is still contradicted, but by the older subject check, not by this rule, and the
    difference matters: the guard is what keeps the entity rule from claiming that case."""
    from notes_after_midterms.agents.verifier import verify_claim as check
    from notes_after_midterms.models import Claim

    quote = "Popping a stack costs O(1)."
    claim = ("A heap supports extract-min in log n time, and a graph may be stored as an adjacency "
             "list, which is a different question from the one above about amortised bounds.")
    result = check(Claim("c", "b", claim, "span-t", quote), span_for(quote), {"span-t"})
    assert result.checks["entity_swap"]["swap"] is False
    assert result.checks["entity_swap"]["overlap"] < 0.6
    assert "heap" not in result.reason or "entity" not in result.reason
