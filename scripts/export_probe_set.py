"""Export the frozen probe set for a model to answer, so the model row can be filled.

No model is reachable from this sandbox (D81), so the model-backed contradiction check is the
one row of the review's order of work that is unmeasured. This script writes the probes in the
form a notebook can consume, and `scripts/import_model_verdicts.py` reads the answers back as a
fixture, so the row can be filled by running one notebook on a free GPU.

The output is JSON Lines: one probe per line, with the instruction the model is given and
nothing that would leak the label.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

PROBES = ROOT / "fixtures" / "probes" / "probes_v1.json"
OUT = ROOT / "runs" / "probes-for-model.jsonl"

INSTRUCTION = (
    "You are checking one claim against one quoted line from a set of lecture notes. "
    "Answer with exactly one word: SUPPORTED if the quote states everything the claim "
    "states, INSUFFICIENT if the quote is narrower than the claim or conditional where the "
    "claim is not, or CONTRADICTED if the quote states the opposite, a different value, a "
    "different subject, or denies what the claim asserts."
)


def main() -> None:
    payload = json.loads(PROBES.read_text())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w") as handle:
        for probe in payload["probes"]:
            if probe["category"] == "missing_evidence":
                continue  # no quote to judge: that row belongs to the writer, not the checker
            handle.write(json.dumps({
                "probe_id": probe["probe_id"],
                "instruction": INSTRUCTION,
                "claim": probe["claim"],
                "quote": probe["quote"],
            }) + "\n")
    count = sum(1 for _ in OUT.open())
    print(f"wrote {OUT} with {count} claim probes (hash {payload['hash'][:12]})")
    print("ask the model for one word per line; the importer accepts "
          "SUPPORTED / INSUFFICIENT / CONTRADICTED")


if __name__ == "__main__":
    main()
