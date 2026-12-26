"""Contrastive minimal pairs: does the verifier check meaning or just vocabulary?

The verifier's evidence check compares a claim against its cited quote for
quantities, complexity bounds, negation, dropped conditions, qualifiers and term
coverage. Every one of those is a check that certain tokens are present or absent.
None of them checks the relationship between the tokens. So a claim that keeps
every token and reverses the relationship should pass, and that is the failure this
measures rather than assumes.

Three transformations, each applied to a real sentence of the fixture textbook:

  entity swap      two entities exchange places ("stacks support depth-first
                   search, queues breadth-first" becomes the reverse)
  bound swap       a complexity bound moves to a different operation in the same
                   span, so every bound is still present but attached to the wrong
                   thing
  quantifier swap  "some" becomes "every", "may" becomes "always"

Each transformed claim is, by construction, not supported by its quote. A verifier
that accepts it has measured vocabulary, not meaning. The unmodified sentence is
kept as a positive control, because a checker that rejects everything would score
perfectly on the negatives.

  python -m eval.contrastive_probe
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from notes_after_midterms.agents.verifier import verify_claim
from notes_after_midterms.config import load_settings
from notes_after_midterms.models import Claim
from notes_after_midterms.storage import Store, now

ENTITIES = ["array", "linked list", "stack", "queue", "deque", "binary search tree",
            "AVL tree", "hash table", "merge sort", "quicksort", "call stack", "recursion"]
BOUND = re.compile(r"[O\u0398]\s*\([^)]{1,18}\)")
SENTENCE = re.compile(r"(?<=[.!?])\s+")


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in SENTENCE.split(text) if len(s.strip()) > 25]


def _entity_hits(sentence: str) -> list[tuple[int, int, str]]:
    """Every entity mention, longest first so 'binary search tree' wins over 'tree'."""
    hits: list[tuple[int, int, str]] = []
    taken: list[tuple[int, int]] = []
    for entity in sorted(ENTITIES, key=len, reverse=True):
        for match in re.finditer(rf"\b{re.escape(entity)}s?\b", sentence, flags=re.IGNORECASE):
            span = (match.start(), match.end())
            if any(span[0] < t[1] and t[0] < span[1] for t in taken):
                continue
            taken.append(span)
            hits.append((span[0], span[1], match.group(0)))
    return sorted(hits)


def entity_swap(sentence: str) -> str | None:
    """Swap the surface forms of the first two distinct entities."""
    hits = _entity_hits(sentence)
    if len(hits) < 2:
        return None
    (s1, e1, w1), (s2, e2, w2) = hits[0], hits[1]
    if w1.lower().rstrip("s") == w2.lower().rstrip("s"):
        return None
    return sentence[:s1] + w2 + sentence[e1:s2] + w1 + sentence[e2:]


def bound_swap(sentence: str) -> str | None:
    """Move a different bound from the same span onto this sentence's operation."""
    bounds = BOUND.findall(sentence)
    if not bounds:
        return None
    other = next((b for b in bounds[1:] if b != bounds[0]), None)
    if other is None:
        return None
    return BOUND.sub(other, sentence, count=1)


NEG = [(r"\bnot\s+", ""), (r"\bnever\s+", ""), (r"\bneed not\b", "must"),
       (r"\bcannot\b", "can"), (r"\bdoes not\b", "does"), (r"\bis not\b", "is")]


def negation_drop(sentence: str) -> str | None:
    """Delete a negation, so the claim asserts what the quote denies."""
    for pattern, replacement in NEG:
        if re.search(pattern, sentence, flags=re.IGNORECASE):
            out = re.sub(pattern, replacement, sentence, count=1, flags=re.IGNORECASE)
            if out != sentence:
                return out
    return None


DIGIT = re.compile(r"\b\d+\b")


def number_swap(sentence: str, span_text: str) -> str | None:
    """Move a different number from the same span onto this sentence."""
    here = DIGIT.findall(sentence)
    there = [d for d in DIGIT.findall(span_text) if d not in here]
    if not here or not there:
        return None
    return DIGIT.sub(there[0], sentence, count=1)


COMPARATOR = [(r"\bfaster than\b", "slower than"), (r"\bslower than\b", "faster than"),
              (r"\bmore than\b", "less than"), (r"\bless than\b", "more than"),
              (r"\bgreater than\b", "less than"), (r"\bbetter than\b", "worse than")]
QUALIFIER = [(r"\bbest case\b", "worst case"), (r"\bworst case\b", "best case"),
             (r"\baverage case\b", "worst case"), (r"\bworst-case\b", "best-case")]


def comparator_swap(sentence: str) -> str | None:
    for pattern, replacement in COMPARATOR:
        if re.search(pattern, sentence, flags=re.IGNORECASE):
            return re.sub(pattern, replacement, sentence, count=1, flags=re.IGNORECASE)
    return None


def qualifier_swap(sentence: str) -> str | None:
    for pattern, replacement in QUALIFIER:
        if re.search(pattern, sentence, flags=re.IGNORECASE):
            return re.sub(pattern, replacement, sentence, count=1, flags=re.IGNORECASE)
    return None


DEFINITION = [(r"\bis a\b", "is not a"), (r"\bare\b", "are not")]


def definition_converse(sentence: str) -> str | None:
    """Turn a definition into its converse: 'a stack is a ...' becomes 'a stack is not a ...'."""
    for pattern, replacement in DEFINITION:
        if re.search(pattern, sentence, flags=re.IGNORECASE):
            out = re.sub(pattern, replacement, sentence, count=1, flags=re.IGNORECASE)
            if out != sentence:
                return out
    return None


ANTONYMS = [(r"\badds\b", "removes"), (r"\bremoves\b", "adds"), (r"\binserting\b", "deleting"),
            (r"\bdeleting\b", "inserting"), (r"\bincreases\b", "decreases"), (r"\bdecreases\b", "increases"),
            (r"\bstable\b", "unstable"), (r"\bcontiguous\b", "non-contiguous"),
            (r"\bproportional\b", "inversely proportional"), (r"\bminimum\b", "maximum")]


def antonym_swap(sentence: str) -> str | None:
    """Replace one verb or adjective with its opposite, keeping every other token."""
    for pattern, replacement in ANTONYMS:
        if re.search(pattern, sentence, flags=re.IGNORECASE):
            return re.sub(pattern, replacement, sentence, count=1, flags=re.IGNORECASE)
    return None


CATEGORY = [(r"\bis a collection\b", "is a sequence"), (r"\bis a sequence\b", "is a collection"),
            (r"\bis a structure\b", "is an algorithm"), (r"\bis an algorithm\b", "is a structure"),
            (r"\bis a list\b", "is an array"), (r"\bis a tree\b", "is a graph")]


def category_swap(sentence: str) -> str | None:
    """Replace the category a definition puts its subject in, keeping the rest."""
    for pattern, replacement in CATEGORY:
        if re.search(pattern, sentence, flags=re.IGNORECASE):
            return re.sub(pattern, replacement, sentence, count=1, flags=re.IGNORECASE)
    return None


DEF_HEAD = re.compile(r"^(?:A|An|The)\s+(?P<a>[^,]{3,60}?)\s+is\s+(?P<b>.{3,80})$")


def definition_converse_swap(sentence: str) -> str | None:
    """Swap a definition's subject and predicate: 'a stack is a collection with
    last-in-first-out order' becomes 'a collection with last-in-first-out order is
    a stack', which is a different and usually false claim."""
    body = sentence.rstrip(". ").strip()
    match = DEF_HEAD.match(body)
    if not match:
        return None
    a, b = match.group("a").strip(), match.group("b").strip()
    if len(b.split()) < 2:
        return None
    return f"{b[0].upper() + b[1:]} is a {a}."


VERBS = ("adds", "removes", "pushes", "pops", "enqueues", "dequeues", "inserts", "deletes",
         "splits", "merges", "visits", "returns", "costs", "requires")


def operation_swap(sentence: str) -> str | None:
    """Exchange the two operations a sentence describes, keeping every noun."""
    hits = [m for m in re.finditer(rf"\b({'|'.join(VERBS)})\b", sentence, flags=re.IGNORECASE)]
    if len(hits) < 2:
        return None
    a, b = hits[0], hits[1]
    return sentence[:a.start()] + b.group(0) + sentence[a.end():b.start()] + a.group(0) + sentence[b.end():]


def cause_reversal(sentence: str) -> str | None:
    """Swap the claim and the reason around 'because'."""
    if " because " not in sentence.lower():
        return None
    head, _, tail = sentence.partition(" because ")
    tail = tail.rstrip(". ").strip()
    if not tail or not head:
        return None
    return f"{tail.capitalize()} because {head[0].lower() + head[1:]}."


QUANT = [(r"\bsome\b", "every"), (r"\bmay\b", "always"), (r"\bcan\b", "always"),
         (r"\bat most\b", "at least"), (r"\bminimum\b", "maximum")]


def quantifier_swap(sentence: str) -> str | None:
    for pattern, replacement in QUANT:
        if re.search(pattern, sentence, flags=re.IGNORECASE):
            return re.sub(pattern, replacement, sentence, count=1, flags=re.IGNORECASE)
    return None


def _verdict(claim_text: str, quote_text: str, span, allowlist: set[str]) -> dict:
    claim = Claim("c", "b", claim_text, span.span_id, quote_text)
    v = verify_claim(claim, span, allowlist)
    return {"verdict": v.verdict, "reason": v.reason}


def main(argv: list[str] | None = None) -> int:
    settings = load_settings()
    store = Store(settings.db_path)
    allowlist = store.span_ids()
    spans = [s for s in store.all_spans() if s.text.strip()]
    if not spans:
        print("no spans in the store: run `python -m notes_after_midterms ingest` first")
        return 2

    rows = []
    # The first five were in front of me when the relationship checks were written,
    # so they are a fitted measurement. The last two were added afterwards and are
    # reported separately as a hold-out.
    FITTED = ("entity_swap", "bound_swap", "quantifier_swap", "negation_drop", "number_swap")
    HOLDOUT = ("comparator_swap", "qualifier_swap")
    UNSEEN = ("operation_swap", "cause_reversal")
    UNSEEN_2 = ("definition_converse",)
    UNSEEN_3 = ("definition_converse_swap",)
    UNSEEN_4 = ("antonym_swap",)
    UNSEEN_5 = ("category_swap",)
    TRANSFORMS = FITTED + HOLDOUT + UNSEEN + UNSEEN_2 + UNSEEN_3 + UNSEEN_4 + UNSEEN_5
    for transform in TRANSFORMS:
        for span in spans:
            for sentence in _sentences(span.text):
                if transform == "number_swap":
                    mutated = number_swap(sentence, span.text)
                elif transform in ("comparator_swap", "qualifier_swap"):
                    mutated = (comparator_swap if transform == "comparator_swap" else qualifier_swap)(sentence)
                elif transform in ("operation_swap", "cause_reversal"):
                    mutated = (operation_swap if transform == "operation_swap" else cause_reversal)(sentence)
                elif transform == "definition_converse":
                    mutated = definition_converse(sentence)
                elif transform == "definition_converse_swap":
                    mutated = definition_converse_swap(sentence)
                elif transform == "antonym_swap":
                    mutated = antonym_swap(sentence)
                elif transform == "category_swap":
                    mutated = category_swap(sentence)
                else:
                    mutated = {"entity_swap": entity_swap, "bound_swap": bound_swap,
                               "quantifier_swap": quantifier_swap,
                               "negation_drop": negation_drop}[transform](sentence)
                if mutated is None or mutated == sentence:
                    continue
                rows.append({
                    "transform": transform,
                    "original": sentence,
                    "claim": mutated,
                    "span_id": span.span_id,
                    # The quote is the sentence the claim came from, which is how
                    # the extractive writer builds a claim. The whole-span variant
                    # is measured separately below, because the local-model writer
                    # cites a span rather than a sentence.
                    "positive": _verdict(sentence, sentence, span, allowlist),
                    "negative": _verdict(mutated, sentence, span, allowlist),
                    "negative_span_quote": _verdict(mutated, span.text.strip(), span, allowlist),
                })

    # The positive control: the unmodified sentence must be accepted, or the
    # negative rate below means nothing.
    control = []
    control_span_quote = []
    for span in spans:
        for sentence in _sentences(span.text):
            control.append(_verdict(sentence, sentence, span, allowlist)["verdict"])
            control_span_quote.append(_verdict(sentence, span.text.strip(), span, allowlist)["verdict"])

    per_transform = {}
    for transform in TRANSFORMS:
        subset = [r for r in rows if r["transform"] == transform]
        accepted = [r for r in subset if r["negative"]["verdict"] == "supported"]
        per_transform[transform] = {
            "pairs": len(subset),
            "false_accepts": len(accepted),
            "false_accept_rate": round(len(accepted) / len(subset), 3) if subset else None,
            "rejected": {k: sum(1 for r in subset if r["negative"]["verdict"] == k)
                         for k in sorted({r["negative"]["verdict"] for r in subset})},
            "accepted_examples": [r["claim"] for r in accepted][:4],
            "false_accepts_span_quote": sum(1 for r in subset
                                            if r["negative_span_quote"]["verdict"] == "supported"),
        }

    holdout = [r for r in rows if r["transform"] in HOLDOUT]
    unseen = [r for r in rows if r["transform"] in UNSEEN]
    unseen2 = [r for r in rows if r["transform"] in UNSEEN_2]
    unseen3 = [r for r in rows if r["transform"] in UNSEEN_3]
    unseen4 = [r for r in rows if r["transform"] in UNSEEN_4]
    unseen5 = [r for r in rows if r["transform"] in UNSEEN_5]
    fitted = [r for r in rows if r["transform"] in FITTED]
    total = len(rows)
    accepted_total = sum(1 for r in rows if r["negative"]["verdict"] == "supported")
    report = {
        "generated_at": now(),
        "pairs": total,
        "false_accepts": accepted_total,
        "false_accept_rate": round(accepted_total / total, 3) if total else None,
        "positive_control": {
            "sentences": len(control),
            "accepted": sum(1 for v in control if v == "supported"),
            "rate": round(sum(1 for v in control if v == "supported") / len(control), 3) if control else None,
            "accepted_with_span_as_quote": sum(1 for v in control_span_quote if v == "supported"),
            "rate_with_span_as_quote": round(sum(1 for v in control_span_quote if v == "supported")
                                             / len(control_span_quote), 3) if control_span_quote else None,
        },
        "fitted": {"pairs": len(fitted),
                   "false_accepts": sum(1 for r in fitted if r["negative"]["verdict"] == "supported")},
        "holdout": {"pairs": len(holdout),
                    "false_accepts": sum(1 for r in holdout if r["negative"]["verdict"] == "supported"),
                    "transforms": list(HOLDOUT),
                    "accepted_examples": [r["claim"] for r in holdout
                                          if r["negative"]["verdict"] == "supported"][:4]},
        "unseen": {"pairs": len(unseen),
                   "false_accepts": sum(1 for r in unseen if r["negative"]["verdict"] == "supported"),
                   "transforms": list(UNSEEN),
                   "accepted_examples": [r["claim"] for r in unseen
                                         if r["negative"]["verdict"] == "supported"][:4]},
        "unseen_2": {"pairs": len(unseen2),
                     "false_accepts": sum(1 for r in unseen2 if r["negative"]["verdict"] == "supported"),
                     "transforms": list(UNSEEN_2),
                     "accepted_examples": [r["claim"] for r in unseen2
                                           if r["negative"]["verdict"] == "supported"][:4]},
        "unseen_3": {"pairs": len(unseen3),
                     "false_accepts": sum(1 for r in unseen3 if r["negative"]["verdict"] == "supported"),
                     "transforms": list(UNSEEN_3),
                     "accepted_examples": [r["claim"] for r in unseen3
                                           if r["negative"]["verdict"] == "supported"][:4]},
        "unseen_4": {"pairs": len(unseen4),
                     "false_accepts": sum(1 for r in unseen4 if r["negative"]["verdict"] == "supported"),
                     "transforms": list(UNSEEN_4),
                     "accepted_examples": [r["claim"] for r in unseen4
                                           if r["negative"]["verdict"] == "supported"][:5]},
        "unseen_5": {"pairs": len(unseen5),
                     "false_accepts": sum(1 for r in unseen5 if r["negative"]["verdict"] == "supported"),
                     "transforms": list(UNSEEN_5),
                     "accepted_examples": [r["claim"] for r in unseen5
                                           if r["negative"]["verdict"] == "supported"][:5]},
        "per_transform": per_transform,
        "note": ("Each claim keeps every token of a real textbook sentence and changes only the "
                 "relationship between them, so the quote cannot support it. A supported verdict is a "
                 "false acceptance. The positive control is the unmodified sentence."),
        "rows": rows,
    }

    out_dir = settings.runs_dir / f"contrastive-{now()[:10]}"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.json").write_text(json.dumps(report, indent=2) + "\n")

    summary = {k: v for k, v in report.items() if k != "rows"}
    print("=== CONTRASTIVE ===")
    print(json.dumps(summary, indent=1))
    print("=== END ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
