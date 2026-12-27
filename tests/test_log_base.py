"""A logarithm's base is part of the quantity (round 64, D93)."""
from __future__ import annotations

from notes_after_midterms.agents.verifier import verify_claim
from notes_after_midterms.models import Claim, PageSpan


def span_for(quote: str) -> PageSpan:
    return PageSpan("span-t", "doc-t", 0, 1, None, "2.1", ["t"], 0, len(quote), quote, 10)


def check(claim_text: str, quote: str):
    return verify_claim(Claim("c", "b", claim_text, "span-t", quote), span_for(quote), {"span-t"})


def test_a_changed_logarithm_base_is_contradicted():
    quote = "A binary tree with n nodes has height at least floor(log2 n) and at most n minus one."
    claim = "A binary tree with n nodes has height at least floor(log3 n) and at most n minus one."
    result = check(claim, quote)
    assert result.verdict == "contradicted"
    assert result.checks["log_base"]["claim"] == "3"
    assert result.checks["log_base"]["quote"] == "2"


def test_the_same_base_is_left_alone():
    quote = "The height of an AVL tree is at most about 1.44 times log2 n."
    assert check(quote, quote).verdict == "supported"


def test_a_claim_that_keeps_the_quote_base_and_adds_another_is_not_a_swap():
    """Keeping the quote's base means the claim is still true of it; only a replacement is a swap."""
    quote = "The height is at most log2 n plus one."
    claim = "The height is at most log2 n plus one, and at most log3 n plus one."
    assert check(claim, quote).checks.get("log_base", {"swap": False})["swap"] is False
