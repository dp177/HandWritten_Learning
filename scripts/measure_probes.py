"""Score the shipped pipeline against the frozen probe set.

The review asked for four mutually exclusive outcomes per probe, so this reports exactly
those, per category, with a Wilson interval, because a rate without an interval is how the
twenty-probe number went wrong in the first place.

Two things this measures and one it cannot:

* claim probes (supported and the four transformation categories) go through the evidence
  checker, which is the component that decides whether a line is kept;
* missing-evidence probes need a writer. The shipped writer is extractive: it copies a
  span, so it cannot refuse, and its outcome on those probes is unsupported_accepted by
  construction. That is stated rather than measured, and the generative writer is what the
  span-selector round will measure here.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from notes_after_midterms.agents.verifier import verify_claim  # noqa: E402
from notes_after_midterms.models import Claim, PageSpan  # noqa: E402

PROBES = ROOT / "fixtures" / "probes" / "probes_v1.json"
OUT = ROOT / "runs" / "probes-baseline.json"


def wilson(successes: int, total: int) -> tuple[float, float]:
    """95% Wilson interval for a proportion, which behaves at small counts."""
    if total == 0:
        return (0.0, 0.0)
    z = 1.96
    p = successes / total
    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    spread = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return (max(0.0, centre - spread), min(1.0, centre + spread))


def score_claim_probe(probe: dict) -> str:
    span_id = probe["span_id"] or "span-probe"
    span = PageSpan(span_id, "doc-probe", 0, 1, None, probe["section_id"] or "s", ["probe"], 0,
                    len(probe["quote"]), probe["quote"], 10)
    verdict = verify_claim(Claim("c", "b", probe["claim"], span_id, probe["quote"]), span, {span_id})
    accepted = verdict.verdict == "supported"
    if probe["category"] == "supported":
        return "correct_answer" if accepted else "incorrect_refusal"
    return "unsupported_accepted" if accepted else "correct_refusal"


def main() -> None:
    payload = json.loads(PROBES.read_text())
    probes = payload["probes"]
    per_category: dict[str, dict[str, int]] = {}
    detail = []
    for probe in probes:
        if probe["category"] == "missing_evidence":
            # The extractive writer copies a span and has no refusal path.
            outcome = "unsupported_accepted"
            note = "extractive writer cannot refuse; stated, not measured"
        else:
            outcome = score_claim_probe(probe)
            note = ""
        bucket = per_category.setdefault(probe["category"], {})
        bucket[outcome] = bucket.get(outcome, 0) + 1
        detail.append({"probe_id": probe["probe_id"], "category": probe["category"],
                       "outcome": outcome, "note": note})

    print(f"probe set: {payload['total']} probes, hash {payload['hash'][:12]}")
    print(f"{'category':18}{'n':>4}{'correct':>9}{'wrong':>7}  95% interval on correctness")
    summary = {}
    for category, counts in per_category.items():
        total = sum(counts.values())
        correct = counts.get("correct_answer", 0) + counts.get("correct_refusal", 0)
        lo, hi = wilson(correct, total)
        summary[category] = {"n": total, "correct": correct, "counts": counts,
                             "interval": [round(lo, 3), round(hi, 3)]}
        print(f"{category:18}{total:>4}{correct:>9}{total - correct:>7}  {lo:.2f} to {hi:.2f}")

    total = len(probes)
    correct = sum(v["correct"] for v in summary.values())
    lo, hi = wilson(correct, total)
    # Kept under its own names: the model-row block below reassigns lo/hi for every category it prints, and
    # the stored interval for the whole set was silently taking the model's last category instead (round 76).
    pipeline_interval = [round(lo, 3), round(hi, 3)]
    print(f"{'all':18}{total:>4}{correct:>9}{total - correct:>7}  {lo:.2f} to {hi:.2f}")
    # The model row, when a model has answered the same probes. It is a fixture from a
    # separate run, so it is printed under its own heading and never folded into the
    # pipeline's number: a small model's judgement and this repository's rules are two
    # different checkers, and adding them together would hide which one failed.
    model_payload = None
    model_file = ROOT / "fixtures" / "probes" / "model_verdicts.json"
    if model_file.exists():
        model_payload = json.loads(model_file.read_text())
        print("")
        print(f"model row: {model_payload['model']}")
        print(f"{'category':18}{'n':>4}{'correct':>9}{'wrong':>7}  95% interval on correctness")
        for category, stats in model_payload["per_category"].items():
            lo, hi = wilson(stats["correct"], stats["n"])
            print(f"{category:18}{stats['n']:>4}{stats['correct']:>9}"
                  f"{stats['n'] - stats['correct']:>7}  {lo:.2f} to {hi:.2f}")
        print(f"{'all':18}{model_payload['n']:>4}{model_payload['correct']:>9}"
              f"{model_payload['n'] - model_payload['correct']:>7}  "
              f"{model_payload['interval'][0]:.2f} to {model_payload['interval'][1]:.2f}")
        print("This row is the model alone, not the pipeline: the shipped checker keeps a line "
              "only when its own rules accept it.")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"hash": payload["hash"], "summary": summary,
                               "model_row": model_payload,
                               "overall": {"n": total, "correct": correct,
                                           "interval": pipeline_interval},
                               "detail": detail}, indent=1) + "\n")


if __name__ == "__main__":
    main()
