"""The depth-band experiment the design review asked for.

The review's conditions, in its own order: state explicit criteria for the three bands, label
about twenty more topics, evaluate simple baselines beside the composite, keep some topics
unseen while fitting, freeze the thresholds before scoring them, and report exact accuracy,
mean absolute band error, Spearman correlation and a majority-class baseline.

What this script does with those conditions:

* the criteria are written in `fixtures/heldout/emphasis_labels_v2.json`, before any label was
  assigned;
* the twelve existing labels are the fitting set and the twenty-five new ones are held out;
* every rule's cut points are computed on the fitting set only and then frozen;
* four rules are scored on the held-out set: the majority class, page count alone, block count
  alone, and the weighted composite the product ships.

Features are measured per section, because the new labels carry a section and the topic-to-node
matching is a separate problem this experiment should not depend on. A topic inherits its
section's features, which is coarser than the product and is stated as a limit.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from notes_after_midterms.config import load_settings  # noqa: E402
from notes_after_midterms.ingest.book import ingest_book  # noqa: E402
from notes_after_midterms.storage import Store  # noqa: E402

BAND_VALUE = {"brief": 1, "standard": 2, "deep": 3}
WEIGHTS = {"block_count": 0.5, "formula_count": 0.3, "page_count": 0.2}


def spearman(a: list[int], b: list[int]) -> float:
    n = len(a)
    if n < 2:
        return 0.0
    def ranks(values: list[int]) -> list[float]:
        order = sorted(range(n), key=lambda i: values[i])
        out = [0.0] * n
        i = 0
        while i < n:
            j = i
            while j + 1 < n and values[order[j + 1]] == values[order[i]]:
                j += 1
            for k in range(i, j + 1):
                out[order[k]] = (i + j) / 2 + 1
            i = j + 1
        return out
    ra, rb = ranks(a), ranks(b)
    mean_a, mean_b = sum(ra) / n, sum(rb) / n
    num = sum((x - mean_a) * (y - mean_b) for x, y in zip(ra, rb))
    den = (sum((x - mean_a) ** 2 for x in ra) * sum((y - mean_b) ** 2 for y in rb)) ** 0.5
    return num / den if den else 0.0


def section_features(store: Store) -> dict[str, dict[str, float]]:
    """How much the source covers per section, measured on the spans themselves.

    The product measures note blocks, which come from ingesting photographed pages; this
    sandbox has the textbook and not the photographs, so the same three ideas are measured
    on spans: how many there are, how much of them is formula, and how long they run.
    """
    features: dict[str, dict[str, float]] = {}
    for span in store.all_spans():
        if not span.text or span.text[:1].isdigit():
            continue
        section = span.section_id or "none"
        row = features.setdefault(section, {"block_count": 0.0, "formula_count": 0.0, "chars": 0.0})
        row["block_count"] += 1
        row["chars"] += len(span.text)
        if any(ch.isdigit() for ch in span.text) and any(op in span.text for op in "=<>+"):
            row["formula_count"] += 1
    for row in features.values():
        row["page_count"] = round(row["chars"] / 400.0, 2)  # a page-equivalent at 400 characters
    return features


def cuts(values: list[float]) -> tuple[float, float]:
    ordered = sorted(values)
    lo = ordered[len(ordered) // 3]
    hi = ordered[(2 * len(ordered)) // 3]
    return lo, hi


def band(value: float, cut: tuple[float, float]) -> str:
    lo, hi = cut
    if value <= lo:
        return "brief"
    if value <= hi:
        return "standard"
    return "deep"


def score(predicted: dict[str, str], labels: dict[str, str]) -> dict:
    keys = [k for k in labels if k in predicted]
    exact = sum(1 for k in keys if predicted[k] == labels[k])
    mae = sum(abs(BAND_VALUE[predicted[k]] - BAND_VALUE[labels[k]]) for k in keys) / max(1, len(keys))
    rho = spearman([BAND_VALUE[predicted[k]] for k in keys], [BAND_VALUE[labels[k]] for k in keys])
    return {"scored": len(keys), "exact": exact, "exact_rate": round(exact / max(1, len(keys)), 3),
            "mae": round(mae, 3), "spearman": round(rho, 3)}


def main() -> None:
    settings = load_settings()
    store = Store(Path("/tmp/emphasis.db"))
    if Path("/tmp/emphasis.db").exists():
        Path("/tmp/emphasis.db").unlink()
    store = Store(Path("/tmp/emphasis.db"))
    ingest_book(store, settings.fixtures / "book" / "unit3.pdf", "doc")
    features = section_features(store)

    def load(name: str) -> list[dict]:
        return json.loads((settings.fixtures / "heldout" / name).read_text())["topics"]

    train = [t for t in load("emphasis_labels.json") if t["band"] in BAND_VALUE]
    test = [t for t in load("emphasis_labels_v2.json") if t["band"] in BAND_VALUE]
    train = [t for t in train if t["section_id"] in features]
    test = [t for t in test if t["section_id"] in features]

    # Cut points fitted on the training labels only, then frozen.
    fit_values = {
        "page_count": [features[t["section_id"]]["page_count"] for t in train],
        "block_count": [features[t["section_id"]]["block_count"] for t in train],
        "composite": [sum(WEIGHTS[k] * features[t["section_id"]][k] for k in WEIGHTS) for t in train],
    }
    frozen = {name: cuts(values) for name, values in fit_values.items()}
    majority = Counter(t["band"] for t in train).most_common(1)[0][0]

    def predict(rule: str, items: list[dict]) -> dict[str, str]:
        out = {}
        for item in items:
            row = features[item["section_id"]]
            if rule == "majority":
                out[item["topic_id"]] = majority
            elif rule == "page_count":
                out[item["topic_id"]] = band(row["page_count"], frozen["page_count"])
            elif rule == "block_count":
                out[item["topic_id"]] = band(row["block_count"], frozen["block_count"])
            elif rule == "composite":
                out[item["topic_id"]] = band(sum(WEIGHTS[k] * row[k] for k in WEIGHTS), frozen["composite"])
        return out

    labels = {t["topic_id"]: t["band"] for t in test}
    print(f"fit on {len(train)} topics, score on {len(test)} held-out topics")
    print(f"frozen cuts: {frozen}")
    print(f"majority class from the fitting set: {majority}")
    print(f"{'rule':14}{'scored':>8}{'exact':>8}{'rate':>8}{'MAE':>7}{'spearman':>10}")
    results = {}
    for rule in ["majority", "page_count", "block_count", "composite"]:
        stats = score(predict(rule, test), labels)
        results[rule] = stats
        print(f"{rule:14}{stats['scored']:>8}{stats['exact']:>8}{stats['exact_rate']:>8.3f}"
              f"{stats['mae']:>7.2f}{stats['spearman']:>10.2f}")
    Path("runs/emphasis-experiment.json").write_text(json.dumps(
        {"train": len(train), "test": len(test), "cuts": {k: list(v) for k, v in frozen.items()},
         "majority": majority, "results": results}, indent=1) + "\n")


if __name__ == "__main__":
    main()
