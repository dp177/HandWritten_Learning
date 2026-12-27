"""A substituted algorithm or traversal is a contradiction (round 67, D96)."""
from __future__ import annotations

from notes_after_midterms.agents.verifier import verify_claim
from notes_after_midterms.models import Claim, PageSpan


def span_for(quote: str) -> PageSpan:
    return PageSpan("span-t", "doc-t", 0, 1, None, "2.1", ["t"], 0, len(quote), quote, 10)


def check(claim_text: str, quote: str):
    return verify_claim(Claim("c", "b", claim_text, "span-t", quote), span_for(quote), {"span-t"})


def test_a_swapped_traversal_is_contradicted():
    quote = "In a binary search tree, in-order traversal lists the keys in sorted order."
    claim = "In a binary search tree, pre-order traversal lists the keys in sorted order."
    result = check(claim, quote)
    assert result.verdict == "contradicted"
    assert result.checks["algorithm_swap"]["gained"] == "pre-order"


def test_a_substitution_inside_a_sentence_naming_two_traversals_is_caught():
    """Counts per member: no new name appears here, one is simply repeated where the other was."""
    quote = "Pre-order visits the node first and post-order visits it last."
    claim = "post-order visits the node first and post-order visits it last."
    assert check(claim, quote).checks["algorithm_swap"]["swap"] is True


def test_a_claim_that_names_only_one_of_the_quotes_two_is_not_a_substitution():
    """Narrowing is not substituting: dropping a mention loses a count but gains none."""
    quote = "Pre-order visits the node first and post-order visits it last."
    claim = "Post-order visits the node last."
    assert check(claim, quote).checks.get("algorithm_swap", {"swap": False})["swap"] is False


def test_a_swapped_side_of_one_structure_is_a_substitution():
    """D97: the two sides of one structure are the same kind of substitution as two algorithms."""
    quote = ("A binary search tree stores keys so that every key in the left subtree of a node is "
             "smaller than the key of that node.")
    claim = ("A binary search tree stores keys so that every key in the right subtree of a node is "
             "smaller than the key of that node.")
    result = check(claim, quote)
    assert result.checks["algorithm_swap"]["swap"] is True
    assert result.verdict != "supported"
