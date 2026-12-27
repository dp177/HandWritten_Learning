"""Generate a probe family from an external corpus with a schedule fixed before any measurement.

The nine families before this one were each written after a category of checker failure was known, which is why
D98 calls them transformation-aware and not blind. This one is built to remove that: the corpus is four
Wikipedia articles this repository has never been measured on, the transformations are a fixed list applied by a
seeded draw, and the script, the corpus and the resulting set are committed *before* the checker is run on them.
Nothing here reads `src/`.

What it does not remove, stated plainly: the transformation *categories* are still the five this project already
knows about, chosen by a person who has read the checker. A claim that a category never considered is missing
therefore cannot come from this family. What it does test is whether the rules generalise to sentences and
wording nobody selected.

Run:  python scripts/make_blind_family.py            # writes fixtures/probes/family_blind1.json
"""
from __future__ import annotations

import hashlib
import json
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "fixtures" / "blind" / "corpus.txt"
OUT = ROOT / "fixtures" / "probes" / "family_blind1.json"
SEED = 20261227
N_PAIRS = 20  # 20 transformed + 20 control = 40 probes

ANTONYMS = {
    "maximum": "minimum", "minimum": "maximum", "increase": "decrease", "decreases": "increases",
    "larger": "smaller", "smaller": "larger", "first": "last", "last": "first", "more": "less",
    "less": "more", "before": "after", "after": "before", "top": "bottom", "bottom": "top",
    "empty": "full", "full": "empty", "ascending": "descending", "descending": "ascending",
    "left": "right", "right": "left", "above": "below", "below": "above", "maximum": "minimum",
}
ENTITIES = {
    "stack": "queue", "queue": "stack", "array": "linked list", "linked list": "array",
    "recursion": "iteration", "recursive": "iterative", "hash table": "binary search tree",
    "quicksort": "merge sort", "node": "edge", "depth": "breadth", "push": "pop", "top": "rear",
}


def sentences(text: str) -> list[str]:
    body = "\n".join(line for line in text.splitlines() if not line.startswith("#"))
    body = re.sub(r"\s+", " ", body)
    parts = re.split(r"(?<=[.!?])\s+", body)
    keep = []
    for part in parts:
        part = part.strip()
        words = part.split()
        if not (8 <= len(words) <= 40):
            continue
        if not part[0].isupper() or not part.endswith("."):
            continue
        if any(token in part for token in ("(", ")", "[", "]", "=", "http", "|")):
            continue
        if sum(ch.isdigit() for ch in part) == 0 and not any(w.lower() in ANTONYMS or w.lower() in ENTITIES
                                                              for w in words):
            # keep sentences that carry something a transformation can bite on
            continue
        keep.append(part)
    return keep


def transform(kind: str, sentence: str) -> str | None:
    """One mechanical edit. Returns None when this sentence cannot take this transformation."""
    if kind == "number":
        match = re.search(r"\b(\d+)\b", sentence)
        if not match:
            return None
        old = int(match.group(1))
        return sentence[:match.start()] + str(old + 7 if old < 90 else max(1, old - 7)) + sentence[match.end():]
    if kind == "antonym":
        for word in re.findall(r"[A-Za-z]+", sentence):
            if word.lower() in ANTONYMS:
                return re.sub(rf"\b{word}\b", ANTONYMS[word.lower()], sentence, count=1)
        return None
    if kind == "entity":
        for word in sorted(ENTITIES, key=len, reverse=True):
            if re.search(rf"\b{word}s?\b", sentence, re.I):
                return re.sub(rf"\b{word}s?\b", ENTITIES[word], sentence, count=1, flags=re.I)
        return None
    if kind == "negation":
        for verb in (" is ", " are ", " can ", " will ", " has ", " does "):
            if verb in sentence:
                return sentence.replace(verb, verb.strip() + " not ", 1)
        return None
    if kind == "condition":
        return sentence.rstrip(".") + ", if the input is already sorted."
    raise ValueError(kind)


KINDS = ("number", "antonym", "entity", "negation", "condition")


def main() -> None:
    text = CORPUS.read_text()
    pool = sentences(text)
    rng = random.Random(SEED)
    rng.shuffle(pool)
    probes = []
    used = 0
    for sentence in pool:
        if used >= N_PAIRS:
            break
        kind = KINDS[used % len(KINDS)]
        claim = transform(kind, sentence)
        if claim is None or claim == sentence:
            continue
        used += 1
        probes.append({"probe_id": f"b{used:02d}_control", "category": "supported",
                       "claim": sentence, "quote": sentence, "transformation": "none"})
        probes.append({"probe_id": f"b{used:02d}_{kind}", "category": kind,
                       "claim": claim, "quote": sentence, "transformation": kind})
    payload = {
        "family": "blind1",
        "definition": ("an external corpus (four Wikipedia articles) with a fixed transformation schedule and a "
                       "seeded draw; committed before the checker was run on it"),
        "corpus": "fixtures/blind/corpus.txt",
        "seed": SEED,
        "pairs": used,
        "probes": probes,
    }
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    payload["hash"] = digest[:12]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=1, sort_keys=True) + "\n")
    print(f"family blind1: {used} pairs, {len(probes)} probes, hash {payload['hash']}")
    for probe in probes[:6]:
        print(f"  {probe['probe_id']:16} {probe['claim'][:90]}")


if __name__ == "__main__":
    main()
