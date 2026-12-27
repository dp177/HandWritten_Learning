"""A claim that reverses a pair of opposites says the opposite of its quote (round 65, D94)."""
from __future__ import annotations

from notes_after_midterms.agents.verifier import verify_claim
from notes_after_midterms.models import Claim, PageSpan


def span_for(quote: str) -> PageSpan:
    return PageSpan("span-t", "doc-t", 0, 1, None, "2.1", ["t"], 0, len(quote), quote, 10)


def check(claim_text: str, quote: str):
    return verify_claim(Claim("c", "b", claim_text, "span-t", quote), span_for(quote), {"span-t"})


def test_a_reversed_pair_is_contradicted():
    quote = "A recursive procedure calls itself on a smaller input."
    claim = "A recursive procedure calls itself on a larger input."
    result = check(claim, quote)
    assert result.verdict == "contradicted"
    assert result.checks["antonym_flip"]["pair"] == "smaller/larger"


def test_a_sentence_containing_both_words_and_swapping_one_is_caught():
    """Counts, not presence: this quote says smaller in the left subtree and larger in the right, and
    the claim changed only the first."""
    quote = ("A binary search tree stores keys so that every key in the left subtree of a node is "
             "smaller than the key of that node, and every key in the right subtree is larger.")
    claim = ("A binary search tree stores keys so that every key in the left subtree of a node is "
             "larger than the key of that node, and every key in the right subtree is larger.")
    result = check(claim, quote)
    assert result.checks["antonym_flip"]["flip"] is True
    assert result.verdict != "supported"


def test_a_quote_repeated_whole_is_supported():
    quote = "The total cost is O(n log n) in the best, average and worst case."
    assert check(quote, quote).verdict == "supported"
