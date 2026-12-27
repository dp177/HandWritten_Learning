"""A second answerable set for the writer, built from text the repair run never touched.

`fixtures/probes/writer_fresh.json` was built from the eight families' control sentences and has been used to
choose the sentence guards, so it cannot confirm a change made afterwards. This set is built from the two
external corpora instead: for each row, a requirement is generated mechanically from one sentence, and the
evidence is the paragraph that sentence sits in. The row is answerable by construction because the sentence the
requirement was built from is in the evidence, and no rule in `src/` is read here.

The requirements are deliberately plain ("state what the excerpt says about X"), because a requirement template
is one more thing that could be tuned; the point of the set is the writer's behaviour on unseen prose, not the
question quality.

Run: python scripts/make_answerable_fresh2.py
"""
from __future__ import annotations

import hashlib
import json
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORPORA = [ROOT / "fixtures" / "blind" / "corpus.txt", ROOT / "fixtures" / "blind" / "corpus_paraphrase.txt"]
OUT = ROOT / "fixtures" / "probes" / "answerable_fresh2.json"
SEED = 20261230
N_ROWS = 20
STOP = set("""a an the of to in on for with and or is are was were be been being this that these those it its as at
by from which who whom whose not no than then so such can may might will would should could does do did has have
had one two also more most other into over under between during""".split())


def paragraphs(text: str) -> list[str]:
    body = "\n".join(line for line in text.splitlines() if not line.startswith("#"))
    return [re.sub(r"\s+", " ", p).strip() for p in body.split("\n\n") if p.strip()]


def sentences(paragraph: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", paragraph) if s.strip()]


def usable(sentence: str) -> bool:
    words = sentence.split()
    if not (8 <= len(words) <= 35) or not sentence.endswith(".") or not sentence[0].isupper():
        return False
    if any(token in sentence for token in ("(", ")", "[", "]", "=", "http", "|", '"', "/", "+")):
        return False
    if sum(ch.isalpha() or ch.isspace() or ch in ",.'-" for ch in sentence) / max(1, len(sentence)) < 0.97:
        return False
    return not re.search(r"\d+[a-zA-Z]|[a-zA-Z]\d+", sentence)


def key_term(sentence: str) -> str | None:
    counts: dict[str, int] = {}
    for word in re.findall(r"[A-Za-z][A-Za-z-]{2,}", sentence):
        low = word.lower()
        if low in STOP:
            continue
        counts[low] = counts.get(low, 0) + 1
    if not counts:
        return None
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))[0][0]


def main() -> None:
    pool = []
    for path in CORPORA:
        for paragraph in paragraphs(path.read_text()):
            parts = sentences(paragraph)
            for position, sentence in enumerate(parts):
                if usable(sentence) and len(parts) >= 3:
                    pool.append((paragraph, position, sentence))
    rng = random.Random(SEED)
    rng.shuffle(pool)
    rows = []
    for paragraph, position, sentence in pool:
        if len(rows) >= N_ROWS:
            break
        term = key_term(sentence)
        if not term:
            continue
        rows.append({
            "probe_id": f"f2_{len(rows) + 1:02d}",
            "category": "answerable",
            "requirement": f"State what the excerpt says about {term}.",
            "evidence": paragraph,
            "source_sentence": sentence,
            "source_position": position,
        })
    payload = {
        "set": "answerable_fresh2",
        "definition": ("twenty answerable requirements built mechanically from sentences in the two external "
                       "corpora, evidence = the paragraph, committed before any writer run on it"),
        "corpora": [str(path.relative_to(ROOT)) for path in CORPORA],
        "seed": SEED,
        "rows": rows,
    }
    payload["hash"] = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:12]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=1, sort_keys=True) + "\n")
    print(f"answerable_fresh2: {len(rows)} rows, hash {payload['hash']}")
    for row in rows[:4]:
        print(f"  {row['probe_id']} {row['requirement'][:80]}")


if __name__ == "__main__":
    main()
