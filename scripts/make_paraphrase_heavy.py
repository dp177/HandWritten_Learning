"""Generate a heavy-rewrite paraphrase family: claims that keep the meaning and change the structure.

`family_paraphrase1` covered light edits only: one substituted word, a leading hedge, a possessive turned into an
of-phrase, a clause moved to the front. Its 23/24 therefore says the checker tolerates light rewording, and
nothing about rewrites that change the shape of a sentence. This family is that second measurement: passive to
active where an agent is named, two adjacent sentences merged, a because-clause turned into a so-clause, and a
definition restated as "is defined as" or "refers to".

Every row is meaning-preserving by construction and expected to be ACCEPTED, so the number this produces is a
false-refusal rate. The corpora are the two already committed for the blind and light-paraphrase families, and
the quota and draw are fixed here; the generator, the set and this file are committed before any measurement.

Run:  python scripts/make_paraphrase_heavy.py
"""
from __future__ import annotations

import hashlib
import json
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORPORA = [ROOT / "fixtures" / "blind" / "corpus_paraphrase.txt", ROOT / "fixtures" / "blind" / "corpus.txt"]
OUT = ROOT / "fixtures" / "probes" / "family_paraphrase_heavy.json"
SEED = 20261229
N_PER_KIND = 8


def sentences(texts: list[str]) -> list[list[str]]:
    """Returns the corpus as a list of sentence lists, one list per paragraph, so adjacent pairs stay adjacent."""
    out: list[list[str]] = []
    for text in texts:
        body = "\n".join(line for line in text.splitlines() if not line.startswith("#"))
        for paragraph in body.split("\n\n"):
            paragraph = re.sub(r"\s+", " ", paragraph).strip()
            if not paragraph:
                continue
            kept = []
            for part in re.split(r"(?<=[.!?])\s+", paragraph):
                part = part.strip()
                words = part.split()
                if not (8 <= len(words) <= 40) or not part[0].isupper() or not part.endswith("."):
                    continue
                if any(token in part for token in ("(", ")", "[", "]", "=", "http", "|", '"', "/", "+")):
                    continue
                if sum(ch.isalpha() or ch.isspace() or ch in ",.'-" for ch in part) / max(1, len(part)) < 0.97:
                    continue
                if re.search(r"\d+[a-zA-Z]|[a-zA-Z]\d+", part):
                    continue
                kept.append(part)
            if kept:
                out.append(kept)
    return out


def passive_to_active(sentence: str) -> str | None:  # noqa: D401 - kept for the record, not used (see main)
    match = re.search(r"\b(is|are)\s+([a-z]+ed)\s+by\s+the\s+([a-z]+)\b", sentence)
    if not match:
        return None
    verb = match.group(2)[:-2] + ("es" if match.group(2).endswith(("ses", "xes", "ches")) else "s")
    active = f"the {match.group(3)} {verb}"
    return sentence[:match.start()] + active + sentence[match.end():]


def clause_merge(sentence: str, following: str | None) -> str | None:
    if not following:
        return None
    merged = sentence.rstrip(".") + ", and " + following[0].lower() + following[1:]
    return merged if len(merged.split()) <= 60 else None


def consequence(sentence: str) -> str | None:
    match = re.search(r"^(.+?)\s+because\s+(.+)$", sentence.rstrip("."))
    if not match:
        return None
    effect, cause = match.group(1), match.group(2)
    return cause[0].upper() + cause[1:] + ", so " + effect[0].lower() + effect[1:] + "."


def definition(sentence: str) -> str | None:
    match = re.search(r"^([A-Z][A-Za-z ]{2,30}?)\s+is\s+([a-z].+)$", sentence.rstrip("."))
    if not match:
        return None
    form = "is defined as" if len(match.group(1).split()) <= 3 else "refers to"
    return f"{match.group(1)} {form} {match.group(2)}."


def main() -> None:
    corpus = sentences([path.read_text() for path in CORPORA])
    flat = [sentence for paragraph in corpus for sentence in paragraph]
    probes: list[dict] = []

    def add(kind: str, claim: str, quote: str, index: int) -> None:
        probes.append({"probe_id": f"h{len(probes) + 1:03d}_{kind}", "category": f"paraphrase_{kind}",
                       "claim": claim, "quote": quote, "transformation": kind, "expected": "supported",
                       "corpus_index": index})

    # Passive to active was written first and dropped before any measurement: a regular-expression rewrite of
    # "is <verb>ed by the <agent>" produced sentences like "The timing for this the write governs policy", which
    # is a broken claim rather than a paraphrase, and testing the checker against broken grammar would measure
    # the wrong thing. The three that remain can be applied without changing what the sentence says.
    for kind, fn in (("definition", definition),):
        rng = random.Random(SEED + len(kind))
        order = list(range(len(flat)))
        rng.shuffle(order)
        taken = 0
        for index in order:
            if taken >= N_PER_KIND:
                break
            claim = fn(flat[index])
            if not claim or claim == flat[index]:
                continue
            taken += 1
            add(kind, claim, flat[index], index)

    # Merge and consequence need a neighbour or a because-clause, so they walk the paragraphs, not the flat list.
    for kind in ("merge", "consequence"):
        rng = random.Random(SEED + len(kind) * 7)
        paragraphs = list(range(len(corpus)))
        rng.shuffle(paragraphs)
        taken = 0
        for p_index in paragraphs:
            if taken >= N_PER_KIND:
                break
            paragraph = corpus[p_index]
            for position, sentence in enumerate(paragraph):
                if taken >= N_PER_KIND:
                    break
                if kind == "merge":
                    claim = clause_merge(sentence, paragraph[position + 1] if position + 1 < len(paragraph) else None)
                    quote = (sentence + " " + paragraph[position + 1]) if position + 1 < len(paragraph) else ""
                else:
                    claim = consequence(sentence)
                    quote = sentence
                if not claim or claim == quote:
                    continue
                taken += 1
                add(kind, claim, quote, p_index * 100 + position)

    payload = {
        "family": "paraphrase_heavy",
        "definition": ("meaning-preserving rewrites that change sentence structure (passive to active, two "
                       "sentences merged, because turned into so, definition restated) from the two committed "
                       "external corpora; every row expected supported, so the number is a false-refusal rate"),
        "corpora": [str(path.relative_to(ROOT)) for path in CORPORA],
        "seed": SEED,
        "per_kind": N_PER_KIND,
        "probes": probes,
    }
    payload["hash"] = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:12]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=1, sort_keys=True) + "\n")
    counts: dict[str, int] = {}
    for probe in probes:
        counts[probe["transformation"]] = counts.get(probe["transformation"], 0) + 1
    print(f"family paraphrase_heavy: {len(probes)} probes, hash {payload['hash']}, {counts}")
    for probe in probes[:5]:
        print(f"  {probe['probe_id']:22} {probe['claim'][:95]}")


if __name__ == "__main__":
    main()
