"""The skeleton first-pass variant: LINE/QUOTE output, span resolved from the model's own quote (D122)."""
from __future__ import annotations

from pathlib import Path

from notes_after_midterms.agents.ollama_writer import OllamaWriter, _parse_skeleton
from notes_after_midterms.models import PageSpan

ROOT = Path(__file__).resolve().parents[1]


class StubClient:
    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.prompts: list[str] = []
        self.model = "stub"

    def chat(self, user: str, **kwargs) -> str:
        self.prompts.append(user)
        return self.reply


class Plan:
    plan_id = "plan-test"
    section_id = "3.1"
    depth_band = "medium"
    retrieval_budget = {"max_factual_lines": 3}
    required_outcomes: list[str] = []


SPAN = PageSpan("span-1", "doc-1", 0, 1, None, "3.1", ["3.1"], 0, 60,
                "Recursion depth is a space cost. A stack frame holds one active call.", 10)


def test_the_skeleton_prompt_asks_for_two_labelled_lines():
    writer = OllamaWriter(client=StubClient("LINE: a.\nQUOTE: b."), prompt_variant="skeleton")
    prompt = writer._one_line_prompt(Plan(), "What costs does recursion depth carry?", "[E1] Recursion depth is a space cost.")
    assert "LINE: one factual sentence" in prompt and "QUOTE: copy, word for word" in prompt
    assert "Rules:" not in prompt, "the prose rule list is what this variant replaces"


def test_the_quote_resolves_to_the_span_that_contains_it():
    reply = ("LINE: Recursion depth costs stack space.\n"
             "QUOTE: Recursion depth is a space cost.")
    writer = OllamaWriter(client=StubClient(reply), prompt_variant="skeleton")
    block, outcome = writer.write_one(Plan(), [SPAN], "What costs does recursion depth carry?")
    assert block is not None, outcome
    assert block.claims[0].span_id == "span-1"
    assert block.claims[0].quote == "Recursion depth is a space cost"


def test_a_quote_that_matches_no_span_is_uncited_not_accepted():
    reply = ("LINE: Recursion depth costs stack space.\n"
             "QUOTE: A sentence that appears nowhere in the evidence.")
    writer = OllamaWriter(client=StubClient(reply), prompt_variant="skeleton")
    block, outcome = writer.write_one(Plan(), [SPAN], "What costs does recursion depth carry?")
    assert block is None
    assert outcome["uncited"], "an unmatched quote has to be recorded, not silently kept"


def test_parse_skeleton_ignores_extra_lines():
    line, quote = _parse_skeleton("Sure.\nLINE: one fact.\nQUOTE: \"the evidence sentence.\"\n")
    assert line == "one fact" and quote == "the evidence sentence"
