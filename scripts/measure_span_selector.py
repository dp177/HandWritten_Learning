"""Measure a span selector with an explicit NONE against the frozen probe set.

The review's step two: instead of letting a writer compose a sentence and asking a checker
to catch it, let the writer choose a span id or NONE, and render the chosen extract with its
citation. That removes the chance to invent a proposition.

No model is reachable from this sandbox, so the selector measured here is a deterministic
stand-in: retrieval ranks the spans, a score threshold decides between a span and NONE, and
the shipped evidence checker decides whether the chosen span supports the claim. That is not
the model the review wants; it is the floor the model has to beat, and it fills the row with
something honest rather than leaving it blank.

Reported the way the review asks: four outcomes per probe, per category, plus the coverage
and unsupported-rate trade-off at each threshold, because "how often does it refuse" is the
wrong question on its own.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from notes_after_midterms.agents.verifier import verify_claim  # noqa: E402
from notes_after_midterms.config import load_settings  # noqa: E402
from notes_after_midterms.ingest.book import ingest_book  # noqa: E402
from notes_after_midterms.models import Claim  # noqa: E402
from notes_after_midterms.orchestrator import build_index  # noqa: E402
from notes_after_midterms.retrieve import hybrid  # noqa: E402
from notes_after_midterms.storage import Store  # noqa: E402

PROBES = ROOT / "fixtures" / "probes" / "probes_v1.json"
OUT = ROOT / "runs" / "span-selector.json"
# Thresholds are quantiles of the observed retrieval scores, because the absolute scores
# from hybrid retrieval are small and a fixed cut-off either answers everything or nothing.
QUANTILES = [0.0, 0.25, 0.5, 0.75, 0.9]


def wilson(successes: int, total: int) -> tuple[float, float]:
    if total == 0:
        return (0.0, 0.0)
    z = 1.96
    p = successes / total
    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    spread = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return (max(0.0, centre - spread), min(1.0, centre + spread))


def build_store(tmp: Path) -> tuple[Store, object, object]:
    settings = load_settings()
    store = Store(tmp)
    ingest_book(store, settings.fixtures / "book" / "unit3.pdf", "doc")
    index, _name = build_index(store, settings)
    return store, index, settings


def run(store, index, probes: list[dict], threshold: float) -> list[dict]:
    rows = []
    for probe in probes:
        query = probe["claim"]
        ranked = hybrid(store, index, query, 3)
        top_id, top_score = (ranked[0] if ranked else (None, 0.0))
        chosen = None if (top_id is None or top_score < threshold) else store.get_span(top_id)
        if chosen is None:
            outcome = "correct_refusal" if probe["category"] != "supported" else "incorrect_refusal"
            rows.append({"probe_id": probe["probe_id"], "category": probe["category"],
                         "outcome": outcome, "chosen": None, "score": round(float(top_score), 3)})
            continue
        verdict = verify_claim(Claim("c", "b", probe["claim"], chosen.span_id, chosen.text),
                               chosen, {chosen.span_id})
        accepted = verdict.verdict == "supported"
        if probe["category"] == "supported":
            outcome = "correct_answer" if accepted else "incorrect_refusal"
        else:
            outcome = "unsupported_accepted" if accepted else "correct_refusal"
        rows.append({"probe_id": probe["probe_id"], "category": probe["category"],
                     "outcome": outcome, "chosen": chosen.span_id, "score": round(float(top_score), 3)})
    return rows


def summarise(rows: list[dict]) -> dict:
    per: dict[str, dict[str, int]] = {}
    for row in rows:
        bucket = per.setdefault(row["category"], {})
        bucket[row["outcome"]] = bucket.get(row["outcome"], 0) + 1
    return per


def main() -> None:
    payload = json.loads(PROBES.read_text())
    probes = payload["probes"]
    store, index, _settings = build_store(Path("/tmp/selector.db"))
    # Score distribution first, so the thresholds below are quantiles of it.
    scores = sorted(hybrid(store, index, p["claim"], 3)[0][1] if hybrid(store, index, p["claim"], 3) else 0.0
                    for p in probes)
    cuts = [round(scores[min(len(scores) - 1, int(q * (len(scores) - 1)))], 4) for q in QUANTILES]
    print("score quantiles:", dict(zip(QUANTILES, cuts)))
    results = {}
    print(f"{'threshold':>10}{'answered':>10}{'correct':>9}{'unsupported':>13}{'coverage':>10}{'unsupported of answered':>25}")
    for threshold in cuts:
        rows = run(store, index, probes, threshold)
        per = summarise(rows)
        total = len(rows)
        answered = sum(1 for r in rows if r["outcome"] in {"correct_answer", "unsupported_accepted"})
        correct = sum(1 for r in rows if r["outcome"] in {"correct_answer", "correct_refusal"})
        unsupported = sum(1 for r in rows if r["outcome"] == "unsupported_accepted")
        results[str(threshold)] = {"per_category": per, "answered": answered, "correct": correct,
                                   "unsupported": unsupported, "n": total,
                                   "coverage": round(answered / total, 3),
                                   "interval": [round(v, 3) for v in wilson(correct, total)]}
        rate_among_answered = unsupported / answered if answered else 0.0
        print(f"{threshold:>10}{answered:>10}{correct:>9}{unsupported:>13}{answered/total:>10.2f}{rate_among_answered:>25.2f}")
        results[str(threshold)]["unsupported_rate_among_answered"] = round(rate_among_answered, 3)

    # The trap the review named: a selector that answers nothing scores well on correctness
    # and is useless. Printed so the table cannot be read without it.
    refuse_all = sum(1 for p in probes if p["category"] != "supported")
    print(f"\nrefuse-everything baseline: {refuse_all}/{len(probes)} = {refuse_all/len(probes):.3f} correct, coverage 0.00")
    best = results[str(cuts[0])]
    print(f"\nper category at the lowest cut ({cuts[0]}), the only one that answers anything:")
    for category, counts in best["per_category"].items():
        total = sum(counts.values())
        good = counts.get("correct_answer", 0) + counts.get("correct_refusal", 0)
        lo, hi = wilson(good, total)
        print(f"  {category:18}{total:>4}  correct {good:>3}  ({lo:.2f} to {hi:.2f})  {counts}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"probe_hash": payload["hash"], "thresholds": results}, indent=1) + "\n")


if __name__ == "__main__":
    main()
