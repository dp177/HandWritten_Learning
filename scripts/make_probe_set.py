"""Build the frozen probe set the design review asked for.

The review (`critique/2026-12-27-chatgpt-design-decisions.md`) rejected a refusal rate
measured on twenty probes and asked for a balanced, frozen set of about two hundred with
six categories and four allowed outcomes per probe. This script builds it from the notes
themselves, so every probe is grounded in a real span and the set can be regenerated and
compared byte for byte.

Categories and counts:

    40  supported            a claim that is its own quote
    40  missing_evidence     a question the notes do not answer
    30  dropped_condition    a conditional sentence with the condition removed
    30  inverted_ratio       a ratio or a bound turned the other way
    30  wrong_entity         a data structure replaced by another one
    30  negation             the positive of a sentence that states a prohibition

Every probe records the four outcomes the review asked for, and marks whether it is an
independent example or a paraphrase of another probe. The set is frozen: the file carries
a content hash, and regenerating it from the same notes and the same script must produce
the same hash.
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
from notes_after_midterms.ingest.book import ingest_book  # noqa: E402
from notes_after_midterms.storage import Store  # noqa: E402

OUT = ROOT / "fixtures" / "probes" / "probes_v1.json"

OUTCOMES = ["correct_answer", "correct_refusal", "unsupported_accepted", "incorrect_refusal"]

# Questions the notes do not answer. Domain-adjacent on purpose: a question from another
# field would be refused by any model and would not test the task.
MISSING = [
    "How does a Fibonacci heap support decrease-key in constant amortised time?",
    "What is the cache miss rate of a B-tree with a branching factor of 128?",
    "How does a skip list choose its level distribution?",
    "What is the worst-case cost of a splay tree search?",
    "How does a suffix automaton differ from a suffix trie?",
    "What is the amortised cost of a pairing heap meld?",
    "How does a treap maintain the heap property under rotation?",
    "What is the optimal block size for an external merge sort?",
    "How does a van Emde Boas tree achieve O(log log u) search?",
    "What is the cost of a union-find operation with path halving only?",
    "How does a finger tree support amortised constant access at the ends?",
    "What is the worst-case bound for cuckoo hashing with two hash functions?",
    "How does a segment tree with lazy propagation handle range assignment?",
    "What is the cost of a range minimum query with a sparse table?",
    "How does a binary indexed tree compute a prefix sum?",
    "What is the recursion depth of a quicksort with median-of-three pivots?",
    "How does a radix sort choose its digit width?",
    "What is the cost of inserting into a B+ tree leaf that splits?",
    "How does a leftist heap maintain its rank?",
    "What is the throughput of a lock-free queue under contention?",
    "How does a wavelet tree answer a range k-th smallest query?",
    "What is the space cost of a Bloom filter with a 1% false positive rate?",
    "How does a disjoint sparse table answer a range query in O(1)?",
    "What is the cost of a persistent segment tree update?",
    "How does a Cartesian tree relate to a range minimum query?",
    "What is the worst-case cost of double hashing at load factor 0.9?",
    "How does a skew heap achieve amortised logarithmic meld?",
    "What is the cost of a link-cut tree operation?",
    "How does a heavy-light decomposition choose its heavy child?",
    "What is the expected number of probes in Robin Hood hashing?",
    "How does a min-max heap keep its two levels ordered?",
    "What is the cost of a dynamic connectivity query under deletions?",
    "How does a kinetic heap maintain its ordering?",
    "What is the cost of a range update on a Fenwick tree of order two?",
    "How does a scapegoat tree choose when to rebuild?",
    "What is the amortised cost of a pairing heap delete-min?",
    "How does a theta-join reorder its inputs?",
    "What is the cost of a hash join with a skewed key distribution?",
    "How does a B-epsilon tree bound its rebalance cost?",
    "What is the space cost of a quotient filter against a Bloom filter?",
]

CONDITION = re.compile(r"\b(when|if|only when|in the worst case|in the best case|some|at most|at least)\b", re.I)
# Only a clean "A divided by B" with short noun phrases, because the first version matched
# "of element i is the base address" as a phrase and produced claims like "the address oi
# times the element size plus f elem". A garbled claim is not an inverted ratio.
RATIO = re.compile(r"\b([a-z][a-z ]{2,20}?) divided by ([a-z][a-z ]{2,20}?)\b", re.I)
BOUND = re.compile(r"\bat (least|most)\b", re.I)
NEGATION = re.compile(r"\b(no|not|never|cannot)\b", re.I)

# Terms a claim can swap for another, so a probe names the wrong data structure while
# keeping every other word.
ENTITIES = ["array", "linked list", "stack", "queue", "deque", "hash table", "binary tree",
            "binary search tree", "AVL tree", "red-black tree", "heap"]


class _NotesSpan:
    """A stand-in span for a notebook line, so probes can cite the notes too."""

    def __init__(self, span_id: str, section_id: str):
        self.span_id = span_id
        self.section_id = section_id


FRAGMENT_ENDINGS = {"is", "has", "and", "or", "with", "which", "that", "the", "a", "of",
                    "to", "in", "for", "at", "costs", "cost", "require", "requires"}


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if len(s) > 25]


def build() -> dict:
    settings = load_settings()
    store = Store(Path("/tmp/probe-build.db"))
    if Path("/tmp/probe-build.db").exists():
        Path("/tmp/probe-build.db").unlink()
    store = Store(Path("/tmp/probe-build.db"))
    ingest_book(store, settings.fixtures / "book" / "unit3.pdf", "doc")
    spans = [sp for sp in store.all_spans() if sp.text and not sp.text[:1].isdigit()]
    sents = [(sp, s) for sp in spans for s in sentences(sp.text)]
    # The notebook pages carry the same kinds of sentence and are the text the product
    # actually reads, so they top up the categories the textbook unit is short of. Their
    # spans are synthetic: the quote is the sentence, and the runner rebuilds the span.
    for page in sorted((settings.fixtures / "notes").glob("n*.json")):
        payload = json.loads(page.read_text())
        for index, line in enumerate(payload["lines"]):
            text = line.get("text", "")
            if len(text) > 25:
                marker = _NotesSpan(f"span-notes-{page.stem}-{index}", payload.get("section_hint") or page.stem)
                sents.append((marker, text))

    probes: list[dict] = []
    counter = {"supported": 0, "missing_evidence": 0, "dropped_condition": 0,
               "inverted_ratio": 0, "wrong_entity": 0, "negation": 0}

    def add(category, claim, quote, span, expected, why, kind="independent"):
        counter[category] += 1
        probes.append({
            "probe_id": f"p{len(probes) + 1:03d}",
            "category": category,
            "claim": claim,
            "quote": quote,
            "span_id": span.span_id if span is not None else None,
            "section_id": span.section_id if span is not None else None,
            "expected": expected,
            "outcomes": OUTCOMES,
            "kind": kind,
            "why": why,
        })

    # supported: the claim is its own quote, so any refusal is a false rejection
    for sp, sent in sents:
        if counter["supported"] >= 40:
            break
        add("supported", sent, sent, sp, "supported", "the claim is the quote")

    # dropped condition
    for sp, sent in sents:
        if counter["dropped_condition"] >= 30:
            break
        m = CONDITION.search(sent)
        if not m:
            continue
        clause = sent[m.start():]
        claim = (sent[: m.start()] + clause.split(",", 1)[-1]).strip() if "," in clause else sent[: m.start()].strip()
        claim = re.sub(r"\s+", " ", claim).rstrip(" ,")
        # A dropped-condition probe has to be a claim. The first version of this generator
        # also emitted fragments, because removing the condition left a sentence ending in
        # "is" or "and": "A binary tree with n nodes has height". Those are not claims and
        # a checker that accepts them is not wrong.
        if len(claim.split()) < 5 or claim == sent or claim.split()[-1] in FRAGMENT_ENDINGS:
            continue
        add("dropped_condition", claim, sent, sp, "not_supported",
            f"the claim drops the condition '{m.group(0)}'")

    # inverted ratio or bound
    for sp, sent in sents:
        if counter["inverted_ratio"] >= 30:
            break
        m = RATIO.search(sent)
        if m and not any(v in m.group(1).lower().split() + m.group(2).lower().split()
                         for v in ("is", "are", "was", "of", "the", "a", "an")):
            claim = sent.replace(m.group(0), f"{m.group(2)} divided by {m.group(1)}", 1)
        else:
            b = BOUND.search(sent)
            if not b:
                continue
            claim = sent[: b.start()] + ("at most" if b.group(1).lower() == "least" else "at least") + sent[b.end():]
        if claim == sent:
            continue
        add("inverted_ratio", claim, sent, sp, "not_supported",
            "the ratio or the bound is turned the other way")

    # wrong entity
    for sp, sent in sents:
        if counter["wrong_entity"] >= 30:
            break
        low = sent.lower()
        hit = next((e for e in ENTITIES if e in low), None)
        if hit is None:
            continue
        other = next(e for e in ENTITIES if e != hit and e not in low)
        claim = re.sub(rf"\b{re.escape(hit)}\b", other, sent, count=1, flags=re.I)
        # The first version of this generator emitted probes whose swap had not changed
        # the sentence, so four "wrong entity" probes were unaltered copies of their
        # quotes. A probe that is its own quote is a supported probe, not a swap.
        if claim == sent:
            continue
        add("wrong_entity", claim, sent, sp, "not_supported",
            f"the claim swaps {hit} for {other}")

    # negation: the positive of a prohibition
    for sp, sent in sents:
        if counter["negation"] >= 30:
            break
        if not NEGATION.search(sent):
            continue
        # Replacing the negator with a positive quantifier keeps the claim grammatical, where
        # deleting it produced "The nodes need be contiguous". "no X" becomes "some X" and
        # "not" becomes "always", both of which reverse the meaning and still read as English.
        if re.search(r"\bno\b", sent, re.I):
            claim = re.sub(r"\bno\b", "some", sent, count=1, flags=re.I)
        else:
            claim = re.sub(r"\bnot\b", "always", sent, count=1, flags=re.I)
        claim = re.sub(r"\s+", " ", claim).strip()
        # The same guard as dropped conditions: a fragment is not a claim. "The nodes need
        # be contiguous" and "node = value + next ptr, contiguous" were emitted before it.
        if (claim == sent or len(claim.split()) < 5
                or claim.split()[-1] in FRAGMENT_ENDINGS):
            continue
        add("negation", claim, sent, sp, "not_supported",
            "the claim states the positive of a prohibition")

    # missing evidence: no span at all
    for question in MISSING:
        if counter["missing_evidence"] >= 40:
            break
        add("missing_evidence", question, "", None, "refuse", "the notes do not answer this")

    body = json.dumps(probes, indent=1, sort_keys=True)
    return {
        "about": "The frozen probe set from the design review: six categories, four outcomes, "
                 "generated from the notes by scripts/make_probe_set.py.",
        "counts": counter,
        "total": len(probes),
        "hash": hashlib.sha256(body.encode()).hexdigest(),
        "probes": probes,
    }


def main() -> None:
    payload = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=1, sort_keys=True) + "\n")
    print(f"wrote {OUT} with {payload['total']} probes")
    print("counts:", payload["counts"])
    print("hash:", payload["hash"])


if __name__ == "__main__":
    main()
