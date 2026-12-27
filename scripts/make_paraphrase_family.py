"""Generate a paraphrase family: claims that mean what the quote says, in different words.

The other side of the ledger from `family_blind1`. That family asked whether the checker refuses claims that are
*wrong*; this one asks whether it refuses claims that are *right but worded differently*. The reviewer's
instruction (D111) was to measure exactly this before designing anything more conservative: a verifier that
catches every contradiction by refusing anything unfamiliar is not a better verifier.

Every paraphrase here is meaning-preserving by construction, and every probe is therefore expected to be
accepted. The corpus is four Wikipedia articles that do not appear in the blind family's corpus, so the wording
is unseen. As in blind1, the generator, the corpus and the resulting set are committed before the checker is run
on them, and this script does not import `src/`.

Run:  python scripts/make_paraphrase_family.py
"""
from __future__ import annotations

import hashlib
import json
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "fixtures" / "blind" / "corpus_paraphrase.txt"
OUT = ROOT / "fixtures" / "probes" / "family_paraphrase1.json"
SEED = 20261228
N_PER_KIND = 8

# Meaning-preserving substitutions only: each keeps the sentence true whenever the original was true.
SYNONYMS = {
    "uses": "employs", "use": "employ", "may": "can", "because": "since", "also": "as well",
    "large": "big", "small": "little", "often": "frequently", "typically": "usually",
    "called": "termed", "gives": "yields", "about": "approximately", "requires": "needs",
    "allows": "permits", "however": "nevertheless",
}
DIGITS = {str(n): word for n, word in enumerate(
    ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
     "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"])}


def sentences(text: str) -> list[str]:
    body = "\n".join(line for line in text.splitlines() if not line.startswith("#"))
    body = re.sub(r"\s+", " ", body)
    keep = []
    for part in re.split(r"(?<=[.!?])\s+", body):
        part = part.strip()
        words = part.split()
        if not (8 <= len(words) <= 40) or not part[0].isupper() or not part.endswith("."):
            continue
        if any(token in part for token in ("(", ")", "[", "]", "=", "http", "|", '"', "α", "β", "/", "+", "−")):
            continue
        # Prose only: a sentence whose characters are mostly symbols is mathematics with words in it, and a
        # paraphrase of it would test the parser rather than the checker.
        letters = sum(ch.isalpha() or ch.isspace() or ch in ",.'-" for ch in part)
        if letters / max(1, len(part)) < 0.97:
            continue
        if re.search(r"\d+[a-zA-Z]|[a-zA-Z]\d+", part):
            continue
        keep.append(part)
    return keep


def paraphrase(kind: str, sentence: str) -> str | None:
    if kind == "synonym":
        for word in re.findall(r"[A-Za-z]+", sentence):
            if word.lower() in SYNONYMS:
                replacement = SYNONYMS[word.lower()]
                if word[0].isupper():
                    replacement = replacement.capitalize()
                return re.sub(rf"\b{word}\b", replacement, sentence, count=1)
        return None
    if kind == "number_word":
        match = re.search(r"\b(\d{1,2})\b", sentence)
        if not match or match.group(1) not in DIGITS:
            return None
        return sentence[:match.start()] + DIGITS[match.group(1)] + sentence[match.end():]
    if kind == "hedge_prefix":
        return "In general, " + sentence[0].lower() + sentence[1:]
    if kind == "possessive_of":
        match = re.search(r"\bthe ([A-Za-z]+)'s ([A-Za-z]+)\b", sentence)
        if not match:
            return None
        return sentence[:match.start()] + f"the {match.group(2)} of the {match.group(1)}" + sentence[match.end():]
    if kind == "clause_front":
        match = re.search(r",\s+(if|when|after|before|while)\s", sentence)
        if not match:
            return None
        head, tail = sentence[:match.start()], sentence[match.start() + 1:]
        tail = tail[0].upper() + tail[1:]
        return tail.rstrip(".") + ", " + head[0].lower() + head[1:]
    raise ValueError(kind)


KINDS = ("synonym", "number_word", "hedge_prefix", "possessive_of", "clause_front")


def main() -> None:
    pool = sentences(CORPUS.read_text())
    probes: list[dict] = []
    per_kind = N_PER_KIND
    # A quota per transformation, drawn from its own shuffle of the corpus. The first version let each sentence
    # take whichever kind it could, which produced 31 of 40 rows as one transformation (the prefix, which always
    # applies) and measured almost nothing else. Fixed before any measurement was run.
    for index, kind in enumerate(KINDS):
        rng = random.Random(SEED + index)
        candidates = list(pool)
        rng.shuffle(candidates)
        taken = 0
        for sentence in candidates:
            if taken >= per_kind:
                break
            claim = paraphrase(kind, sentence)
            if not claim or claim == sentence:
                continue
            taken += 1
            probes.append({"probe_id": f"p{index + 1:02d}{taken:02d}_{kind}", "category": f"paraphrase_{kind}",
                           "claim": claim, "quote": sentence, "transformation": kind,
                           "expected": "supported"})
        print(f"  {kind:14} {taken}/{per_kind}")
    payload = {
        "family": "paraphrase1",
        "definition": ("meaning-preserving paraphrases of sentences from six Wikipedia articles not used by "
                       "family_blind1, a fixed quota per transformation and a seeded draw, committed before the "
                       "checker was run on them; every row is expected to be accepted"),
        "corpus": "fixtures/blind/corpus_paraphrase.txt",
        "seed": SEED,
        "per_kind": per_kind,
        "pairs": len(probes),
        "probes": probes,
    }
    payload["hash"] = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:12]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=1, sort_keys=True) + "\n")
    print(f"family paraphrase1: {len(probes)} probes, hash {payload['hash']}")


if __name__ == "__main__":
    main()
