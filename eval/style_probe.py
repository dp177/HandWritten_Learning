"""Does the generated section look like the earlier notes?

The style rubric in the README scores four structural items and has never been applied
to the writer's output: it compares the profile inferred from the earlier notes with a
hand-written reference of those same notes, which measures the inference, not the
writing. This probe infers a profile from what the writer produced for a section and
scores it against the profile of the earlier notes, item by item.

    python -m eval.style_probe

Exit status 2 with a message when the store holds no style profile, so a run against an
empty store cannot report a perfect score from no data.
"""
from __future__ import annotations

import json

import numpy as np

from notes_after_midterms import orchestrator as O
from notes_after_midterms.config import load_settings
from notes_after_midterms.models import NoteBlock
from notes_after_midterms.storage import Store
from notes_after_midterms.style import infer_profile


def _note_blocks(blocks, store) -> tuple[list[NoteBlock], list[str]]:
    out: list[NoteBlock] = []
    pages: list[str] = []
    for block in blocks:
        page_id = ""
        if block.claims:
            span = store.get_span(block.claims[0].span_id)
            page_id = f"p{span.page_index}" if span is not None else ""
        pages.append(page_id)
        out.append(NoteBlock(
            block_id=block.block_id, page_id=page_id, ord=len(out),
            block_type=block.block_type,
            indent_level=1 if block.block_type == "subheading" else 0,
            text=block.text, confidence=1.0, bbox=[0, 0, 0, 0], ocr_source="writer",
        ))
    return out, sorted({p for p in pages if p})


def score(earlier, generated) -> dict:
    """The rubric's four items, generated against earlier notes instead of a reference."""
    items = {}
    items["heading_depth"] = int(generated.heading_depth_max == earlier.heading_depth_max)
    shared = set(earlier.block_mix) & set(generated.block_mix)
    if shared:
        diffs = [abs(generated.block_mix[k] - earlier.block_mix[k]) for k in shared]
        items["block_mix"] = int(float(np.mean(diffs)) <= 0.12)
    else:
        items["block_mix"] = 0
    lo, hi = earlier.bullet_len_band
    items["bullet_len_band"] = int(lo <= generated.bullet_len_median <= hi)
    items["example_presence"] = int(bool(generated.masked_examples) == bool(earlier.masked_examples))
    return {"items": items, "score": round(sum(items.values()) / max(1, len(items)), 3),
            "scored_items": len(items),
            "unscored": ["arrow_notation", "numbering_style", "example_placement"]}


def main() -> int:
    settings = load_settings()
    store = Store(settings.db_path)
    earlier = store.latest_style_profile()
    if earlier is None:
        print("no style profile in the store: run `python -m notes_after_midterms ingest` first")
        return 2

    rows = []
    for section in ("3.1", "3.2", "3.3"):
        result = O.run_section(settings, section, writer_name="extractive", mode="hybrid", save=False)
        blocks, pages = _note_blocks(result["blocks"], store)
        if not blocks:
            rows.append({"section": section, "error": "no blocks written"})
            continue
        generated = infer_profile(blocks, pages or [section])
        rows.append({"section": section, "lines": result["lines"],
                     "generated": {"heading_depth_max": generated.heading_depth_max,
                                   "block_mix": generated.block_mix,
                                   "bullet_len_median": generated.bullet_len_median,
                                   "examples": len(generated.masked_examples)},
                     **score(earlier, generated)})

    totals = {item: sum(r["items"][item] for r in rows if "items" in r)
              for item in ("heading_depth", "block_mix", "bullet_len_band", "example_presence")}
    scored = len([r for r in rows if "items" in r]) * 4
    print(json.dumps({
        "earlier": {"heading_depth_max": earlier.heading_depth_max, "block_mix": earlier.block_mix,
                    "bullet_len_median": earlier.bullet_len_median, "bullet_len_band": earlier.bullet_len_band,
                    "examples": len(earlier.masked_examples)},
        "sections": rows,
        "totals": totals,
        "score": round(sum(totals.values()) / max(1, scored), 3),
        "denominator": scored,
        "note": ("Each item compares the writer's own output with the earlier notes' profile. "
                 "Three rubric items cannot be counted this way and are listed as unscored."),
    }, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
