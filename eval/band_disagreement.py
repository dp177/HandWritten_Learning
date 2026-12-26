"""Where the shipped banding rule and the composite disagree.

The shipped rule bands a topic on the number of notebook pages it touches; the
four-feature composite is reported and does not band. They do not agree everywhere,
and a disagreement is not cosmetic: the band sets the number of lines the writer is
asked for, so a topic the two rules place in different bands would get a different
length of notes.

    python -m eval.band_disagreement
"""
from __future__ import annotations

import json

from notes_after_midterms.config import load_settings
from notes_after_midterms.storage import Store
from notes_after_midterms.topics import _band_from_cuts


def main() -> int:
    settings = load_settings()
    store = Store(settings.db_path)
    signals = store.topics()
    if not signals:
        print("no topic signals in the store: run `python -m notes_after_midterms ingest` first")
        return 2
    reference = store.latest_emphasis_reference()
    if reference is None:
        print("no emphasis reference in the store: ingest first")
        return 2

    rows = []
    for level in ("section", "topic"):
        group = [n for n in signals if n.level == level]
        for n in group:
            composite_band = _band_from_cuts(n.features.get("score", 0.0), reference.cut_points)
            rows.append({
                "level": level, "id": n.section_id or n.topic_id, "label": n.label,
                "pages": len(n.notebook_page_ids),
                "shipped_band": n.band, "composite_band": composite_band,
                "agrees": n.band == composite_band,
            })

    summary = {}
    for level in ("section", "topic"):
        group = [r for r in rows if r["level"] == level]
        disagree = [r for r in group if not r["agrees"]]
        summary[level] = {"nodes": len(group), "disagree": len(disagree),
                          "disagreements": [{"id": r["id"], "label": r["label"],
                                             "shipped": r["shipped_band"], "composite": r["composite_band"]}
                                            for r in disagree]}
    print(json.dumps({"summary": summary,
                      "cut_points": {"page_cuts": reference.page_cuts,
                                     "composite_cut_points": reference.cut_points},
                      "note": ("A disagreement means the same topic would get a different line budget "
                               "under the other rule. Neither rule was tuned to reduce this.")},
                     indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
