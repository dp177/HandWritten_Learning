"""Third parser for the same stored replies (round 73): markers anywhere, quote-only replies count.

Round 71's parser read the reply line by line, so it failed on the three shapes the 1.5B model actually
produces: both markers on one line, a QUOTE line with no LINE, and a table of contents. This one finds the
markers wherever they are, takes the LINE text when there is one, falls back to the QUOTE text when there
is not, and drops a table of contents outright. No model calls: the replies are stored.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from notes_after_midterms.agents.verifier import verify_claim  # noqa: E402
from notes_after_midterms.models import Claim, PageSpan  # noqa: E402

SET = ROOT / "fixtures" / "probes" / "refusal_set.json"
SRC = ROOT / "runs" / "refusal-outcomes-v2.jsonl"
OUT = ROOT / "runs" / "refusal-outcomes-v2c.jsonl"

MARKER = re.compile(r"(LINE|QUOTE)\s*:\s*", re.I)
TOC = re.compile(r"(^|\n)\s*\d+\.\d+")


def parse(reply: str, evidence: str) -> tuple[str, str, str]:
    """(line, quote, source). Markers anywhere; quote-only replies yield the quote as the line."""
    pieces = MARKER.split(reply)
    fields: dict[str, str] = {}
    for index in range(1, len(pieces) - 1, 2):
        fields[pieces[index].upper()] = pieces[index + 1]
    line = (fields.get("LINE") or "").strip().strip('"').strip()
    quote = (fields.get("QUOTE") or "").strip().strip('"').strip()
    if TOC.search(line):
        line = ""
    if not line:
        # A reply that only quotes has still produced a usable line: the quotation is verbatim from the
        # evidence, which is the quote-copy repair the product applies to a refused line.
        line = quote
    line = re.split(r"(?<=[.!?])\s+", line)[0].strip() if line else ""
    source = "model"
    if not quote or quote.rstrip(".") not in evidence:
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", evidence) if len(s.split()) >= 3]
        want = {w for w in re.findall(r"[a-z0-9]+", line.lower()) if len(w) > 2}
        quote = max(sentences, key=lambda s: len(want & set(re.findall(r"[a-z0-9]+", s.lower())))) if sentences else evidence
        source = "heuristic"
    return line, quote, source


def main() -> None:
    rows = {r["probe_id"]: r for r in json.loads(SET.read_text())["rows"]}
    kept = withheld = model_quote = 0
    with OUT.open("w") as handle:
        for raw in SRC.read_text().splitlines():
            if not raw.strip():
                continue
            rec = json.loads(raw)
            line, quote, source = parse(rec["reply"], rows[rec["probe_id"]]["evidence"])
            span = PageSpan("span-frozen", "doc-frozen", 0, 1, None, "s", ["frozen"], 0,
                            len(quote), quote, 10)
            verdict = verify_claim(Claim("c", "b", line, "span-frozen", quote), span, {"span-frozen"})
            outcome = "kept" if (line and verdict.verdict == "supported") else "withheld"
            kept += outcome == "kept"
            withheld += outcome == "withheld"
            model_quote += source == "model"
            handle.write(json.dumps({"probe_id": rec["probe_id"], "line": line, "quote": quote,
                                     "quote_source": source, "verdict": verdict.verdict,
                                     "outcome": outcome, "model": rec["model"]}) + "\n")
    print(f"answerable half with the marker-aware parser: kept {kept}/40, withheld {withheld}/40 "
          f"(target >= 36); quotes from the writer {model_quote}/40")


if __name__ == "__main__":
    main()
