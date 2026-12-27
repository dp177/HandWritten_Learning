"""Score the checker on the pre-registered heavy-rewrite paraphrase family (D113).

Every row is a meaning-preserving paraphrase of a sentence from a corpus the checker has never been measured on,
so every row is expected to be ACCEPTED. These are structural rewrites (definition restated, two sentences merged,
because turned into so), not single-word edits, so the number is the false-refusal rate on the harder half of the
paraphrase question. The reviewer asked for this
number before any more conservative replacement is designed (D111).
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

FAMILY = ROOT / "fixtures" / "probes" / "family_paraphrase_heavy.json"
OUT = ROOT / "runs" / "family-paraphrase-heavy-baseline.json"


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
    per_kind: dict[str, dict[str, int]] = {}
    detail = []
    for probe in payload["probes"]:
        span = PageSpan("span-para", "doc-para", 0, 1, None, "s", ["para"], 0,
                        len(probe["quote"]), probe["quote"], 10)
        verdict = verify_claim(Claim("c", "b", probe["claim"], "span-para", probe["quote"]),
                               span, {"span-para"})
        accepted = verdict.verdict == "supported"
        bucket = per_kind.setdefault(probe["transformation"], {})
        bucket["accepted" if accepted else "refused"] = bucket.get("accepted" if accepted else "refused", 0) + 1
        detail.append({"probe_id": probe["probe_id"], "transformation": probe["transformation"],
                       "accepted": accepted, "verdict": verdict.verdict, "reason": verdict.reason,
                       "claim": probe["claim"], "quote": probe["quote"]})
    print(f"family: paraphrase_heavy, hash {payload['hash']}, {len(payload['probes'])} probes, every row expected supported")
    print(f"{'transformation':16}{'n':>4}{'accepted':>10}{'refused':>9}  false-refusal rate")
    summary = {}
    total = accepted_total = 0
    for kind, counts in per_kind.items():
        n = sum(counts.values())
        ok = counts.get("accepted", 0)
        lo, hi = wilson(ok, n)
        summary[kind] = {"n": n, "accepted": ok, "refused": n - ok, "counts": counts,
                         "interval": [round(lo, 3), round(hi, 3)]}
        total += n
        accepted_total += ok
        print(f"{kind:16}{n:>4}{ok:>10}{n - ok:>9}  {(n - ok) / n:.3f}")
    lo, hi = wilson(accepted_total, total)
    print(f"{'all':16}{total:>4}{accepted_total:>10}{total - accepted_total:>9}  "
          f"{(total - accepted_total) / total:.3f} (acceptance {lo:.2f} to {hi:.2f})")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"hash": payload["hash"], "summary": summary,
                               "overall": {"n": total, "accepted": accepted_total,
                                           "false_refusal_rate": round((total - accepted_total) / total, 4),
                                           "interval": [round(lo, 3), round(hi, 3)]},
                               "detail": detail}, indent=1) + "\n")


if __name__ == "__main__":
    main()
