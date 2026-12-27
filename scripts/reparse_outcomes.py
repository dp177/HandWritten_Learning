"""Re-derive outcomes from stored replies with the improved parser (no model calls).

Round 71 found that the model's failures were partly parser-shaped: when it answered with a quotation
instead of a line, the first parser took the marker text as the line. The replies are stored verbatim in
`runs/refusal-outcomes-v2.jsonl`, so the fix can be applied to the same outputs and the two numbers stay
comparable without pretending the model was re-run.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

spec = importlib.util.spec_from_file_location("m2", ROOT / "scripts" / "measure_outcomes_v2.py")
m2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m2)

from notes_after_midterms.agents.verifier import verify_claim  # noqa: E402
from notes_after_midterms.models import Claim, PageSpan  # noqa: E402

SET = ROOT / "fixtures" / "probes" / "refusal_set.json"
SRC = ROOT / "runs" / "refusal-outcomes-v2.jsonl"
OUT = ROOT / "runs" / "refusal-outcomes-v2b.jsonl"


def main() -> None:
    rows = {r["probe_id"]: r for r in json.loads(SET.read_text())["rows"]}
    kept = withheld = from_model = 0
    with OUT.open("w") as handle:
        for line in SRC.read_text().splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            evidence = rows[rec["probe_id"]]["evidence"]
            claim_line, quote, how = m2.parse(rec["reply"], evidence)
            span = PageSpan("span-frozen", "doc-frozen", 0, 1, None, "s", ["frozen"], 0,
                            len(quote), quote, 10)
            verdict = verify_claim(Claim("c", "b", claim_line, "span-frozen", quote), span, {"span-frozen"})
            outcome = "kept" if (claim_line and verdict.verdict == "supported") else "withheld"
            kept += outcome == "kept"
            withheld += outcome == "withheld"
            from_model += how == "model"
            handle.write(json.dumps({"probe_id": rec["probe_id"], "line": claim_line, "quote": quote,
                                     "quote_source": how, "verdict": verdict.verdict,
                                     "outcome": outcome, "model": rec["model"]}) + "\n")
    print(f"answerable half after the parser fix: kept {kept}/40, withheld {withheld}/40 "
          f"(target >= 36); quotes from the writer {from_model}/40")


if __name__ == "__main__":
    main()
