"""A fourth probe family, generated before the guard change it will judge (D92).

Family: number_changed. The quote states a quantity; the claim states a different one (O(1) becomes
O(n), log2 n becomes log n, "twice" becomes "three times"). The claim contradicts its evidence, so a
checker doing its job answers contradicted or insufficient, never supported.

Generated and fixed before the overlap-guard change is written, so that change is judged on cases it
was not shaped by.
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

OUT = ROOT / "fixtures" / "probes" / "family_v4.json"

SWAPS = [
    (r"O\(1\)", "O(n)"),
    (r"O\(n\)", "O(1)"),
    (r"O\(log n\)", "O(n)"),
    (r"O\(n log n\)", "O(n)"),
    (r"log2", "log3"),
    (r"twice", "three times"),
]


def _sentences(store) -> list[str]:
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
    sentences = _sentences(store)
    probes = []
    for index, quote in enumerate(sentences):
        for pattern, replacement in SWAPS:
            if re.search(pattern, quote):
                claim = re.sub(pattern, replacement, quote, count=1)
                if claim != quote:
                    probes.append({"probe_id": f"f4-{len(probes) + 1:03d}", "category": "number_changed",
                                   "claim": claim, "quote": quote,
                                   "transformation": f"{pattern} -> {replacement}"})
                break
    controls = [s for s in sentences if not any(re.search(p, s) for p, _ in SWAPS)][:8]
    for index, quote in enumerate(controls):
        probes.append({"probe_id": f"f4-c{index + 1:03d}", "category": "supported",
                       "claim": quote, "quote": quote, "transformation": "none (control)"})
    payload = {"family": "number_changed",
               "definition": "the claim states a different quantity than the quote",
               "probes": probes,
               "hash": hashlib.sha256(json.dumps([p["claim"] for p in probes]).encode()).hexdigest()[:12]}
    OUT.write_text(json.dumps(payload, indent=1) + "\n")
    print(f"wrote {OUT} with {len(probes)} probes "
          f"({sum(1 for p in probes if p['category'] == 'supported')} control), hash {payload['hash']}")


if __name__ == "__main__":
    main()
