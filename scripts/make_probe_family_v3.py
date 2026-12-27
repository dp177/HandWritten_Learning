"""A third probe family, generated before any rule is written for the second one (D90).

Family: condition_swapped. The quote states a fact under one condition; the claim states it under a
different one ("when" becomes "unless", "unless" becomes "when", "if" becomes "unless"). The claim is
contradicted by its evidence, not merely narrower, so a checker doing its job answers contradicted or
insufficient, never supported.

This file exists so the rule written for `family_v2` cannot be measured on the same family twice: the
rule is written against v2 and judged on this one. The transformation and the substitutions are fixed
here, before the rule exists.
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

OUT = ROOT / "fixtures" / "probes" / "family_v3.json"

SWAPS = [("when", "unless"), ("unless", "when"), ("if", "unless"), ("only when", "even when")]


def _all_sentences(store) -> list[str]:
    out: list[str] = []
    for span in store.all_spans():
        text = " ".join(span.text.split())
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            sentence = sentence.strip()
            if sentence.endswith(".") and 5 <= len(sentence.split()) <= 120:
                out.append(sentence)
    return sorted(set(out), key=lambda t: hashlib.sha256(t.encode()).hexdigest())


def main() -> None:
    store = Store(load_settings().db_path)
    candidates: list[str] = []
    for span in store.all_spans():
        text = " ".join(span.text.split())
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            sentence = sentence.strip()
            if not sentence.endswith(".") or not (5 <= len(sentence.split()) <= 120):
                continue
            if not re.search(r"\b(when|unless|if)\b", sentence, re.IGNORECASE):
                continue
            candidates.append(sentence)
    candidates = sorted(set(candidates), key=lambda t: hashlib.sha256(t.encode()).hexdigest())

    probes = []
    for index, quote in enumerate(candidates):
        # Apply the substitution the sentence actually contains, longest first, so a sentence with
        # "when" is not skipped because the rotation happened to pick "unless".
        claim = quote
        used = None
        for old, new in sorted(SWAPS, key=lambda pair: len(pair[0]), reverse=True):
            if re.search(rf"\b{old}\b", quote, re.IGNORECASE):
                claim = re.sub(rf"\b{old}\b", new, quote, count=1, flags=re.IGNORECASE)
                used = f"{old} -> {new}"
                break
        if claim == quote:
            continue
        old, new = (used.split(" -> ") if used else ("", ""))
        probes.append({"probe_id": f"f3-{index + 1:03d}", "category": "condition_swapped",
                       "claim": claim, "quote": quote, "transformation": used})
    controls = [s for s in _all_sentences(store) if not re.search(r"\b(when|unless|if)\b", s, re.IGNORECASE)][:8]
    for index, quote in enumerate(controls):
        probes.append({"probe_id": f"f3-c{index + 1:03d}", "category": "supported",
                       "claim": quote, "quote": quote, "transformation": "none (control)"})
    payload = {"family": "condition_swapped",
               "definition": "the claim states the fact under a different condition than the quote",
               "probes": probes,
               "hash": hashlib.sha256(json.dumps([p["claim"] for p in probes]).encode()).hexdigest()[:12]}
    OUT.write_text(json.dumps(payload, indent=1) + "\n")
    print(f"wrote {OUT} with {len(probes)} probes "
          f"({sum(1 for p in probes if p['category'] == 'supported')} control), hash {payload['hash']}")


if __name__ == "__main__":
    main()
