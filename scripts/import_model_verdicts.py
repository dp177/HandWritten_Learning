"""Import a model's verdicts on the probe set and score them beside the rules.

Input is JSON Lines with `probe_id` and `verdict` (SUPPORTED, INSUFFICIENT or CONTRADICTED),
the same shape `scripts/export_probe_set.py` produces plus one field. Output is
`fixtures/probes/model_verdicts.json`, which the measurement script reads, so a notebook run
becomes a fixture rather than a claim in a message.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROBES = ROOT / "fixtures" / "probes" / "probes_v1.json"
OUT = ROOT / "fixtures" / "probes" / "model_verdicts.json"
ALLOWED = {"SUPPORTED", "INSUFFICIENT", "CONTRADICTED"}


def wilson(successes: int, total: int) -> tuple[float, float]:
    if total == 0:
        return (0.0, 0.0)
    z = 1.96
    p = successes / total
    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    spread = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return (max(0.0, centre - spread), min(1.0, centre + spread))


def main(argv: list[str]) -> None:
    if len(argv) < 2:
        raise SystemExit("usage: import_model_verdicts.py <verdicts.jsonl> [model name] [out path]")
    source = Path(argv[1])
    model = argv[2] if len(argv) > 2 else "unnamed"
    # A test or a dry run must be able to score without touching the committed fixture: a
    # round-trip test that overwrote it once deleted a real measurement.
    out = Path(argv[3]) if len(argv) > 3 else OUT
    payload = json.loads(PROBES.read_text())
    probes = {p["probe_id"]: p for p in payload["probes"] if p["category"] != "missing_evidence"}

    verdicts: dict[str, str] = {}
    bad = []
    for line in source.read_text().splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        pid, verdict = row.get("probe_id"), str(row.get("verdict", "")).strip().upper()
        if pid not in probes or verdict not in ALLOWED:
            bad.append(pid)
            continue
        verdicts[pid] = verdict
    missing = sorted(set(probes) - set(verdicts))

    per_category: dict[str, dict[str, int]] = {}
    for pid, verdict in verdicts.items():
        probe = probes[pid]
        correct = (probe["category"] == "supported" and verdict == "SUPPORTED") or \
                  (probe["category"] != "supported" and verdict != "SUPPORTED")
        bucket = per_category.setdefault(probe["category"], {"n": 0, "correct": 0})
        bucket["n"] += 1
        bucket["correct"] += int(correct)

    total = sum(v["n"] for v in per_category.values())
    correct = sum(v["correct"] for v in per_category.values())
    lo, hi = wilson(correct, total)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"model": model, "probe_hash": payload["hash"], "verdicts": verdicts,
                               "per_category": per_category, "correct": correct, "n": total,
                               "interval": [round(lo, 3), round(hi, 3)],
                               "rejected_rows": bad, "missing": missing}, indent=1) + "\n")
    print(f"imported {len(verdicts)} verdicts for {model}; rejected {len(bad)} rows, missing {len(missing)}")
    print(f"wrote {out}")
    for category, counts in per_category.items():
        print(f"  {category:18}{counts['n']:>4}  correct {counts['correct']:>3}")
    print(f"all {correct}/{total} = {correct/total:.3f} (interval {lo:.2f} to {hi:.2f})" if total else "no verdicts")


if __name__ == "__main__":
    main(sys.argv)
