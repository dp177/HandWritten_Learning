"""A fresh answerable set for the writer harness, never used to choose a parser (D103).

Round 73 found that the 40 answerable rows had been used three times over, once per parser variant, so they
could rank variants but not choose between them. This set is built from sentences that no writer-harness
decision has touched: the untouched control sentences in the eight probe-family fixtures. They were used as
checker controls, never to shape the writer, the parser or the prompts.

Each row's evidence is the span the sentence came from plus two other spans chosen by overlap, so the row is
answerable by construction: the sentence the requirement states is in the evidence.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from notes_after_midterms.config import load_settings  # noqa: E402
from notes_after_midterms.storage import Store  # noqa: E402

OUT = ROOT / "fixtures" / "probes" / "writer_fresh.json"
FAMILIES = sorted((ROOT / "fixtures" / "probes").glob("family_v*.json"))
STOP = set("a an the is are was were of in on at to for with by and or not no if when then that this".split())


def _tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) > 2}


def main() -> None:
    store = Store(load_settings().db_path)
    spans = [s for s in store.all_spans() if len(s.text.split()) >= 4]
    sentences: list[str] = []
    for path in FAMILIES:
        payload = json.loads(path.read_text())
        for probe in payload["probes"]:
            if probe["category"] == "supported":
                sentences.append(" ".join(probe["quote"].split()))
    unique = sorted(set(sentences))
    rows = []
    for sentence in unique:
        home = next((s for s in spans if sentence in " ".join(s.text.split())), None)
        if home is None:
            continue
        others = sorted((s for s in spans if s is not home), key=lambda s: -len(_tokens(sentence) & _tokens(s.text)))[:2]
        evidence = "\n".join(" ".join(s.text.split()) for s in [home] + others)
        rows.append({"probe_id": f"wf-{len(rows) + 1:03d}", "requirement": sentence,
                     "evidence": evidence, "home_span_id": home.span_id})
        if len(rows) == 40:
            break
    digest = hashlib.sha256(json.dumps([r["requirement"] for r in rows]).encode()).hexdigest()[:12]
    OUT.write_text(json.dumps({
        "frozen": "2026-12-27",
        "note": "requirements taken from the untouched control sentences of the eight probe families; "
                "no writer, parser or prompt decision was ever made against them",
        "hash": digest, "rows": rows}, indent=1) + "\n")
    print(f"wrote {OUT} with {len(rows)} rows, hash {digest}")


if __name__ == "__main__":
    main()
