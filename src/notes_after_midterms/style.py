"""The shape of the notes, not the sound of them.

The profile is a small set of editable numbers and conventions: how deep
headings go, what mix of block types a page holds, how long a bullet runs, where
examples sit. Two content-masked examples show the structure with the facts
removed, so the writer copies a grammar instead of being fed the student's
sentences.
"""
from __future__ import annotations

from collections import Counter

import numpy as np

from .models import NoteBlock, StyleProfile, stable_id

MASKED_BLOCK_TYPES = ("heading", "subheading", "bullet", "numbered", "prose", "example", "symbol")


def infer_profile(blocks: list[NoteBlock], page_ids: list[str]) -> StyleProfile:
    usable = [b for b in blocks if b.block_type != "uncertain" and b.effective_text]
    counts = Counter(b.block_type for b in usable)
    total = max(1, len(usable))
    mix = {k: round(counts[k] / total, 3) for k in MASKED_BLOCK_TYPES if counts[k]}

    bullets = [len(b.effective_text.split()) for b in usable if b.block_type == "bullet"]
    if bullets:
        median = float(np.median(bullets))
        p25, p75 = float(np.percentile(bullets, 25)), float(np.percentile(bullets, 75))
        band = [int(round(p25)), int(round(p75))]
    else:
        median, band = 0.0, [0, 0]

    heading_depths = [b.indent_level for b in usable if b.block_type in ("heading", "subheading")]
    example_pages = [b.page_id for b in usable if b.block_type == "example"]
    arrows = sum(1 for b in usable if "->" in b.effective_text or "=>" in b.effective_text)
    numbered = counts.get("numbered", 0)

    masked = _masked_examples(usable)
    return StyleProfile(
        profile_id=stable_id("style", ",".join(page_ids)),
        heading_depth_max=int(max(heading_depths) + 1 if heading_depths else 0),
        block_mix=mix,
        bullet_len_median=median,
        bullet_len_band=band,
        example_placement=(
            "after the subheading that introduces the procedure" if example_pages else "no examples recorded"
        ),
        numbering_style="numbered lists used" if numbered else "dash bullets, no numbering",
        arrow_notation="uses -> for cost transitions" if arrows >= 2 else "no arrow notation",
        masked_examples=masked,
        source_pages=sorted(set(page_ids)),
    )


def _masked_examples(blocks: list[NoteBlock], limit: int = 2) -> list[str]:
    """Two structural skeletons with the content removed."""
    out: list[str] = []
    run: list[str] = []
    for b in blocks:
        run.append(b.block_type)
        if len(run) >= 5:
            if any(t in run for t in ("example", "subheading")):
                out.append(" / ".join(run))
            run = []
        if len(out) >= limit:
            break
    return out


def style_rubric(profile: StyleProfile, reference: dict) -> dict:
    """Score the profile against the held-out reference shape.

    Only items that can be checked from structure are scored. Anything that
    needs a human eye is listed as unscored rather than quietly passed.
    """
    items = {}
    items["heading_depth"] = int(profile.heading_depth_max == reference["heading_depth_max"])

    ref_mix = reference["block_mix"]
    shared = set(profile.block_mix) & set(ref_mix)
    if shared:
        diffs = [abs(profile.block_mix[k] - ref_mix[k]) for k in shared]
        items["block_mix"] = int(float(np.mean(diffs)) <= 0.12)
    else:
        items["block_mix"] = 0

    lo, hi = reference["bullet_len_band"]
    items["bullet_len_band"] = int(lo <= profile.bullet_len_median <= hi)
    items["example_presence"] = int(bool(profile.masked_examples) == bool(reference.get("masked_examples")))

    scored = len(items)
    return {
        "items": items,
        "score": round(sum(items.values()) / max(1, scored), 3),
        "scored_items": scored,
        "unscored": ["arrow_notation", "numbering_style", "example_placement"],
    }
