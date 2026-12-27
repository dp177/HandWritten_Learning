"""The quantifier flip: a claim asserting some of what the quote denies (round 58)."""
from __future__ import annotations

from notes_after_midterms.agents.verifier import verify_claim
from notes_after_midterms.models import Claim, PageSpan


def span_for(quote: str) -> PageSpan:
    return PageSpan("span-t", "doc-t", 0, 1, None, "2.1", ["t"], 0, len(quote), quote, 10)


def verdict(claim_text: str, quote: str) -> str:
    return verify_claim(Claim("c", "b", claim_text, "span-t", quote), span_for(quote), {"span-t"}).verdict


def test_a_claim_that_asserts_some_of_what_the_quote_denies_is_contradicted():
    cases = [
        ("The cost does not grow with the number of elements because some scanning is required.",
         "The cost does not grow with the number of elements because no scanning is required."),
        ("The nodes need always be contiguous.", "The nodes need not be contiguous."),
        ("A leaf is a node with some children.", "A leaf is a node with no children."),
        ("Rotations cost O(1) and change some key ordering.", "Rotations cost O(1) and change no key ordering."),
    ]
    for claim_text, quote in cases:
        assert verdict(claim_text, quote) == "contradicted", claim_text


def test_a_claim_that_repeats_a_quote_carrying_both_a_quantifier_and_a_negator_is_supported():
    """The positive control. The first version of the rule rejected this self-quote, which is
    exactly the failure mode the comment above the negation check warns about."""
    text = ("Every correct recursive procedure has at least one base case, which is solved without "
            "a further call, and a recursive case that moves strictly closer to a base case.")
    assert verdict(text, text) == "supported"


def test_a_quantifier_far_from_the_denied_term_does_not_flip():
    """The quantifier has to be about the denied term. "Every" opening the sentence says nothing
    about whether the cost is no more than linear."""
    claim = "Every section begins with a definition. The cost is no more than linear."
    quote = "The cost is no more than linear."
    assert verdict(claim, quote) == "supported"
