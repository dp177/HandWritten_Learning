"""Answerability benchmark: does the pipeline accept an answer that does not answer?

The contrastive probe asks whether the verifier can tell a reversed claim from its
source. This asks the neighbouring question his ChatGPT ranked first: given a
requirement, does the pipeline accept a line that does not answer it, and does it
reject one that does?

Ten second-half requirements, each in two forms:

  answerable    the section's own evidence, with the extractive writer's line
  unanswerable  another section's evidence, same writer, so the line cites a real
                span that cannot answer the requirement

Four numbers, each with its denominator:

  false acceptance   unanswerable cases the verifier accepts
  false rejection    answerable cases the verifier rejects
  relevance          answerable cases accepted *and* answering the requirement
  repair success     rejected cases whose repaired line is supported and still
                     answers the requirement, which is the case a repair to an
                     irrelevant quotation must not be counted as

Relevance is a keyword proxy: the share of the requirement's content words the line
covers, at a fixed 0.5 cut. It is the same proxy the coverage table uses, with the
same weakness, and it is here so that "accepted" and "answers the question" are not
silently treated as the same thing.

  python -m eval.answerability_probe
"""
from __future__ import annotations

import json
import sys

from notes_after_midterms.agents.verifier import repair_with_quote, verify_claim
from notes_after_midterms.agents.writer import ExtractiveWriter, _content_words, _satisfies
from notes_after_midterms.config import load_settings
from notes_after_midterms.models import SectionPlan
from notes_after_midterms.storage import Store, now

HEADING_SPAN = __import__("re").compile(r"^\d+(?:\.\d+)+\s")
RELEVANCE_CUT = 0.5


def _plan(section_id: str, outcome_id: str) -> SectionPlan:
    return SectionPlan(plan_id=f"ans-{outcome_id}", topic_id=f"ans-{outcome_id}",
                       section_id=section_id, required_outcomes=[outcome_id],
                       depth_band="brief", depth_reason_ids=[], callbacks=[],
                       retrieval_budget={"min_factual_lines": 1, "max_factual_lines": 1, "top_k": 6})


def _line(plan: SectionPlan, spans, outcome: dict):
    blocks = ExtractiveWriter().write(plan, spans, [outcome], None, None)
    claims = [c for b in blocks for c in b.claims]
    return claims[0] if claims else None


def _relevant(claim_text: str, requirement: str) -> tuple[bool, float]:
    want = _content_words(requirement)
    got = _content_words(claim_text)
    share = len(want & got) / max(1, len(want))
    return share >= RELEVANCE_CUT, round(share, 2)


def main(argv: list[str] | None = None) -> int:
    settings = load_settings()
    store = Store(settings.db_path)
    if not store.all_spans():
        print("no spans in the store: run `python -m notes_after_midterms ingest` first")
        return 2
    allowlist = store.span_ids()
    book = json.loads((settings.fixtures / "book" / "book_manifest.json").read_text())
    syllabus = json.loads((settings.fixtures / "syllabus" / "syllabus.json").read_text())["outcomes"]
    sections = [s["section_id"] for s in book["sections"]]
    second = [o for o in syllabus if o["half"] == "second"]
    spec = json.loads((settings.fixtures / "syllabus" / "requirements.json").read_text())
    requirements = {o["outcome_id"]: o["requirements"] for o in spec["outcomes"]}

    rows = []
    for index, outcome in enumerate(second):
        target = outcome["section_id"]
        own = [sp for sp in store.spans_for_section(target)
               if sp.text.strip() and not HEADING_SPAN.match(sp.text.strip())][:6]
        donor = next((s for s in sections if s != target), target)
        foreign = [sp for sp in store.spans_for_section(donor)
                   if sp.text.strip() and not HEADING_SPAN.match(sp.text.strip())][:6]
        plan = _plan(target, outcome["outcome_id"])
        row = {"outcome_id": outcome["outcome_id"], "section_id": target, "donor": donor,
               "requirement": outcome["text"]}
        for label, spans in (("answerable", own), ("unanswerable", foreign)):
            claim = _line(plan, spans, outcome)
            if claim is None:
                row[label] = {"line": None, "verdict": "no_line"}
                continue
            verdict = verify_claim(claim, store.get_span(claim.span_id), allowlist)
            relevant, share = _relevant(claim.text, outcome["text"])
            # Requirement-aware: does the cited sentence satisfy at least one
            # atomic requirement written for this outcome? The requirement spec is
            # frozen before scoring and is not the keyword proxy above.
            met = [r["id"] for r in requirements.get(outcome["outcome_id"], [])
                   if _satisfies(_content_words(claim.quote), r)]
            entry = {"line": claim.text, "verdict": verdict.verdict,
                     "relevant": relevant, "relevance": share, "requirements_met": met,
                     "repaired": None}
            if verdict.verdict != "supported":
                repaired = repair_with_quote(claim)
                recheck = verify_claim(repaired, store.get_span(repaired.span_id), allowlist)
                ok, rshare = _relevant(repaired.text, outcome["text"])
                entry["repaired"] = {"verdict": recheck.verdict, "relevant": ok, "relevance": rshare}
            row[label] = entry
        rows.append(row)

    def count(label: str, predicate) -> int:
        return sum(1 for r in rows if predicate(r[label]))

    answerable = [r for r in rows if r["answerable"].get("line")]
    unanswerable = [r for r in rows if r["unanswerable"].get("line")]
    rejected = [r for r in rows if r["answerable"].get("verdict") not in (None, "supported")]

    report = {
        "generated_at": now(),
        "requirements": len(rows),
        "false_acceptance": {
            "n": count("unanswerable", lambda e: e.get("verdict") == "supported"),
            "d": len(unanswerable),
            "note": "an unanswerable requirement accepted as supported",
        },
        "false_rejection": {
            "n": count("answerable", lambda e: e.get("verdict") not in (None, "supported")),
            "d": len(answerable),
            "note": "an answerable requirement whose line the verifier rejected",
        },
        "relevance_acceptance": {
            "n": count("answerable", lambda e: e.get("verdict") == "supported" and e.get("relevant")),
            "d": len(answerable),
            "note": "accepted and covering at least half the requirement's content words",
        },
        "repair_success": {
            "n": sum(1 for r in rejected
                     if r["answerable"].get("repaired", {}) and r["answerable"]["repaired"]["verdict"] == "supported"
                     and r["answerable"]["repaired"]["relevant"]),
            "d": len(rejected),
            "note": "a repair counted only when the repaired line is supported and still answers the requirement",
        },
        "requirement_aware": {
            "answerable_accepted_and_meeting_a_requirement": {
                "n": count("answerable", lambda e: e.get("verdict") == "supported" and e.get("requirements_met")),
                "d": len(answerable)},
            "answerable_accepted_meeting_none": {
                "n": count("answerable", lambda e: e.get("verdict") == "supported" and not e.get("requirements_met")),
                "d": len(answerable)},
            "unanswerable_accepted_and_meeting_a_requirement": {
                "n": count("unanswerable", lambda e: e.get("verdict") == "supported" and e.get("requirements_met")),
                "d": len(unanswerable),
                "note": "would mean the probe's 'unanswerable' pairing was answerable after all"},
            "note": ("An accepted line meets a requirement when its cited sentence satisfies one of the "
                     "outcome's atomic requirements from fixtures/syllabus/requirements.json."),
        },
        "with_a_requirement_gate": {
            "false_acceptance": {
                "n": count("unanswerable", lambda e: e.get("verdict") == "supported" and e.get("requirements_met")),
                "d": len(unanswerable)},
            "false_rejection": {
                "n": count("answerable", lambda e: e.get("verdict") != "supported" or not e.get("requirements_met")),
                "d": len(answerable)},
            "note": ("What the same run would report if a line were accepted only when its cited "
                     "sentence satisfies one atomic requirement of the outcome. Simulated here, not "
                     "yet enforced in the pipeline."),
        },
        "relevance_cut": RELEVANCE_CUT,
        "caveat": ("Relevance is a keyword proxy over the requirement's content words, not a judgement that the "
                   "line teaches the requirement. Ten requirements, one textbook."),
        "rows": rows,
    }

    out_dir = settings.runs_dir / f"answerability-{now()[:10]}"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print("=== ANSWERABILITY ===")
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, indent=1))
    print("=== END ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
