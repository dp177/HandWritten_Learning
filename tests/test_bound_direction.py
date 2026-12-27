"""A bound stated in the opposite direction is a contradiction (round 61)."""
from __future__ import annotations

from notes_after_midterms.agents.verifier import verify_claim
from notes_after_midterms.models import Claim, PageSpan


def span_for(quote: str) -> PageSpan:
    return PageSpan("span-t", "doc-t", 0, 1, None, "2.1", ["t"], 0, len(quote), quote, 10)


def verdict(claim_text: str, quote: str) -> str:
    return verify_claim(Claim("c", "b", claim_text, "span-t", quote), span_for(quote), {"span-t"}).verdict


def test_the_same_quantity_bounded_the_other_way_is_contradicted():
    quote = "A binary tree with n nodes has height at least floor(log2 n) and at most n minus one."
    claim = "A binary tree with n nodes has height at most floor(log2 n) and at most n minus one."
    assert verdict(claim, quote) == "contradicted"


def test_a_claim_that_keeps_one_of_two_bounds_is_supported():
    """The positive control. Repeating one of the quote's two bounds narrows the statement; it does
    not reverse it. A rule that rejected this would reject most honest notes."""
    quote = "A binary tree with n nodes has height at least floor(log2 n) and at most n minus one."
    claim = "A binary tree with n nodes has height at most n minus one."
    assert verdict(claim, quote) == "supported"


def test_a_bound_on_a_different_quantity_is_not_a_flip():
    """The expression has to match, not just the direction word. The verdict here is contradicted by
    the older subject check (heap against binary tree), so the assertion is on this rule's own guard:
    a test that asserted the verdict would be pinning another rule's behaviour."""
    from notes_after_midterms.agents.verifier import verify_claim as check
    from notes_after_midterms.models import Claim

    quote = "A binary tree with n nodes has height at least floor(log2 n)."
    claim = "Insertion into a heap costs at most log2 n steps."
    result = check(Claim("c", "b", claim, "span-t", quote), span_for(quote), {"span-t"})
    assert result.checks["bound_direction"]["flip"] is False
