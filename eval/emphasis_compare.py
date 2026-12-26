"""Does the four-feature composite earn its features, or would page count do?

His ChatGPT's second-ranked item: the composite scores 6/12 against a page count's
8/12, and it adds three features, a normalisation, four weights and two cut points.
The question is not whether 6 beats 8 on twelve labels, which cannot settle anything,
but which features change the answer at all.

Four rungs on the same population, the same banding rule and the same twelve labels,
each rung adding one feature:

  1  page equivalents
  2  page equivalents + subheading depth
  3  + worked examples
  4  + digressions  (all four, i.e. the composite's inputs)

Features are min-max normalised within the population before they are averaged, so a
rung is not dominated by the one with the widest range. Each rung is banded by the
same tercile rule, so the only thing that changes between rows is which features went
in. Pairwise Kendall tau is reported between the rungs, because two predictors can
agree on bands and disagree on order, and the order is what allocates note length.

  python -m eval.emphasis_compare
"""
from __future__ import annotations

import json
import sys
from itertools import combinations

from notes_after_midterms.config import load_settings
from notes_after_midterms.storage import Store, now
from notes_after_midterms.topics import band_for_topic, band_from_tercile

from .harness import _sections
from .metrics import band_agreement

FEATURES = ["page_equivalents", "subheading_depth", "worked_examples", "digressions"]
RUNGS = [("page_count", FEATURES[:1]), ("plus_subheadings", FEATURES[:2]),
         ("plus_examples", FEATURES[:3]), ("all_four", FEATURES[:4])]


def _norm(values: dict[str, float]) -> dict[str, float]:
    if not values:
        return {}
    lo, hi = min(values.values()), max(values.values())
    if hi == lo:
        return {k: 0.5 for k in values}
    return {k: (v - lo) / (hi - lo) for k, v in values.items()}


def _tau(a: dict[str, float], b: dict[str, float]) -> float:
    keys = sorted(set(a) & set(b))
    pairs = list(combinations(keys, 2))
    if not pairs:
        return 0.0
    agree = 0
    for x, y in pairs:
        da = a[x] - a[y]
        db = b[x] - b[y]
        if da == 0 or db == 0:
            continue
        agree += 1 if (da > 0) == (db > 0) else -1
    return round(agree / len(pairs), 3)


def main(argv: list[str] | None = None) -> int:
    settings = load_settings()
    store = Store(settings.db_path)
    labels = json.loads((settings.fixtures / "heldout" / "emphasis_labels.json").read_text())["topics"]
    nodes = store.topics()
    blocks = {b.block_id: b for b in store.note_blocks()}
    first_half = {s["section_id"] for s in _sections(settings) if s["half"] == "first"}
    population = [n for n in nodes if n.status == "observed" and (n.section_id in first_half or n.section_id is None)]

    resolved = {}
    for item in labels:
        if item["band"] == "dont_know":
            continue
        found = band_for_topic(nodes, item["topic"], item["section_id"], blocks)
        if found["status"] == "observed":
            resolved[item["topic_id"]] = {"label": item["band"], "topic_id": found["topic_id"]}
    label_map = {tid: r["label"] for tid, r in resolved.items()}

    normalised = {f: _norm({n.topic_id: float(n.features.get(f, 0.0)) for n in population}) for f in FEATURES}

    scores: dict[str, dict[str, float]] = {}
    rows = {}
    for name, features in RUNGS:
        score = {n.topic_id: sum(normalised[f][n.topic_id] for f in features) / len(features) for n in population}
        scores[name] = score
        bands = band_from_tercile(score)
        table = {tid: bands[r["topic_id"]] for tid, r in resolved.items()}
        agreement = band_agreement(table, label_map)
        rows[name] = {"features": features, **{k: agreement[k] for k in
                                               ("scored", "exact", "exact_rate", "weighted", "mae", "spearman")
                                               if k in agreement}}
    store_score = {n.topic_id: float(n.features.get("score", 0.0)) for n in population}
    scores["stored_composite"] = store_score
    stored_bands = band_from_tercile(store_score)
    stored = band_agreement({tid: stored_bands[r["topic_id"]] for tid, r in resolved.items()}, label_map)
    rows["stored_composite"] = {"features": FEATURES, **{k: stored[k] for k in
                                                         ("scored", "exact", "exact_rate", "weighted", "mae", "spearman")
                                                         if k in stored}}

    names = [n for n, _ in RUNGS] + ["stored_composite"]
    tau = {f"{a}_vs_{b}": _tau(scores[a], scores[b]) for a, b in combinations(names, 2)}

    report = {"generated_at": now(), "labels": len(label_map), "population": len(population),
              "rows": rows, "kendall_tau": tau,
              "note": ("Same population, same tercile rule, same twelve labels. The only thing that "
                       "changes between rungs is which features are averaged in.")}
    out_dir = settings.runs_dir / f"emphasis-{now()[:10]}"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print("=== EMPHASIS ===")
    print(json.dumps(report, indent=1))
    print("=== END ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
