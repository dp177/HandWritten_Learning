"""A condition the quote does not state makes the claim narrower than its evidence (round 62)."""
from __future__ import annotations

from notes_after_midterms.agents.verifier import verify_claim
from notes_after_midterms.models import Claim, PageSpan


def span_for(quote: str) -> PageSpan:
    return PageSpan("span-t", "doc-t", 0, 1, None, "2.1", ["t"], 0, len(quote), quote, 10)


def check(claim_text: str, quote: str):
    return verify_claim(Claim("c", "b", claim_text, "span-t", quote), span_for(quote), {"span-t"})


def test_a_condition_the_quote_does_not_state_is_insufficient():
    quote = "Reading or writing element i of an array costs O(1)."
    claim = "Reading or writing element i of an array costs O(1), assuming every key is distinct."
    result = check(claim, quote)
    assert result.verdict == "insufficient"
    assert result.checks["added_condition"]["marker"] == "assuming"


def test_the_same_failure_is_refused_even_when_another_rule_gets_there_first():
    """The verdict is what matters, not which rule produced it: a claim that attaches a condition the
    quote does not state must never come out supported."""
    quote = "Merging two sorted halves costs O(n) per level."
    claim = "Merging two sorted halves costs O(n) per level, provided the tree stays balanced."
    assert check(claim, quote).verdict != "supported"


def test_a_condition_the_quote_does_state_is_left_alone():
    """The control: the quote's own condition is not an addition."""
    quote = "Both operations cost O(1) when the stack is implemented over a dynamic array."
    assert check(quote, quote).verdict == "supported"


def test_a_condition_in_a_text_that_does_not_restate_the_quote_is_not_an_addition():
    """Overlap guard: two texts that share a word are not a claim and its evidence. The verdict here
    is decided by the subject rule, so the assertion is on this rule's own check."""
    quote = "Popping a stack costs O(1)."
    claim = ("A heap supports extract-min in log n time if the graph is stored as an adjacency list, "
             "which is a different question entirely.")
    result = check(claim, quote)
    assert result.checks.get("added_condition", {"added": False})["added"] is False


def test_a_long_condition_on_a_short_quote_is_still_an_addition():
    """The guard fix (D92): overlap is how much of the quote the claim restates, not the Jaccard of
    the pair. With Jaccard, adding twelve words to an eight-word sentence halved the union and four
    real cases were accepted."""
    quote = "A leaf is a node with no children."
    claim = "A leaf is a node with no children, but only when the input is already sorted."
    result = check(claim, quote)
    assert result.checks.get("added_condition", {}).get("added") is True
    assert result.checks["added_condition"]["overlap"] >= 0.8
    assert result.verdict != "supported"
