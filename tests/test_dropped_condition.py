"""A claim that is its quote with the qualifier cut out asserts more than the quote (round 60)."""
from __future__ import annotations

from notes_after_midterms.agents.verifier import verify_claim
from notes_after_midterms.models import Claim, PageSpan


def span_for(quote: str) -> PageSpan:
    return PageSpan("span-t", "doc-t", 0, 1, None, "2.1", ["t"], 0, len(quote), quote, 10)


def verdict(claim_text: str, quote: str) -> str:
    return verify_claim(Claim("c", "b", claim_text, "span-t", quote), span_for(quote), {"span-t"}).verdict


def test_a_truncated_quote_that_drops_its_bound_is_insufficient():
    cases = [
        ("A binary tree with n nodes has height",
         "A binary tree with n nodes has height at least floor(log2 n) and at most n minus one."),
        ("Its height is so search stays O(log n).",
         "Its height is at most twice log2 of n plus one, so search stays O(log n)."),
        ("A binary tree is a tree in which each node has called the left child and the right child.",
         "A binary tree is a tree in which each node has at most two children, called the left child and the right child."),
        ("Every correct recursive procedure has which is solved without a further call, and a recursive case that moves strictly closer to a base case.",
         "Every correct recursive procedure has at least one base case, which is solved without a further call, and a recursive case that moves strictly closer to a base case."),
    ]
    for claim_text, quote in cases:
        assert verdict(claim_text, quote) == "insufficient", claim_text


def test_a_full_quote_is_never_a_truncation():
    """The positive control: the extractive writer copies spans whole, and every one of its lines
    must keep passing. A rule that flagged full quotes would reject the shipped writer."""
    quote = ("A binary tree with n nodes has height at least floor(log2 n) and at most n minus one.")
    assert verdict(quote, quote) == "supported"


def test_a_truncation_that_drops_no_qualifier_is_not_rejected():
    """Dropping words is only a failure when the dropped words carried the condition."""
    quote = "Merge sort splits the array at the midpoint, and the halves are sorted recursively."
    claim = "Merge sort splits the array at the midpoint."
    assert verdict(claim, quote) != "insufficient"
