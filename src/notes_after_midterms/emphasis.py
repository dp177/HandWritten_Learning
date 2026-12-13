"""How far a measured depth is allowed to travel.

The measurement itself lives in :mod:`topics`: what the earlier notes wrote down,
per section and per topic inside it. This module is the second half of the
design's rule: a later section inherits a band only when at least two earlier
observations support the same theme and agree on the band. Otherwise it gets
standard depth and the reason says why.

Transfer stays at section level on purpose. A child topic is a fragment of one
earlier section, not a thing a later section can be compared to, and letting
sub-topic fragments vote would let a two-line bullet decide how much space a new
chapter deserves.

The output is a band and a reason. It is never a claim about the teacher's
intentions or about what will be examined.
"""
from __future__ import annotations

from .config import BAND_ORDER, TRANSFER_MIN_SUPPORT
from .models import TopicSignal


def band_from_score(score: float) -> str:
    """The fixed cut points kept for the sensitivity comparison, not the default."""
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
    """Band for a later section, from earlier section observations that agree.

    Returns (band, reason, supporting topic ids). Only section-level signals whose
    theme matches are eligible: a shared textbook concept, a confirmed link, or a
    clear alias.
    """
    linked = set(linked_sections or [])
    target_tokens = _theme_tokens(target_label)
    supporting: list[TopicSignal] = []
    for topic in earlier:
        if topic.status != "observed" or topic.level != "section":
            continue
        same_link = bool(topic.section_id and topic.section_id in linked)
        overlap = target_tokens & _theme_tokens(topic.label)
        if same_link or overlap:
            supporting.append(topic)

    if len(supporting) < TRANSFER_MIN_SUPPORT:
        return (
            "standard",
            f"no matching evidence: {len(supporting)} earlier section(s) supported this theme, "
            f"need {TRANSFER_MIN_SUPPORT}",
            [t.topic_id for t in supporting],
        )

    bands = [t.band for t in supporting]
    if len(set(bands)) == 1:
        return bands[0], f"{len(supporting)} earlier sections agreed on '{bands[0]}'", [t.topic_id for t in supporting]

    # Disagreement: take the median band rather than the loudest one.
    order = sorted(bands, key=lambda b: BAND_ORDER.index(b) if b in BAND_ORDER else 1)
    median = order[len(order) // 2]
    return median, f"earlier sections disagreed ({', '.join(bands)}); median band '{median}'", [t.topic_id for t in supporting]
