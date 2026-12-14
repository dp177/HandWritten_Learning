"""Planner: decide what a section needs before any prose exists.

It receives the syllabus outcomes for the section, the checked topic signals and
the ids of evidence it is allowed to use. It can ask for one more retrieval pass
or abstain. It cannot change a depth band: bands come from measured evidence and
fixed rules, and the planner may only flag one for review.
"""
from __future__ import annotations

from ..config import DEPTH_BUDGET
from ..models import SectionPlan, TopicSignal, stable_id


def plan_section(
    section_id: str,
    topic_label: str,
    outcomes: list[dict],
    earlier_topics: list[TopicSignal],
    transfer: tuple[str, str, list[str]],
    callbacks: list[dict],
    allowed_span_ids: set[str],
    trace=None,
) -> SectionPlan:
    band, reason, support_ids = transfer
    required = [o["outcome_id"] for o in outcomes if o["section_id"] == section_id]
    if not required:
        required = [o["outcome_id"] for o in outcomes]

    lo, hi = DEPTH_BUDGET.get(band, DEPTH_BUDGET["standard"])
    # The band sets the length a student asked for; the ceiling is the most the
    # writer may use when requirements would otherwise go uncovered. A fifth of the
    # band, rounded up, and a hard ceiling rather than a target.
    ceiling = hi + -(-hi // 5)
    budget = {"top_k": 6, "token_cap": 2000, "max_factual_lines": hi,
              "ceiling_factual_lines": ceiling, "min_factual_lines": lo}

    abstain = False
    abstain_reason = None
    if not allowed_span_ids:
        abstain = True
        abstain_reason = "no allowed evidence for this section"

    plan = SectionPlan(
        plan_id=stable_id("plan", section_id, band, ",".join(required)),
        topic_id=stable_id("top", section_id),
        section_id=section_id,
        required_outcomes=required,
        depth_band=band,
        depth_reason_ids=support_ids,
        callbacks=callbacks,
        retrieval_budget=budget,
        abstain=abstain,
        abstain_reason=abstain_reason,
    )
    if trace is not None:
        trace.decide(
            "planner",
            "section_planned",
            {"section_id": section_id, "band": band, "reason": reason, "outcomes": len(required),
             "callbacks": len(callbacks), "abstain": abstain},
        )
    return plan
