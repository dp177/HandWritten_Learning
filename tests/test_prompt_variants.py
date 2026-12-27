"""The one-line probe prompt has variants, so each must change only what it claims to.

A variant that quietly changed something else would make the comparison between
variants meaningless, so the differences are pinned here rather than left to the
recorded runs to reveal.
"""
from __future__ import annotations

import pytest

from notes_after_midterms.agents.ollama_writer import PROMPT_VARIANTS, OllamaWriter
from notes_after_midterms.models import SectionPlan


class DummyClient:
    calls = 0

    def chat(self, prompt: str) -> str:
        DummyClient.calls += 1
        return "It asks for the cost of the operation."


def _plan() -> SectionPlan:
    return SectionPlan(
        plan_id="p", topic_id="t", section_id="3.1", required_outcomes=["O11"],
        depth_band="brief", depth_reason_ids=[], callbacks=[],
        retrieval_budget={"min_factual_lines": 1, "max_factual_lines": 1, "top_k": 6},
    )


EVIDENCE = "E1 stacks grow upward and pop costs O(1)"
REQUIREMENT = "Give the cost of a stack pop."


def _prompt(variant: str, restatement: str | None = None) -> str:
    writer = OllamaWriter(client=DummyClient(), prompt_variant=variant)
    return writer._one_line_prompt(_plan(), REQUIREMENT, EVIDENCE, restatement)


def test_the_variants_are_the_ones_that_were_measured():
    """The five original variants plus "skeleton", added in D122 after the prompt-shape measurement: the model
    follows LINE/QUOTE and ignores the prose rule list, so the variant asks for exactly that shape."""
    assert PROMPT_VARIANTS == ("base", "answer_criteria", "refusal_last", "restate", "selfcheck", "skeleton")


def test_an_unknown_variant_is_refused_rather_than_defaulted():
    with pytest.raises(ValueError):
        OllamaWriter(client=DummyClient(), prompt_variant="clever")


def test_base_and_answer_criteria_differ_only_in_the_refusal_rule():
    base, criteria = _prompt("base"), _prompt("answer_criteria")
    head = base.partition("3. If the evidence does not contain")[0]
    assert criteria.startswith(head)
    assert criteria[criteria.rindex("EVIDENCE\n"):] == base[base.rindex("EVIDENCE\n"):]
    assert "It answers it when one EVIDENCE line states" in criteria


def test_refusal_last_puts_the_evidence_before_the_refusal_rule():
    prompt = _prompt("refusal_last")
    assert prompt.index("EVIDENCE\n") < prompt.index("REFUSE: no evidence")
    assert prompt.index("REFUSE: no evidence") > prompt.index(EVIDENCE)


def test_the_other_variants_keep_the_evidence_last():
    for variant in ("base", "answer_criteria"):
        prompt = _prompt(variant)
        assert prompt.rstrip().endswith(EVIDENCE), variant


def test_restate_adds_the_restatement_and_nothing_else():
    with_restatement = _prompt("restate", "It asks for the cost of a pop.")
    without = _prompt("restate")
    assert "That requirement, restated: It asks for the cost of a pop." in with_restatement
    assert with_restatement.replace("That requirement, restated: It asks for the cost of a pop.\n\n", "") == without


def test_the_restate_variant_spends_one_extra_model_call():
    DummyClient.calls = 0
    writer = OllamaWriter(client=DummyClient(), prompt_variant="restate")
    writer.write_one(_plan(), [], REQUIREMENT)
    assert DummyClient.calls == 2


def test_every_variant_still_asks_for_the_citation_and_the_conditions():
    for variant in PROMPT_VARIANTS:
        prompt = _prompt(variant)
        if variant == "skeleton":
            # D121: this variant asks the model to name the sentence it used instead of an [E<n>] label, and the
            # caller resolves that quote to its span. Everything else about the contract is the same.
            assert "QUOTE: copy, word for word" in prompt
        else:
            assert "[E<n>]" in prompt
        assert "Keep every condition, quantity and bound" in prompt
        assert REQUIREMENT in prompt


def _outcome() -> dict:
    return {"outcome_id": "O11", "text": "Give the cost of a stack pop."}


def test_the_section_prompt_can_restate_the_requirements():
    DummyClient.calls = 0
    writer = OllamaWriter(client=DummyClient(), prompt_variant="restate")
    writer.write(_plan(), [], [_outcome()], None, None)
    assert DummyClient.calls == 2
    assert "That list, restated:" in writer.last_prompt


def test_the_base_section_prompt_spends_one_call_and_has_no_restatement():
    DummyClient.calls = 0
    writer = OllamaWriter(client=DummyClient(), prompt_variant="base")
    writer.write(_plan(), [], [_outcome()], None, None)
    assert DummyClient.calls == 1
    assert "restated" not in writer.last_prompt


class StyleStub:
    bullet_len_band = [5, 8]
    bullet_len_median = 7.0


def test_the_section_prompt_takes_its_word_ceiling_from_the_style_profile():
    writer = OllamaWriter(client=DummyClient(), prompt_variant="base")
    writer.write(_plan(), [], [_outcome()], StyleStub(), None)
    assert "at most 7 words" in writer.last_prompt
    assert "at most 22 words" not in writer.last_prompt


def test_without_a_profile_the_ceiling_stays_at_the_old_value():
    writer = OllamaWriter(client=DummyClient(), prompt_variant="base")
    writer.write(_plan(), [], [_outcome()], None, None)
    assert "at most 22 words" in writer.last_prompt


class ScriptedClient:
    """Answers the self-check first, then the writing call."""

    def __init__(self, decision: str, line: str) -> None:
        self.decision = decision
        self.line = line
        self.prompts: list[str] = []

    def chat(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return self.decision if len(self.prompts) == 1 else self.line


def test_the_selfcheck_variant_refuses_without_a_second_call_on_no():
    client = ScriptedClient("NO. No evidence line states the cost.", "- something [E1]")
    writer = OllamaWriter(client=client, prompt_variant="selfcheck")
    block, outcome = writer.write_one(_plan(), [], _outcome()["text"])
    assert block is None
    assert outcome["refused"] is True
    assert len(client.prompts) == 1


def test_the_selfcheck_variant_writes_after_a_yes():
    client = ScriptedClient("YES. Line E1 states the cost.", "- Cost is O(1). [E1]")
    writer = OllamaWriter(client=client, prompt_variant="selfcheck")
    _, outcome = writer.write_one(_plan(), [], _outcome()["text"])
    assert len(client.prompts) == 2
    assert outcome["refused"] is False
