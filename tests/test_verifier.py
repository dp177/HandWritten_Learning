import json
from pathlib import Path

import pytest

from notes_after_midterms.agents.verifier import verify_claim, verify_blocks
from notes_after_midterms.models import Claim, DraftBlock, PageSpan

ROOT = Path(__file__).resolve().parents[1]
AUDIT = json.loads((ROOT / "fixtures" / "heldout" / "claim_audit.json").read_text())["pairs"]


def span_for(quote: str, section: str = "2.1") -> PageSpan:
    return PageSpan("span-t", "doc-t", 0, 1, None, section, ["t"], 0, len(quote), quote, 10)


@pytest.mark.parametrize("item", AUDIT, ids=[a["audit_id"] for a in AUDIT])
def test_checker_matches_hand_labels(item):
    verdict = verify_claim(
        Claim("c", "b", item["claim"], "span-t", item["quote"]),
        span_for(item["quote"], item["section_id"]),
        {"span-t"},
    )
    assert verdict.verdict == item["label"], verdict.reason


def test_quote_must_appear_in_span():
    span = span_for("Reading or writing element i of an array costs O(1).")
    verdict = verify_claim(Claim("c", "b", "Arrays are fast.", "span-t", "Arrays are fast."), span, {"span-t"})
    assert verdict.verdict == "unsupported_source"


def test_unknown_span_id_is_refused():
    span = span_for("Anything at all.")
    verdict = verify_claim(Claim("c", "b", "Anything.", "span-missing", "Anything."), span, {"span-t"})
    assert verdict.verdict == "unsupported_source"


def test_wrong_citation_is_withheld_not_repaired():
    good = span_for("Inserting at the front of an array costs O(n).")
    other = PageSpan("span-other", "doc-t", 1, 2, None, "2.2", ["t"], 0, 30, "A stack is last in first out.", 8)
    store = type("S", (), {"get_span": staticmethod(lambda sid: {"span-t": good, "span-other": other}.get(sid))})()
    block = DraftBlock("b1", "bullet", 1, "x", [Claim("c1", "b1", "Stacks are last in first out.", "span-other", good.text)])
    kept, verdicts, withheld, repaired = verify_blocks([block], store, {"span-t", "span-other"})
    assert len(withheld) == 1
    assert withheld[0]["verdict"] == "unsupported_source"
    assert repaired == []


def test_the_dropped_condition_is_named_in_the_reason():
    quote = "Popping costs O(1) when the stack is not empty."
    span = span_for(quote)
    verdict = verify_claim(Claim("c", "b", "Popping costs O(1).", "span-t", quote), span, {"span-t"})
    assert verdict.verdict == "insufficient"
    assert "when" in verdict.reason
    assert verdict.reason.startswith("the quote is conditional on")


def _span(text: str, span_id: str = "s-1"):
    from notes_after_midterms.models import PageSpan

    return PageSpan(span_id, "doc-1", 0, 1, None, "sec-1", ["t"], 0, len(text), text, 10)


def test_a_claim_that_is_its_own_quote_is_supported_even_with_two_bounds():
    """The bound-subject check used to compare the claim's second O(n) to the quote's
    first, which invented a contradiction on a self-citation (3 of 22 in round 46)."""
    from notes_after_midterms.agents.verifier import verify_claim
    from notes_after_midterms.models import Claim

    text = ("merge sort splits the array in O(n) and merges the halves in O(n), "
            "so the tree costs O(n log n)")
    span = _span(text)
    verdict = verify_claim(Claim("c", "b", text, span.span_id, text), span, {span.span_id})
    assert verdict.verdict == "supported", verdict.reason


def test_a_claim_repeating_the_quotes_own_universal_is_not_a_strengthened_guarantee():
    """A universal the quote itself carries cannot be the claim adding a guarantee."""
    from notes_after_midterms.agents.verifier import verify_claim
    from notes_after_midterms.models import Claim

    text = ("every call is tail recursive when it is the last operation of the procedure, "
            "but that is not guaranteed on every compiler")
    span = _span(text)
    verdict = verify_claim(Claim("c", "b", text, span.span_id, text), span, {span.span_id})
    assert verdict.verdict == "supported", verdict.reason


def test_a_compound_with_one_word_swapped_is_contradicted():
    """first-in-first-out against last-in-first-out reverses the meaning while keeping
    every other word. The second label set found the checker accepting it (round 47)."""
    from notes_after_midterms.agents.verifier import verify_claim
    from notes_after_midterms.models import Claim

    quote = "A stack is a collection with last-in-first-out order."
    span = _span(quote)
    verdict = verify_claim(
        Claim("c", "b", "A stack is a collection with first-in-first-out order.", span.span_id, quote),
        span, {span.span_id})
    assert verdict.verdict == "contradicted", verdict.reason
    # and the same compound with the same words is still supported
    same = verify_claim(Claim("c2", "b", quote, span.span_id, quote), span, {span.span_id})
    assert same.verdict == "supported", same.reason


def test_a_swapped_entity_is_contradicted_but_a_narrower_claim_is_not():
    """The probe set found 24 of 30 entity swaps accepted: every word matched except the
    subject. A claim that adds a subject the quote also names is narrowing, not swapping."""
    from notes_after_midterms.agents.verifier import verify_claim
    from notes_after_midterms.models import Claim

    quote = "A stack is a collection with last-in-first-out order."
    span = _span(quote)
    swap = verify_claim(Claim("c", "b", "A queue is a collection with last-in-first-out order.",
                              span.span_id, quote), span, {span.span_id})
    assert swap.verdict == "contradicted", swap.reason
    # narrowing: the claim names the quote's own subject as well as its own
    narrow_quote = "The nodes need not be contiguous."
    narrow_span = _span(narrow_quote)
    narrow = verify_claim(Claim("c2", "b", "The nodes of a singly linked list need not be contiguous.",
                                narrow_span.span_id, narrow_quote), narrow_span, {narrow_span.span_id})
    assert narrow.verdict == "supported", narrow.reason


def test_the_positive_of_a_prohibition_is_contradicted():
    from notes_after_midterms.agents.verifier import verify_claim
    from notes_after_midterms.models import Claim

    quote = ("A red-black tree enforces that no red node has a red child and that every "
             "root-to-leaf path passes the same number of black nodes.")
    span = _span(quote)
    verdict = verify_claim(Claim("c", "b", "A red-black tree allows a red node to have a red child.",
                                 span.span_id, quote), span, {span.span_id})
    assert verdict.verdict == "contradicted", verdict.reason
    # and a quote phrased with a negation still supports a claim that keeps its words
    neg_quote = "The cost does not grow with the number of elements because no scanning is required."
    neg_span = _span(neg_quote)
    ok = verify_claim(Claim("c2", "b", "The cost does not grow with the number of elements.",
                            neg_span.span_id, neg_quote), neg_span, {neg_span.span_id})
    assert ok.verdict == "supported", ok.reason


def test_the_checker_catches_most_of_the_probe_sets_entity_swaps():
    """A rate test tied to the frozen probe set, rather than one hand-written example: the
    entity checks are worth what they catch on the probes, which is 25 of 30 after the
    first-term rule and 18 of 30 before it."""
    import json
    from pathlib import Path

    from notes_after_midterms.agents.verifier import verify_claim
    from notes_after_midterms.models import Claim

    root = Path(__file__).resolve().parents[1]
    probes = json.loads((root / "fixtures" / "probes" / "probes_v1.json").read_text())["probes"]
    swaps = [p for p in probes if p["category"] == "wrong_entity"]
    caught = 0
    for probe in swaps:
        span = _span(probe["quote"])
        verdict = verify_claim(Claim("c", "b", probe["claim"], span.span_id, probe["quote"]),
                               span, {span.span_id})
        caught += verdict.verdict != "supported"
    assert caught >= 25, f"{caught}/{len(swaps)}"
