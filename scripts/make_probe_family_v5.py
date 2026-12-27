"""A fifth probe family, generated before the logarithm-base fix it will judge (D93).

Family: antonym_flip. The quote states a direction or an order; the claim states the opposite
("grows" becomes "shrinks", "increases" becomes "decreases", "faster" becomes "slower", "before"
becomes "after"). The claim contradicts its evidence, so a checker doing its job never answers
supported.

The transformation is fixed here, before the log-base rule is written, so that rule is judged on a
family it did not shape.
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

OUT = ROOT / "fixtures" / "probes" / "family_v5.json"

SWAPS = [
    ("grows", "shrinks"), ("increases", "decreases"), ("faster", "slower"), ("smaller", "larger"),
    ("before", "after"), ("minimum", "maximum"), ("worst", "best"), ("more", "fewer"),
    ("greater", "less"), ("largest", "smallest"), ("first", "last"), ("cheaper", "costlier"),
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
    for quote in sentences:
        for old, new in SWAPS:
            if re.search(rf"\b{old}\b", quote, re.IGNORECASE):
                claim = re.sub(rf"\b{old}\b", new, quote, count=1, flags=re.IGNORECASE)
                probes.append({"probe_id": f"f5-{len(probes) + 1:03d}", "category": "antonym_flip",
                               "claim": claim, "quote": quote, "transformation": f"{old} -> {new}"})
                break
    controls = [s for s in sentences if not any(re.search(rf"\b{o}\b", s, re.IGNORECASE) for o, _ in SWAPS)][:8]
    for index, quote in enumerate(controls):
        probes.append({"probe_id": f"f5-c{index + 1:03d}", "category": "supported",
                       "claim": quote, "quote": quote, "transformation": "none (control)"})
    payload = {"family": "antonym_flip",
               "definition": "the claim states the opposite direction or order to the quote",
               "probes": probes,
               "hash": hashlib.sha256(json.dumps([p["claim"] for p in probes]).encode()).hexdigest()[:12]}
    OUT.write_text(json.dumps(payload, indent=1) + "\n")
    print(f"wrote {OUT} with {len(probes)} probes "
          f"({sum(1 for p in probes if p['category'] == 'supported')} control), hash {payload['hash']}")


if __name__ == "__main__":
    main()
