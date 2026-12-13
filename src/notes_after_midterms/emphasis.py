"""Where the class went deeper, and how far that is allowed to travel.

Two steps, kept separate on purpose:

1. Measure. Map first-half note blocks to first-half textbook sections, then
   count what was actually written: page equivalents, nested subheadings, worked
   examples, digressions. Normalise within the first-half topics and combine with
   equal weights fixed before any evaluation.
2. Transfer. A later topic inherits a band only when at least two reliable
   earlier observations support the same theme and agree on the band. Otherwise
   it gets standard depth and the reason says why.

The output is a band and a reason. It is never a claim about the teacher's
intentions or about what will be examined.
"""
from __future__ import annotations

from collections import defaultdict

import numpy as np

from .config import BAND_ORDER, EMPHASIS_WEIGHTS, TRANSFER_MIN_SUPPORT
from .models import NoteBlock, TopicSignal, stable_id


def _blocks_by_section(blocks: list[NoteBlock], hints: dict[str, str]) -> dict[str, list[NoteBlock]]:
    out: dict[str, list[NoteBlock]] = defaultdict(list)
    for b in blocks:
        section = hints.get(b.page_id)
        if section:
            out[section].append(b)
    return out


def measure_topics(blocks: list[NoteBlock], hints: dict[str, str], section_titles: dict[str, str]) -> list[TopicSignal]:
    """Raw counts and bands for the first-half topics the notes cover."""
    per_section = _blocks_by_section(blocks, hints)
    page_totals: dict[str, int] = defaultdict(int)
    for b in blocks:
        page_totals[b.page_id] += 1

    raw: dict[str, dict] = {}
    for section, sec_blocks in per_section.items():
        pages = sorted({b.page_id for b in sec_blocks})
        share = 0.0
        for page in pages:
            on_page = sum(1 for b in sec_blocks if b.page_id == page)
            share += on_page / max(1, page_totals[page])
        subheadings = [b for b in sec_blocks if b.block_type == "subheading"]
        examples = [b for b in sec_blocks if b.block_type == "example"]
        digressions = [b for b in sec_blocks if b.block_type == "prose"]
        raw[section] = {
            "page_equivalents": round(share, 3),
            "subheading_depth": float(max([b.indent_level for b in subheadings], default=0) + (1 if subheadings else 0)),
            "worked_examples": float(len(examples)),
            "digressions": float(len(digressions)),
            "notebook_page_ids": pages,
            "block_count": len(sec_blocks),
        }

    if not raw:
        return []

    # Normalise each feature across the first-half topics only.
    features = ["page_equivalents", "subheading_depth", "worked_examples", "digressions"]
    matrix = {f: np.array([raw[s][f] for s in raw]) for f in features}
    norm: dict[str, dict[str, float]] = {s: {} for s in raw}
    for f in features:
        col = matrix[f]
        lo, hi = float(col.min()), float(col.max())
        for i, s in enumerate(raw):
            norm[s][f] = 0.0 if hi - lo == 0 else float((col[i] - lo) / (hi - lo))

    topics: list[TopicSignal] = []
    for s in raw:
        score = sum(EMPHASIS_WEIGHTS[f] * norm[s][f] for f in features)
        band = band_from_score(score)
        topics.append(
            TopicSignal(
                topic_id=stable_id("top", s),
                label=section_titles.get(s, s),
                section_id=s,
                features={**{f: round(norm[s][f], 3) for f in features}, "score": round(score, 3)},
                raw=raw[s],
                band=band,
                band_reason=(
                    f"score {score:.2f} from page equivalents {raw[s]['page_equivalents']}, "
                    f"{int(raw[s]['worked_examples'])} worked example(s) on pages "
                    f"{', '.join(raw[s]['notebook_page_ids'])}"
                ),
                support=len(raw[s]["notebook_page_ids"]),
                status="observed",
                notebook_page_ids=raw[s]["notebook_page_ids"],
            )
        )
    return sorted(topics, key=lambda t: t.section_id or "")


def band_from_score(score: float) -> str:
    if score < 0.34:
        return "brief"
    if score < 0.67:
        return "standard"
    return "deep"


def page_count_only_bands(topics: list[TopicSignal]) -> dict[str, str]:
    """Baseline: band from the number of notebook pages alone."""
    counts = [len(t.notebook_page_ids) for t in topics]
    lo, hi = (min(counts), max(counts)) if counts else (0, 0)
    out = {}
    for t in topics:
        n = len(t.notebook_page_ids)
        frac = 0.0 if hi == lo else (n - lo) / (hi - lo)
        out[t.section_id or t.topic_id] = band_from_score(frac)
    return out


def uniform_bands(topics: list[TopicSignal]) -> dict[str, str]:
    return {t.section_id or t.topic_id: "standard" for t in topics}


def _theme_tokens(label: str) -> set[str]:
    stop = {"and", "the", "of", "a", "in", "to", "for"}
    return {w for w in "".join(c.lower() if c.isalnum() else " " for c in label).split() if w not in stop and len(w) > 2}


def transfer_band(
    target_label: str,
    earlier: list[TopicSignal],
    linked_sections: list[str] | None = None,
) -> tuple[str, str, list[str]]:
    """Band for a later topic, from earlier observations that agree.

    Returns (band, reason, supporting topic ids). Only topics whose theme matches
    are eligible: a shared textbook concept, a confirmed link, or a clear alias.
    """
    linked = set(linked_sections or [])
    target_tokens = _theme_tokens(target_label)
    supporting: list[TopicSignal] = []
    for topic in earlier:
        if topic.status != "observed":
            continue
        same_link = bool(topic.section_id and topic.section_id in linked)
        overlap = target_tokens & _theme_tokens(topic.label)
        if same_link or overlap:
            supporting.append(topic)

    if len(supporting) < TRANSFER_MIN_SUPPORT:
        return (
            "standard",
            f"no matching evidence: {len(supporting)} earlier topic(s) supported this theme, "
            f"need {TRANSFER_MIN_SUPPORT}",
            [t.topic_id for t in supporting],
        )

    bands = [t.band for t in supporting]
    if len(set(bands)) == 1:
        return bands[0], f"{len(supporting)} earlier topics agreed on '{bands[0]}'", [t.topic_id for t in supporting]

    # Disagreement: take the median band rather than the loudest one.
    order = sorted(bands, key=lambda b: BAND_ORDER.index(b) if b in BAND_ORDER else 1)
    median = order[len(order) // 2]
    return median, f"earlier topics disagreed ({', '.join(bands)}); median band '{median}'", [t.topic_id for t in supporting]
