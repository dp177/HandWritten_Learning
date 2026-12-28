"""Score the checker on the model-generated family (family_model1).

The family is `fixtures/probes/family_model1.json`: eight sentences from two Wikipedia articles this repository
has never been measured on, each turned into two claims by the 1.5B, one faithful restatement and one with a
single factual detail changed. It was generated and committed (df5d525, hash efaa7aecf925) before this script was
ever run on it, which is what makes it a measurement rather than a description.

What it measures: whether the rules generalise to wording and distortions nobody selected by hand.
What it does not: the model that wrote the claims is the same model that writes the notes, and the prompt asking
for "one changed factual detail" was written by the same person who wrote the checker. A category the rules never
considered cannot appear here.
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

FAMILY = ROOT / "fixtures" / "probes" / "family_model1.json"
OUT = ROOT / "runs" / "family-model1-baseline.json"


def wilson(successes: int, total: int) -> tuple[float, float]:
    if total == 0:
        return (0.0, 0.0)
    z = 1.96
    p = successes / total
    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    spread = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return (max(0.0, centre - spread), min(1.0, centre + spread))


def main() -> None:
    payload = json.loads(FAMILY.read_text())
    arms: dict[str, dict] = {"supported": {"n": 0, "correct": 0, "counts": {}},
                             "contradicted": {"n": 0, "correct": 0, "counts": {}}}
    detail = []
    for probe in payload["probes"]:
        span = PageSpan("span-probe", "doc-probe", 0, 1, None, "s", ["probe"], 0,
                        len(probe["quote"]), probe["quote"], 10)
        verdict = verify_claim(Claim("c", "b", probe["claim"], "span-probe", probe["quote"]), span, {"span-probe"})
        arm = arms[probe["category"]]
        arm["n"] += 1
        # A faithful restatement is correct when the checker accepts it; an altered one when it does not.
        correct = verdict.verdict == "supported" if probe["category"] == "supported" \
            else verdict.verdict != "supported"
        arm["correct"] += int(correct)
        key = f"{probe['category']}:{verdict.verdict}"
        arm["counts"][key] = arm["counts"].get(key, 0) + 1
        detail.append({"probe_id": probe["probe_id"], "category": probe["category"], "claim": probe["claim"],
                       "quote": probe["quote"], "verdict": verdict.verdict, "reason": verdict.reason,
                       "correct": correct})

    for arm in arms.values():
        arm["interval"] = wilson(arm["correct"], arm["n"])
    summary = {"family": "model1", "hash": payload["hash"], "generator": "scripts/make_model_family.py",
               "summary": arms, "detail": detail}
    OUT.write_text(json.dumps(summary, indent=1) + "\n")
    total = sum(arm["n"] for arm in arms.values())
    correct = sum(arm["correct"] for arm in arms.values())
    print(f"model-generated family (hash {payload['hash']}): {correct}/{total} correct")
    for name, arm in arms.items():
        lo, hi = arm["interval"]
        print(f"  {name:12s} {arm['correct']}/{arm['n']} = {arm['correct'] / max(arm['n'], 1):.3f} "
              f"(interval {lo:.2f} to {hi:.2f}) {arm['counts']}")


if __name__ == "__main__":
    main()
