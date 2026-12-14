"""Writer: turn an approved plan into notes, with a source on every factual line.

Two implementations, both producing the same records:

* `ExtractiveWriter` builds each line from an exact sentence of a supplied span.
  It cannot state anything the evidence does not contain, so it is the honest
  default and the path for material that must not leave the machine.
* `NaiveWriter` deliberately drops conditions, changes quantities and adds
  "always". It exists so the faithfulness harness has a failure to catch; a
  harness that has never failed anything proves nothing.

Neither can widen the scope, choose a source, or write a line without a span id.
"""
from __future__ import annotations

import re

from ..models import Claim, DraftBlock, PageSpan, SectionPlan, StyleProfile, stable_id

STOP = set("the a an of to in and or for is are was were be been with that this it its as at by from on into than then when if each every all not no".split())
CLAUSE_CUT = re.compile(r",\s+(?=(?:because|so|which|while|but)\b)")
SENTENCE = re.compile(r"(?<=[.!?])\s+")


def _fold(word: str) -> str:
    """Fold a plural, so an outcome asking about "traversals" can match a sentence
    that says "traversal". Without this the traversal sentence in section 3.1 was
    retrieved, relevant, and scored zero against the outcome that needed it."""
    if len(word) > 5 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _content_words(text: str) -> set[str]:
    return {_fold(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) > 2}


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in SENTENCE.split(text) if s.strip()]


def _trim(text: str, max_words: int = 22) -> str:
    """Shorten only at a real clause boundary.

    Cutting at a word count is how a note ends up saying "in the set minus one,
    zero" when the source said "minus one, zero and one". A prefix is still a
    substring of the quote, so a substring check would pass it. If there is no
    clause boundary the sentence stays whole and the line is longer.
    """
    if len(text.split()) <= max_words:
        return text
    cut = CLAUSE_CUT.split(text, maxsplit=1)[0]
    if len(cut.split()) <= max_words:
        return cut
    return text


HEADING_SPAN = re.compile(r"^\d+(?:\.\d+)+\s")


def _satisfies(words: set[str], requirement: dict) -> bool:
    """A requirement is met by one sentence when every group in it has a hit."""
    return all({_fold(w) for w in group} & words for group in requirement["all_of"])


def _cover_requirements(spans: list[PageSpan], requirements: list[dict], limit: int,
                        ceiling: int) -> tuple[list[tuple[PageSpan, str]], int]:
    """Greedy set cover over the frozen requirements.

    Each candidate sentence is mapped to the requirements it satisfies; the
    sentence covering the most still-uncovered requirements is taken, repeatedly.
    The band's line budget is spent first, and the ceiling is only reached while a
    requirement that some remaining sentence could satisfy is still uncovered,
    which is what keeps this from becoming padding.
    """
    candidates: list[tuple[int, PageSpan, str, set[str]]] = []
    for order, span in enumerate(spans):
        if HEADING_SPAN.match(span.text.strip()):
            continue
        for sent in _sentences(span.text):
            words = _content_words(sent)
            if words:
                candidates.append((order, span, sent, words))

    uncovered = {r["id"] for r in requirements}
    by_id = {r["id"]: r for r in requirements}
    chosen: list[tuple[PageSpan, str]] = []
    used: set[int] = set()
    extra = 0
    while uncovered:
        best = None
        for index, (order, span, sent, words) in enumerate(candidates):
            if index in used:
                continue
            hit = {rid for rid in uncovered if _satisfies(words, by_id[rid])}
            if not hit:
                continue
            key = (len(hit), -order)
            if best is None or key > best[0]:
                best = (key, index, hit)
        if best is None:
            break
        if len(chosen) >= ceiling:
            break
        _, index, hit = best
        chosen.append((candidates[index][1], candidates[index][2]))
        used.add(index)
        uncovered -= hit
        if len(chosen) >= limit:
            extra += 1
    return chosen, extra


def _pick_sentences(spans: list[PageSpan], outcomes: list[dict], limit: int) -> list[tuple[PageSpan, str]]:
    """Sentences that best cover the required outcomes, in page order.

    Outcome first, not score first. Every required outcome that any sentence
    speaks to gets one sentence before any outcome gets a second, because a
    section that explains one outcome five times has not covered the section.
    Whatever budget is left over goes to the best remaining sentences, which is
    what used to be the whole rule.

    A span that is only a subsection heading is structure, not evidence, so it is
    never offered to the writer as a sentence to cite.
    """
    wanted: list[set[str]] = [_content_words(o["text"]) for o in outcomes]
    candidates: list[tuple[float, int, PageSpan, str]] = []
    for order, span in enumerate(spans):
        if HEADING_SPAN.match(span.text.strip()):
            continue
        for sent in _sentences(span.text):
            words = _content_words(sent)
            if not words:
                continue
            scores = [len(words & w) / max(1, len(w)) for w in wanted]
            candidates.append((max(scores, default=0.0), order, span, sent))

    chosen: list[tuple[PageSpan, str]] = []
    taken: set[int] = set()

    def take(index: int) -> None:
        _, order, span, sent = candidates[index]
        chosen.append((span, sent))
        taken.add(index)

    # One sentence per outcome, best first, so a shared sentence is not spent on
    # an outcome that a later one needs more.
    per_outcome: list[tuple[float, int]] = []
    for target in range(len(wanted)):
        best = None
        for index, (_, _, _, sent) in enumerate(candidates):
            if index in taken:
                continue
            words = _content_words(sent)
            score = len(words & wanted[target]) / max(1, len(wanted[target]))
            if score <= 0.0:
                continue
            if best is None or score > best[0]:
                best = (score, index)
        if best is not None:
            per_outcome.append(best)
    for score, index in sorted(per_outcome, key=lambda x: -x[0]):
        if len(chosen) >= limit:
            break
        if index not in taken:
            take(index)

    for index in sorted(range(len(candidates)), key=lambda i: (-candidates[i][0], candidates[i][1])):
        if len(chosen) >= limit:
            break
        if index not in taken:
            take(index)

    chosen.sort(key=lambda x: x[0].span_id)
    return chosen


class ExtractiveWriter:
    name = "extractive"

    def write(self, plan: SectionPlan, spans: list[PageSpan], outcomes: list[dict], style: StyleProfile | None,
              trace=None, requirements: list[dict] | None = None) -> list[DraftBlock]:
        lo, hi = plan.retrieval_budget["min_factual_lines"], plan.retrieval_budget["max_factual_lines"]
        ceiling = plan.retrieval_budget.get("ceiling_factual_lines", hi)
        required = [o for o in outcomes if o["outcome_id"] in plan.required_outcomes]
        # Selection is the outcome-first rule. Greedy set cover over the requirements
        # is measured here, not used: it swapped which requirement failed and lost a
        # keyword-covered outcome on every section it touched, because the
        # requirement matcher is coarse enough to prefer a cheap sentence that
        # happens to contain the right nouns. What it is good for is the budget
        # question, so the trace records how many lines a cover would need.
        cover: list[tuple[PageSpan, str]] = []
        if requirements:
            cover, _ = _cover_requirements(spans, requirements, hi, ceiling)
        picked = _pick_sentences(spans, required, hi)
        if len(picked) < lo:
            picked = _pick_sentences(spans, required, lo)
        if trace is not None:
            trace.decide("writer", "requirements_measured", {
                "section_id": plan.section_id, "requirements": len(requirements or []),
                "lines_used": len(picked), "band_budget": hi, "ceiling": ceiling,
                "lines_a_cover_needs": len(cover),
                "cover_exceeds_budget": bool(requirements) and len(cover) > hi,
            })

        blocks: list[DraftBlock] = []
        heading = next((s.heading_path[0] for s in spans if s.heading_path), plan.section_id)
        blocks.append(
            DraftBlock(
                block_id=stable_id("dblk", plan.plan_id, "h"),
                block_type="heading",
                indent_level=0,
                text=heading,
                claims=[],
                section_id=plan.section_id,
                depth_band=plan.depth_band,
            )
        )
        seen_subsections: set[str] = set()
        for i, (span, sent) in enumerate(picked):
            subsection = span.heading_path[-1] if len(span.heading_path) > 1 else None
            if subsection and subsection not in seen_subsections and not HEADING_SPAN.match(subsection) is None:
                seen_subsections.add(subsection)
                blocks.append(
                    DraftBlock(
                        block_id=stable_id("dblk", plan.plan_id, "sub", subsection),
                        block_type="subheading",
                        indent_level=0,
                        text=subsection,
                        claims=[],
                        section_id=plan.section_id,
                        depth_band=plan.depth_band,
                    )
                )
            text = _trim(sent)
            claim = Claim(
                claim_id=stable_id("clm", plan.plan_id, span.span_id, str(i)),
                block_id=stable_id("dblk", plan.plan_id, str(i)),
                text=text,
                span_id=span.span_id,
                quote=sent,
                kind="fact",
            )
            blocks.append(
                DraftBlock(
                    block_id=claim.block_id,
                    block_type="bullet",
                    indent_level=1,
                    text=text,
                    claims=[claim],
                    section_id=plan.section_id,
                    depth_band=plan.depth_band,
                )
            )
        for cb in plan.callbacks:
            blocks.append(
                DraftBlock(
                    block_id=stable_id("dblk", plan.plan_id, "cb", cb.get("to", "")),
                    block_type="bullet",
                    indent_level=1,
                    text=cb.get("text", ""),
                    claims=[
                        Claim(
                            claim_id=stable_id("clm", plan.plan_id, "cb", cb.get("to", "")),
                            block_id=stable_id("dblk", plan.plan_id, "cb", cb.get("to", "")),
                            text=cb.get("text", ""),
                            span_id=cb.get("span_id", ""),
                            quote=cb.get("quote", ""),
                            kind="bridge",
                        )
                    ],
                    section_id=plan.section_id,
                    depth_band=plan.depth_band,
                )
            )
        if trace is not None:
            trace.decide("writer", "draft_written", {"section_id": plan.section_id, "writer": self.name,
                                                     "blocks": len(blocks), "claims": sum(len(b.claims) for b in blocks)})
        return blocks


class NaiveWriter(ExtractiveWriter):
    """Produces plausible, unfaithful lines on purpose."""

    name = "naive"

    def _mutate(self, text: str) -> str:
        out = text
        out = re.sub(r",?\s+(?:when|if|while|assuming|provided)\s+[^,.;]+", "", out)
        out = re.sub(r"\bIn a balanced\b", "In a", out)
        out = out.replace("O(log n)", "O(1)").replace("O(n log n)", "O(n)")
        out = out.replace("requires O(n) extra space", "sorts in place")
        if "costs O(1)" in out and "always" not in out:
            out = out.replace("costs O(1)", "always costs O(1)")
        return out

    def write(self, plan: SectionPlan, spans: list[PageSpan], outcomes: list[dict], style: StyleProfile | None,
              trace=None, requirements: list[dict] | None = None) -> list[DraftBlock]:
        blocks = super().write(plan, spans, outcomes, style, trace, requirements=requirements)
        for block in blocks:
            for claim in block.claims:
                claim.text = self._mutate(claim.text)
            if block.claims:
                block.text = block.claims[0].text
        if trace is not None:
            trace.decide("writer", "draft_mutated", {"section_id": plan.section_id, "writer": self.name})
        return blocks


def get_writer(name: str):
    return {"extractive": ExtractiveWriter, "naive": NaiveWriter}[name]()
