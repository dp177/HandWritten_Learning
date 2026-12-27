"""The model repair attempt: order, fallback, and what it is told.

The point of the attempt is that a kept line can be written by the model instead of
copied from the evidence, so the tests pin three things: the model is asked first,
the exact quote is still the fallback, and the model is told why the line failed.
"""
from __future__ import annotations

from notes_after_midterms.agents.ollama_writer import OllamaWriter
from notes_after_midterms.agents.verifier import verify_blocks
from notes_after_midterms.models import Claim, DraftBlock, PageSpan

QUOTE = "Inserting at the front of an array costs O(n), because every element shifts."
# A line the checker actually rejects: it states a different cost from the quote.
WRONG = "Inserting at the front costs O(1)."


def _span() -> PageSpan:
    return PageSpan("span-t", "doc-t", 0, 1, None, "2.1", ["t"], 0, len(QUOTE), QUOTE, 10)


def _store(span: PageSpan):
    return type("S", (), {"get_span": staticmethod(lambda sid: span if sid == span.span_id else None)})()


def _block(text: str) -> DraftBlock:
    return DraftBlock("b1", "bullet", 1, text, [Claim("c1", "b1", text, "span-t", QUOTE)])


def test_a_good_model_candidate_is_kept_and_labelled_as_a_model_repair():
    span = _span()
    candidate = "Inserting at the front of an array costs O(n)."
    kept, verdicts, withheld, repaired = verify_blocks(
        [_block(WRONG)], _store(span), {"span-t"},
        repair_fn=lambda claim, span, verdict: candidate)
    assert withheld == []
    assert repaired[0]["method"] == "model"
    assert kept[0].claims[0].text.startswith("Inserting at the front of an array costs O(n)")


def test_a_failing_model_candidate_falls_back_to_the_exact_quote():
    span = _span()
    kept, verdicts, withheld, repaired = verify_blocks(
        [_block(WRONG)], _store(span), {"span-t"},
        repair_fn=lambda claim, span, verdict: "Inserting at the front costs O(1) in every case.")
    assert withheld == []
    assert repaired[0]["method"] == "quote"
    assert kept[0].claims[0].text == QUOTE


def test_a_refused_model_repair_falls_back_to_the_exact_quote():
    span = _span()
    kept, verdicts, withheld, repaired = verify_blocks(
        [_block(WRONG)], _store(span), {"span-t"},
        repair_fn=lambda claim, span, verdict: None)
    assert repaired[0]["method"] == "quote"


def test_without_a_repair_function_nothing_is_asked_and_the_quote_is_used():
    span = _span()
    kept, verdicts, withheld, repaired = verify_blocks(
        [_block(WRONG)], _store(span), {"span-t"})
    assert repaired[0]["method"] == "quote"


class RecordingClient:
    def __init__(self, reply: str) -> None:
        self.prompts: list[str] = []
        self.reply = reply

    def chat(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return self.reply


def test_the_model_is_told_the_rejected_line_and_the_reason():
    span = _span()
    client = RecordingClient("Inserting at the front of an array costs O(n) because every element shifts. [E1]")
    writer = OllamaWriter(client=client)
    verdict = type("V", (), {"reason": "the line drops the bound the evidence states", "verdict": "insufficient"})()
    claim = Claim("c1", "b1", WRONG, "span-t", QUOTE)
    text = writer.repair_claim(claim, span, verdict)
    prompt = client.prompts[0]
    assert WRONG in prompt
    assert "the line drops the bound the evidence states" in prompt
    assert QUOTE in prompt
    assert text is not None and text.endswith(".")
    assert "[E1]" not in text


def test_a_refusal_from_the_model_returns_nothing():
    span = _span()
    writer = OllamaWriter(client=RecordingClient("REFUSE: no evidence in these lines"))
    verdict = type("V", (), {"reason": "insufficient", "verdict": "insufficient"})()
    assert writer.repair_claim(Claim("c1", "b1", "x", "span-t", QUOTE), span, verdict) is None


def test_the_append_style_asks_for_the_smallest_change():
    span = _span()
    client = RecordingClient("Inserting at the front of an array costs O(n), when every element shifts. [E1]")
    writer = OllamaWriter(client=client)
    verdict = type("V", (), {"reason": "the quote is conditional on when and the claim drops the condition",
                             "verdict": "insufficient"})()
    writer.repair_claim(Claim("c1", "b1", WRONG, "span-t", QUOTE), span, verdict, style="append")
    prompt = client.prompts[0]
    # D118: the old wording ("change as little as possible, keep the rejected line's words") produced verbatim
    # copies on all sixteen withheld rows measured, even through the model's chat template. The prompt now names
    # the output line explicitly, which is the shape the measurement scripts got rewrites from.
    assert "LINE: the corrected sentence" in prompt
    assert "the quote is conditional on when" in prompt
    assert "Rewrite the line so that it keeps every condition" not in prompt


def test_the_rewrite_style_is_still_the_default():
    span = _span()
    client = RecordingClient("x [E1]")
    writer = OllamaWriter(client=client)
    verdict = type("V", (), {"reason": "r", "verdict": "insufficient"})()
    writer.repair_claim(Claim("c1", "b1", WRONG, "span-t", QUOTE), span, verdict)
    assert "Rewrite the line so that it keeps every condition" in client.prompts[0]


def test_the_run_reports_the_repair_method_and_the_copied_share():
    """A count that is only written into run metadata reads as zero everywhere else.

    Round 15's "0 repaired by the model" was this bug: the number existed in the
    saved run row and not in the result the probe reads. This pins both keys onto
    the returned result so a run cannot report a zero it never measured.
    """
    import inspect

    from notes_after_midterms import orchestrator

    source = inspect.getsource(orchestrator.run_section)
    returned = source[source.index("    return {"):]
    assert '"repaired_by_model"' in returned
    assert '"copied"' in returned


def test_a_second_attempt_is_told_the_reason_for_the_failed_first_attempt():
    """The retry must be told what went wrong with the candidate, not the original line."""
    quote = "Popping costs O(1) when the stack is not empty."
    span = PageSpan("span-c", "doc-t", 0, 1, None, "2.2", ["t"], 0, len(quote), quote, 10)
    store = type("S", (), {"get_span": staticmethod(lambda sid: span)})()
    block = DraftBlock("b1", "bullet", 1, "Popping costs O(1).",
                       [Claim("c1", "b1", "Popping costs O(1).", "span-c", quote)])
    told: list[str] = []

    def repair(claim, span, verdict):
        told.append(verdict.reason)
        return "Popping is cheap." if len(told) == 1 else quote

    kept, verdicts, withheld, repaired = verify_blocks([block], store, {"span-c"},
                                                       repair_fn=repair, repair_attempts=2)
    assert len(told) == 2
    assert "conditional on when" in told[0]
    # The retry is a fresh verdict on the candidate; whether its wording changes
    # depends on what the model returned, so that is not asserted here.
    assert repaired[0]["method"] == "model"
    assert kept[0].claims[0].text == quote
    assert repaired[0]["first_pass_reason"] == told[0]


def test_two_failed_attempts_still_fall_back_to_the_quote():
    span = _span()
    kept, verdicts, withheld, repaired = verify_blocks(
        [_block(WRONG)], _store(span), {"span-t"},
        repair_fn=lambda claim, span, verdict: "Inserting at the front costs O(1) in every case.",
        repair_attempts=2)
    assert repaired[0]["method"] == "quote"
    assert kept[0].claims[0].text == QUOTE


def test_the_rendered_section_says_how_many_lines_are_copies():
    from notes_after_midterms.render import render_markdown

    span = _span()
    store = _store(span)
    written = Claim("c1", "b1", "Inserting at the front of an array costs O(n).", "span-t", QUOTE)
    copied = Claim("c2", "b1", QUOTE, "span-t", QUOTE)
    block = DraftBlock("b1", "bullet", 1, written.text, [written, copied])
    markdown = render_markdown([block], store, "2.1", "Arrays", "brief")
    assert "_lines: 2, of which 1 are the cited sentence word for word_" in markdown
    assert "_depth: brief (from notebook page count)_" in markdown
