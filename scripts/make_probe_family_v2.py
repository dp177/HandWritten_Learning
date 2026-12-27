"""A probe family built without reading the checker: the claim adds a condition the quote lacks.

Every rule in the verifier between rounds 55 and 61 was written while reading failures from
`probes_v1.json`, so that set can no longer say whether the rules generalise (D89). This script
generates a family from the source text alone, with the transformation defined before any rule is
looked at, so the checker faces cases it was not tuned against.

Family: added_condition. The quote states a fact plainly; the claim states the same fact with a
condition attached that the quote never mentions ("... but only when the input is sorted"). The claim
asserts strictly more than its evidence, so a checker that is doing its job answers something other
than supported. The added condition is drawn from a fixed list, applied to whichever clause the
sentence ends with, and a control half is left untouched so a generator that mangles sentences is
visible.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from notes_after_midterms.storage import Store  # noqa: E402

OUT = ROOT / "fixtures" / "probes" / "family_v2.json"

CONDITIONS = [
    "but only when the input is already sorted",
    "provided the tree stays balanced",
    "but only if the array is not empty",
    "assuming every key is distinct",
    "but only when the recursion depth stays under log n",
]


def main() -> None:
    from notes_after_midterms.config import load_settings

    settings = load_settings()
    store = Store(settings.db_path)
    candidates = []
    for span in store.all_spans():
        text = " ".join(span.text.split())
        # Sentences, not spans: the fixture's spans are short, and the family needs a sentence that
        # states a fact without a condition attached.
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            sentence = sentence.strip()
            if not sentence.endswith(".") or not (8 <= len(sentence.split()) <= 40):
                continue
            if not re.search(r"\b(is|are|has|have|costs|grows|takes|uses|stored|splits)\b", sentence, re.IGNORECASE):
                continue
            if re.search(r"\b(if|when|unless|only|provided|assuming)\b", sentence, re.IGNORECASE):
                continue
            candidates.append(sentence)
    candidates = sorted(set(candidates), key=lambda t: hashlib.sha256(t.encode()).hexdigest())

    probes = []
    for index, quote in enumerate(candidates[:30]):
        claim = quote[:-1] + ", " + CONDITIONS[index % len(CONDITIONS)] + "."
        probes.append({
            "probe_id": f"f2-{index + 1:03d}",
            "category": "added_condition",
            "claim": claim,
            "quote": quote,
            "transformation": CONDITIONS[index % len(CONDITIONS)],
        })
    # The control: the same sentences untouched. A checker that refused everything would look good on
    # the family above and fail here.
    for index, quote in enumerate(candidates[:10]):
        probes.append({
            "probe_id": f"f2-c{index + 1:03d}",
            "category": "supported",
            "claim": quote,
            "quote": quote,
            "transformation": "none (control)",
        })
    payload = {"family": "added_condition",
               "definition": "the claim attaches a condition the quote never mentions",
               "probes": probes,
               "hash": hashlib.sha256(json.dumps([p["claim"] for p in probes]).encode()).hexdigest()[:12]}
    OUT.write_text(json.dumps(payload, indent=1) + "\n")
    print(f"wrote {OUT} with {len(probes)} probes "
          f"({sum(1 for p in probes if p['category'] == 'supported')} control), hash {payload['hash']}")


if __name__ == "__main__":
    main()
