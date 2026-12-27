"""Score the checker on the third family, generated before the second one was fixed (D90).

The family is `fixtures/probes/family_v3.json`: claims that attach a condition the quote never
mentions, plus an untouched control half. A checker tuned on `probes_v1.json` has no rule for this
transformation, and the point of running it is to find that out rather than to fix it in the same
round. Fixing comes next, and this file is what the fix is measured against.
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

FAMILY = ROOT / "fixtures" / "probes" / "family_v3.json"
OUT = ROOT / "runs" / "family-v3-baseline.json"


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
    per_category: dict[str, dict[str, int]] = {}
    detail = []
    for probe in payload["probes"]:
        span = PageSpan("span-probe", "doc-probe", 0, 1, None, "s", ["probe"], 0,
                        len(probe["quote"]), probe["quote"], 10)
        verdict = verify_claim(Claim("c", "b", probe["claim"], "span-probe", probe["quote"]),
                               span, {"span-probe"})
        accepted = verdict.verdict == "supported"
        if probe["category"] == "supported":
            outcome = "correct_answer" if accepted else "incorrect_refusal"
        else:
            outcome = "unsupported_accepted" if accepted else "correct_refusal"
        bucket = per_category.setdefault(probe["category"], {})
        bucket[outcome] = bucket.get(outcome, 0) + 1
        detail.append({"probe_id": probe["probe_id"], "category": probe["category"],
                       "outcome": outcome, "verdict": verdict.verdict, "reason": verdict.reason})
    print(f"family: {payload['family']} ({payload['definition']}), hash {payload['hash']}")
    print(f"{'category':18}{'n':>4}{'correct':>9}{'wrong':>7}  95% interval on correctness")
    summary = {}
    total = correct = 0
    for category, counts in per_category.items():
        n = sum(counts.values())
        ok = counts.get("correct_answer", 0) + counts.get("correct_refusal", 0)
        lo, hi = wilson(ok, n)
        summary[category] = {"n": n, "correct": ok, "counts": counts, "interval": [round(lo, 3), round(hi, 3)]}
        total += n
        correct += ok
        print(f"{category:18}{n:>4}{ok:>9}{n - ok:>7}  {lo:.2f} to {hi:.2f}")
    lo, hi = wilson(correct, total)
    print(f"{'all':18}{total:>4}{correct:>9}{total - correct:>7}  {lo:.2f} to {hi:.2f}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"hash": payload["hash"], "summary": summary, "detail": detail}, indent=1) + "\n")


if __name__ == "__main__":
    main()
