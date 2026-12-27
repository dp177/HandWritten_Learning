"""Verifier: can block a line.

It sees the draft and the source spans. It does not see the writer's reasoning or
the style prompt, so a persuasive draft cannot argue its way past it.

Two layers:

* Hard gate. The span id must be in the allowlist, the quote must appear in the
  span character for character, and the span must belong to a document whose hash
  was recorded at ingestion. A citation that opens the right page but misquotes
  it fails here.
* Evidence check. Does the quote actually support this claim? Quantities and
  complexity bounds must match, negation must not flip, conditions the source
  states must not be dropped, and the claim may not introduce terms the quote
  does not contain.

A page number being right is not support. That distinction is the whole point of
this module, so the checker is itself checked against hand-labelled pairs in the
evaluation harness.
"""
from __future__ import annotations

import re

from ..models import Claim, DraftBlock, PageSpan, Verdict

COMPLEXITY = re.compile(r"[OΘ]\s*\([^)]{1,18}\)|Theta\s*\([^)]{1,18}\)")
NUMBER = re.compile(r"(?<![A-Za-z(])\d+(?:\.\d+)?")
NEGATORS = {"not", "no", "never", "cannot", "without", "none", "nor", "isn't", "aren't", "doesn't", "don't"}
CONDITIONS = (" when ", " if ", " only while", " assuming ", " provided ", " only if", " as long as", " whenever ")
UNIVERSALS = ("always", "every", "all ", "regardless", "guaranteed", "in every case", "any size", "any tree")
QUALIFIERS = {
    "balanced": ("balanced",),
    "average": ("average", "expected", "on average"),
    "worst": ("worst",),
    "best": ("best",),
    "amortized": ("amortized",),
    "stable": ("stable",),
    "in_place": ("in place", "in-place"),
}
IMPLEMENTATION_TERMS = ("implemented", "implementation", "represented", "stored in a", "built on")
CONTRADICTIONS = [
    (("in place", "in-place"), ("extra space", "additional space")),
    (("stable",), ("unstable",)),
]
STOP = set("the a an of to in and or for is are was were be been with that this it its as at by from on into than then when if each every all not no costs cost".split())
# Vocabulary the relationship checks below compare. It is the subject matter of
# the fixtures, not a general ontology, so a claim about something outside it is
# checked by the token tests only. That limit is recorded in D48.
DOMAIN_TERMS = ("binary search tree", "binary tree", "linked list", "avl tree", "hash table",
                "merge sort", "call stack", "array", "stack", "queue", "deque", "quicksort",
                "recursion", "heap", "table", "tree", "list", "node")
QUOTE_HEDGES = (" some ", " may ", " can ", " usually ", " typically ", " often ", " in most ")
LOWER_WORDS = ("at least", "minimum", "no less than", "lower bound")
UPPER_WORDS = ("at most", "maximum", "no more than", "upper bound")


def _norm_complexity(text: str) -> set[str]:
    out = set()
    for tok in COMPLEXITY.findall(text):
        cleaned = re.sub(r"\s+", "", tok.lower()).replace("theta", "o")
        out.add(cleaned)
    return out


MULTIPLIER_WORDS = {"once": "1", "twice": "2", "thrice": "3", "double": "2", "triple": "3",
                    "two times": "2", "three times": "3", "four times": "4"}


def _numbers(text: str) -> set[str]:
    """Numbers a line states, with multiplier words read as the numbers they mean.

    "twice log2 n" and "2 log2 n" are the same quantity written two ways, so a claim
    using one and a quote using the other has to compare equal. Without this, a claim
    that doubled a bound the quote stated numerically looked unsupported, and a claim
    that said "twice" where the quote said 1.44 read as supported (round 48, v3-18).
    """
    stripped = COMPLEXITY.sub(" ", text.lower())
    for word, digit in MULTIPLIER_WORDS.items():
        stripped = re.sub(rf"\b{re.escape(word)}\b", digit, stripped)
    return set(NUMBER.findall(stripped))


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) > 2}


def _stem(word: str) -> str:
    return word[:-1] if len(word) > 4 and word.endswith("s") else word


def _qualifiers(text: str) -> set[str]:
    """Qualifier groups a sentence carries, matched on word boundaries only."""
    cleaned = re.sub(r"[^a-z0-9\- ]", " ", text.lower())
    low = " " + re.sub(r"\s+", " ", cleaned).strip() + " "
    return {name for name, forms in QUALIFIERS.items() if any(f" {f} " in low for f in forms)}


def _compounds(text: str) -> set[tuple[str, ...]]:
    """Hyphenated compounds as token tuples, so first-in-first-out is comparable."""
    return {tuple(part for part in token.split("-") if part)
            for token in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)+", text.lower())}


def _swapped_compound(claim: str, quote: str) -> tuple[str, str] | None:
    """A compound the claim states with exactly one token changed from the quote's.

    "first-in-first-out" against "last-in-first-out" is the same structure with one word
    swapped, which reverses the meaning without changing any other word. The second label
    set (round 47) found the checker accepting three such claims, so this is the narrow
    rule that catches the one shape it can catch without a model.
    """
    claim_parts = _compounds(claim)
    quote_parts = _compounds(quote)
    for a in claim_parts:
        for b in quote_parts:
            if len(a) == len(b) and len(a) >= 3:
                diffs = [(x, y) for x, y in zip(a, b) if x != y]
                if len(diffs) == 1:
                    return "-".join(a), "-".join(b)
    return None


def _terms(text: str) -> list[str]:
    """Domain terms in the order they appear, longest match first, no overlaps."""
    low = text.lower()
    found: list[tuple[int, int, str]] = []
    for term in sorted(DOMAIN_TERMS, key=len, reverse=True):
        for match in re.finditer(rf"\b{re.escape(term)}s?\b", low):
            if any(start <= match.start() < end for start, end, _ in found):
                continue
            found.append((match.start(), match.end(), term))
    return [term for _, _, term in sorted(found)]


def _nearest_term(text: str) -> str | None:
    terms = _terms(text)
    return terms[-1] if terms else None


# A claim that says "some" or "all" of something the quote says "no" or "not" about has flipped
# the quantifier, which reverses the meaning without adding a negation word.
POSITIVE_QUANTIFIERS = {"some", "always", "all", "every", "any", "each", "both", "always"}


def _quantifier_polarity(claim_text: str, quote: str) -> dict:
    """Where the claim's positive quantifier lands on a word the quote negates."""
    claim_words = re.findall(r"[a-z']+", claim_text.lower())
    quote_words = re.findall(r"[a-z']+", quote.lower())
    claim_pos = {w for w in claim_words} & POSITIVE_QUANTIFIERS
    if not claim_pos:
        return {"flip": False}
    # A claim that repeats its quote word for word cannot be a flip, whatever words it carries.
    # This was the one regression the first version of the rule caused: a self-quote containing
    # both "every" and "without" was rejected.
    if claim_words == quote_words:
        return {"flip": False}
    for index, word in enumerate(quote_words):
        if word not in NEGATORS:
            continue
        # The word the negator denies, within the next three words.
        denied = [w for w in quote_words[index + 1 : index + 4] if len(w) > 3 and w not in NEGATORS]
        for term in denied:
            stem = _stem(term)
            # The quantifier has to be about this term, not merely present in the sentence: a
            # claim whose "some" sits five words from the denied term is saying something else.
            near = any(
                _stem(w) == stem
                and any(q in POSITIVE_QUANTIFIERS and abs(qpos - position) <= 6
                        for qpos, q in enumerate(claim_words))
                for position, w in enumerate(claim_words)
            )
            if near:
                return {"flip": True, "claim": sorted(claim_pos)[0], "quote": word, "term": term}
    return {"flip": False}


# The data structures these notes are about. A claim that names a different member of this set
# than its quote does is talking about a different thing, which is the failure the wrong_entity
# probes encode: "when the linked list is full" against a quote about the array.
ENTITY_TERMS = [
    "binary search tree", "linked list", "hash table", "avl tree", "doubly linked list",
    "array", "stack", "queue", "tree", "heap", "graph", "list",
]


def _entities(text: str) -> set[str]:
    """Which of the note's entities a piece of text names, longest match winning."""
    low = " " + re.sub(r"[^a-z ]+", " ", text.lower()) + " "
    found: set[str] = set()
    for term in ENTITY_TERMS:  # longest first, so "linked list" is not also counted as "list"
        if f" {term} " in low:
            found.add(term)
            low = low.replace(f" {term} ", " " * len(term))
    return found


def _entity_swap(claim_text: str, quote: str) -> dict:
    """The entity the claim names that the quote does not, when the quote names another one.

    Restricted to a claim that otherwise restates the quote: the shared-word overlap has to be
    high, or a long claim about several structures would be rejected for mentioning one the
    quote happens not to.
    """
    claim_entities = _entities(claim_text)
    quote_entities = _entities(quote)
    introduced = claim_entities - quote_entities
    if not introduced or not quote_entities:
        return {"swap": False}
    claim_words = {_stem(w) for w in re.findall(r"[a-z]+", claim_text.lower())}
    quote_words = {_stem(w) for w in re.findall(r"[a-z]+", quote.lower())}
    union = claim_words | quote_words
    overlap = len(claim_words & quote_words) / len(union) if union else 0.0
    if overlap < 0.6:
        return {"swap": False, "overlap": round(overlap, 3)}
    return {"swap": True, "claim": sorted(introduced)[0], "quote": sorted(quote_entities)[0],
            "overlap": round(overlap, 3)}


# Words that carry a condition or a bound. A claim that drops one of these from its quote says
# more than the quote does, which is the failure the dropped_condition probes encode: the claim is
# the quote with a clause cut out, and the cut clause held the qualifier.
CONDITION_WORDS = {
    "at least", "at most", "no more than", "not more than", "twice", "every", "each", "some",
    "only", "if", "when", "unless", "provided", "requires", "required", "must", "may", "can",
    "exactly", "always", "never", "all", "any", "within", "up to", "minus",
}


def _dropped_condition(claim_text: str, quote: str) -> dict:
    """The claim is a truncation of the quote and the truncated part carried a qualifier.

    Deletion keeps word order, so a claim whose words are a subsequence of the quote's is a cut
    quote rather than a paraphrase. What was cut is recovered and checked for a condition word or a
    number: losing "at most twice log2 of n plus one" from a sentence about height turns a bound
    into an unsupported assertion.
    """
    claim_words = re.findall(r"[a-z0-9]+", claim_text.lower())
    quote_words = re.findall(r"[a-z0-9]+", quote.lower())
    # A claim that is exactly one sentence of a longer quote is not a truncation: the rest of the quote is
    # another sentence, not a qualifier cut out of this one. Without this, a line restating the first
    # sentence of a two-sentence quote was refused whenever the second sentence contained "if" or "when".
    for sentence in re.split(r"(?<=[.!?])\s+", quote):
        if re.findall(r"[a-z0-9]+", sentence.lower()) == claim_words:
            return {"truncation": False}
    if not claim_words or len(claim_words) >= len(quote_words):
        return {"truncation": False}
    positions: list[int] = []
    cursor = 0
    for word in claim_words:
        while cursor < len(quote_words) and quote_words[cursor] != word:
            cursor += 1
        if cursor == len(quote_words):
            return {"truncation": False}
        positions.append(cursor)
        cursor += 1
    removed: list[str] = []
    previous = -1
    for position in positions:
        removed.extend(quote_words[previous + 1 : position])
        previous = position
    removed.extend(quote_words[previous + 1 :])
    if not removed:
        return {"truncation": False}
    removed_text = " ".join(removed)
    # A cut that is an explanatory clause narrows the claim instead of broadening it: "The cost does
    # not grow with n" is fully supported by a quote that adds "because no scanning is required".
    # Dropping the reason leaves a smaller claim, which is what the earlier test that caught this
    # version of the rule was pinning.
    if removed[0] in {"because", "since", "so", "as", "which", "that", "whereby"}:
        return {"truncation": False, "removed": removed_text[:80]}
    qualifier = [w for w in CONDITION_WORDS if w in removed_text]
    digits = [w for w in removed if w.isdigit()]
    if qualifier or digits:
        return {"truncation": True, "removed": removed_text[:80],
                "qualifier": (qualifier or digits)[0]}
    return {"truncation": False, "removed": removed_text[:80]}


# Bound directions. A claim that says "at most x" where the quote says "at least x" has flipped the
# direction of the same bound, which reverses the statement without changing any word in common.
BOUND_UP = {"at most", "no more than", "not more than", "at maximum", "up to", "less than or equal"}
BOUND_DOWN = {"at least", "no less than", "not less than", "at minimum", "from", "greater than or equal"}
BOUND_STOP = {"and", "but", "so", "then", "while", "whereas", "or"}


def _bounds(text: str) -> list[tuple[str, str, str]]:
    """(direction, expression, phrase) for every bound the text states."""
    low = " " + text.lower() + " "
    out: list[tuple[str, str, str]] = []
    for phrase in sorted(BOUND_UP | BOUND_DOWN, key=len, reverse=True):
        start = 0
        while True:
            index = low.find(f" {phrase} ", start)
            if index == -1:
                break
            tail = low[index + len(phrase) + 2 :].split()
            words: list[str] = []
            for word in tail[:6]:
                if word in BOUND_STOP or word in BOUND_UP or word in BOUND_DOWN:
                    break
                words.append(word)
            direction = "up" if phrase in BOUND_UP else "down"
            out.append((direction, " ".join(words), phrase))
            start = index + 1
    return out


def _bound_flip(claim_text: str, quote: str) -> dict:
    """The claim bounds the same quantity as the quote, in the opposite direction."""
    claim_bounds = _bounds(claim_text)
    quote_bounds = _bounds(quote)
    for c_dir, c_expr, c_phrase in claim_bounds:
        if not c_expr:
            continue
        for q_dir, q_expr, q_phrase in quote_bounds:
            if q_expr and c_expr == q_expr and c_dir != q_dir:
                return {"flip": True, "claim": c_phrase, "quote": q_phrase, "term": c_expr}
    return {"flip": False}


# Markers that restrict when a statement holds. A claim carrying one that its quote does not have is
# narrower than its evidence: the quote does not say the fact holds under that condition (D90).
CONDITION_MARKERS = {"when", "if", "unless", "provided", "assuming", "only when", "but only",
                     "as long as", "given that", "except", "whereas", "only if"}


def _added_condition(claim_text: str, quote: str) -> dict:
    """A condition marker the claim carries and the quote does not, with the rest restated."""
    low_claim = claim_text.lower()
    low_quote = quote.lower()
    added = [m for m in CONDITION_MARKERS if m in low_claim and m not in low_quote]
    if not added:
        return {"added": False}
    claim_words = {_stem(w) for w in re.findall(r"[a-z]+", low_claim)}
    quote_words = {_stem(w) for w in re.findall(r"[a-z]+", low_quote)}
    # How much of the quote the claim restates, not how much of the pair they share. Jaccard was
    # wrong for short quotes: adding a twelve-word condition to an eight-word sentence halves the
    # union even though the claim restates the quote completely, so four real cases slipped through.
    overlap = len(claim_words & quote_words) / len(quote_words) if quote_words else 0.0
    # Without a guard this fires on any two texts that share a word, which would reject most of what
    # a writer produces.
    if overlap < 0.8:
        return {"added": False, "overlap": round(overlap, 3)}
    return {"added": True, "marker": sorted(added)[0], "overlap": round(overlap, 3)}


# A logarithm carries its base in the token: log2 and log3 are different functions, and a claim that
# changes the base states a different quantity while every word around it stays the same (D93).
LOG_BASE = re.compile(r"log\s*_?\{?([0-9]+)\}?")


def _log_base_swap(claim_text: str, quote: str) -> dict:
    """The claim names a logarithm base the quote does not, in a text that otherwise restates it."""
    claim_bases = set(LOG_BASE.findall(claim_text.lower()))
    quote_bases = set(LOG_BASE.findall(quote.lower()))
    if not claim_bases or not quote_bases or claim_bases == quote_bases:
        return {"swap": False}
    if claim_bases & quote_bases:
        # The claim keeps a base the quote has and adds one; that is a weaker claim, not a swap.
        return {"swap": False}
    claim_words = {_stem(w) for w in re.findall(r"[a-z]+", claim_text.lower())}
    quote_words = {_stem(w) for w in re.findall(r"[a-z]+", quote.lower())}
    overlap = len(claim_words & quote_words) / len(quote_words) if quote_words else 0.0
    if overlap < 0.8:
        return {"swap": False, "overlap": round(overlap, 3)}
    return {"swap": True, "claim": sorted(claim_bases)[0], "quote": sorted(quote_bases)[0],
            "overlap": round(overlap, 3)}


# Words that state a direction, an order or an extreme, with the word that states the opposite. A
# claim that swaps one for its opposite says the reverse of its quote while keeping every other word
# (D94). Counts are compared rather than presence, because a sentence can contain both ("smaller in
# the left subtree, larger in the right") and swapping one of the two is still a flip.
ANTONYM_PAIRS = [
    ("smaller", "larger"), ("grows", "shrinks"), ("increases", "decreases"), ("faster", "slower"),
    ("before", "after"), ("minimum", "maximum"), ("worst", "best"), ("fewer", "more"),
    ("greater", "less"), ("largest", "smallest"), ("first", "last"), ("cheaper", "costlier"),
    ("higher", "lower"), ("earlier", "later"),
]


def _antonym_flip(claim_text: str, quote: str) -> dict:
    """The claim's balance of a pair of opposites differs from the quote's."""
    low_claim = re.findall(r"[a-z]+", claim_text.lower())
    low_quote = re.findall(r"[a-z]+", quote.lower())
    claim_words = {_stem(w) for w in low_claim}
    quote_words = {_stem(w) for w in low_quote}
    overlap = len(claim_words & quote_words) / len(quote_words) if quote_words else 0.0
    if overlap < 0.8:
        return {"flip": False, "overlap": round(overlap, 3)}
    for positive, negative in ANTONYM_PAIRS:
        c_pos, c_neg = low_claim.count(positive), low_claim.count(negative)
        q_pos, q_neg = low_quote.count(positive), low_quote.count(negative)
        if (c_pos or c_neg) and (q_pos or q_neg) and (c_pos - c_neg) != (q_pos - q_neg):
            return {"flip": True, "pair": f"{positive}/{negative}",
                    "claim": f"{c_pos}/{c_neg}", "quote": f"{q_pos}/{q_neg}",
                    "overlap": round(overlap, 3)}
    return {"flip": False, "overlap": round(overlap, 3)}


# Connectives that give opposite accounts of the same two clauses: one says the second clause happens
# because of the first, the other says it happens in spite of it (D95). A claim that swaps one for the
# other reverses the explanation while keeping every word.
CONNECTIVE_PAIRS = [("because", "despite"), ("because", "although"), ("since", "despite"),
                    ("so that", "although"), ("therefore", "nevertheless")]


def _connective_flip(claim_text: str, quote: str) -> dict:
    """The claim uses a connective that reverses the quote's account of cause."""
    low_claim = claim_text.lower()
    low_quote = quote.lower()
    claim_words = {_stem(w) for w in re.findall(r"[a-z]+", low_claim)}
    quote_words = {_stem(w) for w in re.findall(r"[a-z]+", low_quote)}
    overlap = len(claim_words & quote_words) / len(quote_words) if quote_words else 0.0
    if overlap < 0.8:
        return {"flip": False, "overlap": round(overlap, 3)}
    for causal, contrastive in CONNECTIVE_PAIRS:
        if causal in low_quote and contrastive in low_claim and causal not in low_claim:
            return {"flip": True, "quote": causal, "claim": contrastive, "overlap": round(overlap, 3)}
        if contrastive in low_quote and causal in low_claim and contrastive not in low_claim:
            return {"flip": True, "quote": contrastive, "claim": causal, "overlap": round(overlap, 3)}
    return {"flip": False, "overlap": round(overlap, 3)}


# Mutually exclusive names for the same job: the three traversals, the two search orders, the sort
# algorithms. A claim that swaps one for another states a different procedure with every other word
# identical (D96). Counts are compared per member, because a sentence can name two of them and swap
# one: "pre-order visits the node first and post-order visits it last" became "post-order ... and
# post-order", which is a substitution even though no new name appears.
ALGORITHM_GROUPS = [
    ("in-order", "pre-order", "post-order"),
    ("depth-first", "breadth-first"),
    ("mergesort", "quicksort"),
    ("insertion sort", "selection sort"),
    ("binary search", "linear search"),
    # The two sides of one structure are the same kind of substitution (D97): "every key in the left
    # subtree is smaller" with the sides exchanged says something the quote does not.
    ("left subtree", "right subtree"),
    ("left child", "right child"),
    ("head", "tail"),
    ("parent", "child"),
    ("root", "leaf"),
]


def _algorithm_swap(claim_text: str, quote: str) -> dict:
    """One member of a group gained occurrences in the claim while another lost them."""
    low_claim = claim_text.lower()
    low_quote = quote.lower()
    claim_words = {_stem(w) for w in re.findall(r"[a-z]+", low_claim)}
    quote_words = {_stem(w) for w in re.findall(r"[a-z]+", low_quote)}
    overlap = len(claim_words & quote_words) / len(quote_words) if quote_words else 0.0
    if overlap < 0.8:
        return {"swap": False, "overlap": round(overlap, 3)}
    for group in ALGORITHM_GROUPS:
        counts_claim = {name: low_claim.count(name) for name in group}
        counts_quote = {name: low_quote.count(name) for name in group}
        if not any(counts_quote.values()):
            continue
        gained = [n for n in group if counts_claim[n] > counts_quote[n]]
        lost = [n for n in group if counts_claim[n] < counts_quote[n]]
        if gained and lost:
            return {"swap": True, "gained": gained[0], "lost": lost[0],
                    "overlap": round(overlap, 3)}
    return {"swap": False, "overlap": round(overlap, 3)}


def verify_claim(claim: Claim, span: PageSpan | None, allowlist: set[str]) -> Verdict:
    checks: dict = {}

    # -- hard gate ---------------------------------------------------------
    if claim.span_id not in allowlist:
        return Verdict(claim.claim_id, "unsupported_source", "span id is not in the evidence allowlist", checks)
    if span is None:
        return Verdict(claim.claim_id, "unsupported_source", "span not found in the document store", checks)
    if not claim.quote or claim.quote not in span.text:
        checks["quote_in_span"] = False
        return Verdict(claim.claim_id, "unsupported_source", "quote does not appear character for character in the cited span", checks)
    checks["quote_in_span"] = True
    checks["span_id_valid"] = True

    claim_text, quote = claim.text, claim.quote
    checks["claim_complexity"] = sorted(_norm_complexity(claim_text))
    checks["quote_complexity"] = sorted(_norm_complexity(quote))

    # -- quantities --------------------------------------------------------
    claim_cx, quote_cx = _norm_complexity(claim_text), _norm_complexity(quote)
    if claim_cx and claim_cx != quote_cx:
        if not claim_cx <= quote_cx:
            return Verdict(claim.claim_id, "contradicted",
                           f"claim states {', '.join(sorted(claim_cx))} but the quote states {', '.join(sorted(quote_cx)) or 'no bound'}", checks)

    claim_nums, quote_nums = _numbers(claim_text), _numbers(quote)
    checks["claim_numbers"] = sorted(claim_nums)
    if claim_nums and not claim_nums <= quote_nums:
        return Verdict(claim.claim_id, "contradicted",
                       f"claim states {', '.join(sorted(claim_nums - quote_nums))} which the quote does not", checks)

    low_quote = f" {quote.lower()} "
    low_claim = f" {claim_text.lower()} "
    claim_universal = any(u in low_claim for u in UNIVERSALS)

    # -- quantifier polarity ----------------------------------------------
    # The mirror of the negation check above, for the case the probe set kept catching: the
    # quote denies a property ("no scanning is required", "need not be contiguous") and the
    # claim asserts some of it ("some scanning is required", "need always be contiguous").
    # Neither side carries a claim-side negator, so the check above cannot see it. It is
    # restricted to the claim's own quantifier meeting the word the quote negates, because a
    # loose version of this rejected correct lines in an earlier round.
    polarity = _quantifier_polarity(claim_text, quote)
    checks["quantifier_polarity"] = polarity
    if polarity.get("flip"):
        return Verdict(claim.claim_id, "contradicted",
                       f"claim asserts '{polarity['claim']}' where the quote says "
                       f"'{polarity['quote']}' about '{polarity['term']}'", checks)

    # -- algorithm substitution ----------------------------------------------
    algorithm = _algorithm_swap(claim_text, quote)
    checks["algorithm_swap"] = algorithm
    if algorithm.get("swap"):
        return Verdict(claim.claim_id, "contradicted",
                       f"claim substitutes '{algorithm['gained']}' for '{algorithm['lost']}'", checks)

    # -- causal connective ---------------------------------------------------
    connective = _connective_flip(claim_text, quote)
    checks["connective_flip"] = connective
    if connective.get("flip"):
        return Verdict(claim.claim_id, "contradicted",
                       f"claim says '{connective['claim']}' where the quote says "
                       f"'{connective['quote']}'", checks)

    # -- antonyms -----------------------------------------------------------
    # "calls itself on a larger input" against a quote saying smaller: every word shared, meaning
    # reversed. The balance of a pair of opposites has to differ, which also catches a sentence that
    # contains both and swapped only one.
    antonym = _antonym_flip(claim_text, quote)
    checks["antonym_flip"] = antonym
    if antonym.get("flip"):
        return Verdict(claim.claim_id, "contradicted",
                       f"claim reverses '{antonym['pair']}' (claim {antonym['claim']}, "
                       f"quote {antonym['quote']})", checks)

    # -- logarithm base -----------------------------------------------------
    log_swap = _log_base_swap(claim_text, quote)
    checks["log_base"] = log_swap
    if log_swap.get("swap"):
        return Verdict(claim.claim_id, "contradicted",
                       f"claim uses log base {log_swap['claim']} where the quote uses "
                       f"base {log_swap['quote']}", checks)

    # -- entity swap --------------------------------------------------------
    # A claim about the linked list where the quote is about the array is not a paraphrase.
    entity = _entity_swap(claim_text, quote)
    checks["entity_swap"] = entity
    if entity.get("swap"):
        return Verdict(claim.claim_id, "contradicted",
                       f"claim names '{entity['claim']}' where the quote names "
                       f"'{entity['quote']}'", checks)

    # -- bound direction -----------------------------------------------------
    # "at most floor(log2 n)" against a quote that says "at least floor(log2 n)": the same quantity,
    # bounded the other way. A claim that merely repeats one of two bounds is left alone, because
    # that narrows the statement rather than reversing it.
    bound = _bound_flip(claim_text, quote)
    checks["bound_direction"] = bound
    if bound.get("flip"):
        return Verdict(claim.claim_id, "contradicted",
                       f"claim says '{bound['claim']}' where the quote says '{bound['quote']}' "
                       f"about '{bound['term']}'", checks)

    # -- direct contradictions --------------------------------------------
    for a_forms, b_forms in CONTRADICTIONS:
        if any(f in low_claim for f in a_forms) and any(f in low_quote for f in b_forms):
            return Verdict(claim.claim_id, "contradicted",
                           f"claim says '{a_forms[0]}' while the quote says '{b_forms[0]}'", checks)

    # -- negation ----------------------------------------------------------
    # Only a negative the claim asserts and the quote does not is a problem. A
    # quote phrased with "does not grow" supports a positive claim; treating
    # every negation mismatch as a flip would reject correct lines.
    claim_neg = {w for w in re.findall(r"[a-z']+", claim_text.lower())} & NEGATORS
    quote_neg = {w for w in re.findall(r"[a-z']+", quote.lower())} & NEGATORS
    checks["negation"] = {"claim": sorted(claim_neg), "quote": sorted(quote_neg)}
    if claim_neg and not quote_neg:
        return Verdict(claim.claim_id, "contradicted", "claim asserts a negative the quote does not state", checks)
    # A claim that asserts a guarantee the quote denies is a contradiction, but only
    # when the claim actually adds the guarantee: if the quote carries the same
    # universal, the claim is repeating it, not strengthening it. Before this, a claim
    # that was character-for-character its own quote was rejected 3 times in 22.
    quote_universal = any(u in low_quote for u in UNIVERSALS)
    if (claim_universal and not quote_universal
            and ("not guaranteed" in low_quote or "not always" in low_quote or "not in every" in low_quote)):
        return Verdict(claim.claim_id, "contradicted",
                       "claim states a guarantee that the quote explicitly denies", checks)

    # -- qualifiers the source states --------------------------------------
    # A narrower claim ("in the worst case") is still supported by a quote that
    # covers more. Only a claim with no qualifier at all when the quote has one
    # is over-broad.
    quote_q = _qualifiers(quote)
    claim_q = _qualifiers(claim_text)
    checks["qualifiers"] = {"quote": sorted(quote_q), "claim": sorted(claim_q)}
    if quote_q and not claim_q:
        return Verdict(claim.claim_id, "insufficient",
                       f"the quote qualifies this with {', '.join(sorted(quote_q))} and the claim states it without qualification", checks)
    # A qualifier the claim adds that the quote does not carry is a different
    # claim: "in the best case" is not "in the worst case" (D49).
    invented = claim_q - quote_q
    if invented:
        return Verdict(claim.claim_id, "contradicted",
                       f"the claim qualifies this as {', '.join(sorted(invented))} which the quote does not", checks)

    # -- conditions the source states --------------------------------------
    quote_has_condition = any(c in low_quote for c in CONDITIONS)
    claim_has_condition = any(c in low_claim for c in CONDITIONS)
    implementation_only = any(t in low_quote for t in IMPLEMENTATION_TERMS)
    checks["conditions"] = {"quote_conditional": quote_has_condition, "claim_conditional": claim_has_condition,
                            "claim_universal": claim_universal, "condition_is_implementation_choice": implementation_only}
    # A claim that is exactly one sentence of a longer quote has not dropped a condition: the condition
    # lives in another sentence, which the claim never set out to state (D104).
    claim_is_a_quote_sentence = any(
        re.findall(r"[a-z0-9]+", sentence.lower()) == re.findall(r"[a-z0-9]+", claim_text.lower())
        for sentence in re.split(r"(?<=[.!?])\s+", quote)
    )
    if quote_has_condition and not claim_has_condition and not implementation_only and not claim_is_a_quote_sentence:
        # Name the condition: a reason that says only "drops the condition" cannot be
        # acted on by a reader or handed to a repair attempt.
        dropped = sorted({c.strip() for c in CONDITIONS if c in low_quote})
        return Verdict(claim.claim_id, "insufficient",
                       f"the quote is conditional on {', '.join(dropped)} and the claim drops the condition",
                       checks)

    # -- an entity the quote does not mention -------------------------------
    # The probe set (round 49) found the checker accepting 24 of 30 claims that swap one
    # data structure for another: every word matches except the subject, so nothing in
    # the word-level checks notices. A claim that names a term the quote never mentions,
    # while the quote names a different term of the same kind, is stating another thing.
    claim_terms_entities = [t for t in _terms(claim_text)]
    quote_terms_entities = set(_terms(quote))
    # The first term each line names is the one the sentence is about. When those differ
    # and neither contains the other, the claim has changed the subject even if it also
    # mentions the quote's term somewhere later: "when the linked list is full, the array
    # is reallocated" is about a linked list, and its quote is about an array.
    if claim_terms_entities and quote_terms_entities:
        first_claim = claim_terms_entities[0]
        first_quote = _terms(quote)[0]
        if (first_claim != first_quote
                and first_claim not in quote_terms_entities
                and first_quote not in claim_terms_entities
                and first_claim not in first_quote and first_quote not in first_claim):
            return Verdict(claim.claim_id, "contradicted",
                           f"the claim is about {first_claim} where the quote is about {first_quote}",
                           checks)
    for term in claim_terms_entities:
        if term in quote_terms_entities:
            continue
        # A narrower claim ("a binary search tree is a binary tree") is not a swap: the
        # quote's term contains the claim's, so the claim is speaking about it.
        if any(term in other or other in term for other in quote_terms_entities):
            continue
        # A claim that mentions the quote's own subject is adding a narrower one, not
        # swapping: "the nodes of a singly linked list need not be contiguous" against
        # "the nodes need not be contiguous" is supported, and an earlier version of this
        # check rejected it (v3-03).
        if any(other in claim_terms_entities for other in quote_terms_entities):
            continue
        if quote_terms_entities:
            other = sorted(quote_terms_entities)[0]
            return Verdict(claim.claim_id, "contradicted",
                           f"the claim names {term} where the quote names {other}", checks)

    # -- the positive of a prohibition -------------------------------------
    # The mirror of the negation check above: a quote that forbids something and a claim
    # that states it positively is a reversal. It only fires when the claim reuses the
    # words the quote negates, so a quote saying "does not grow with n" still supports a
    # claim about constant cost.
    if quote_neg and not claim_neg:
        negated: set[str] = set()
        words = re.findall(r"[a-z0-9]+", quote.lower())
        for index, word in enumerate(words):
            if word in NEGATORS:
                negated.update(w for w in words[index + 1 : index + 7] if len(w) > 3)
        claim_words = set(re.findall(r"[a-z0-9]+", claim_text.lower()))
        shared = negated & claim_words
        if len(shared) >= 2:
            return Verdict(claim.claim_id, "contradicted",
                           f"the quote denies {', '.join(sorted(shared))} and the claim states it",
                           checks)

    # -- a compound with one word swapped ----------------------------------
    swapped = _swapped_compound(claim_text, quote)
    if swapped is not None:
        return Verdict(claim.claim_id, "contradicted",
                       f"the claim states {swapped[0]} where the quote states {swapped[1]}", checks)

    # -- relationships -----------------------------------------------------
    # Everything above asks whether the right words are present. These three ask
    # whether they are arranged the same way, which is the failure D47 measured:
    # 17 of 22 claims that kept every word and reversed the meaning were accepted.
    claim_terms = _terms(claim_text)
    quote_terms = _terms(quote)

    # A bound must sit next to the same subject in both.
    claim_bounds = list(COMPLEXITY.finditer(claim_text))
    for index, bound in enumerate(claim_bounds):
        claim_subject = _nearest_term(claim_text[:bound.start()])
        if claim_subject is None:
            continue
        # Match the same occurrence of the bound, not the first one: a quote can carry
        # "O(n)" twice, and comparing the claim's second to the quote's first invents a
        # contradiction. The ordinal is the count of earlier matches of the same text.
        ordinal = sum(1 for earlier in claim_bounds[:index] if earlier.group(0) == bound.group(0))
        occurrences = [m.start() for m in COMPLEXITY.finditer(quote) if m.group(0) == bound.group(0)]
        quote_subject = None
        if occurrences:
            position = occurrences[min(ordinal, len(occurrences) - 1)]
            quote_subject = _nearest_term(quote[:position])
        if quote_subject is not None and quote_subject != claim_subject:
            return Verdict(claim.claim_id, "contradicted",
                           f"the claim attaches {bound.group(0)} to {claim_subject} while the quote attaches it to {quote_subject}",
                           checks)

    # Two subjects mentioned in both must keep their relative order.
    shared = [t for t in dict.fromkeys(claim_terms) if t in quote_terms]
    if len(shared) >= 2:
        claim_order = [t for t in dict.fromkeys(claim_terms) if t in shared][:2]
        quote_order = [t for t in dict.fromkeys(quote_terms) if t in shared][:2]
        if len(claim_order) == 2 and len(quote_order) == 2 and claim_order != quote_order:
            return Verdict(claim.claim_id, "contradicted",
                           f"the claim mentions {claim_order[0]} before {claim_order[1]}, the quote the other way round",
                           checks)

    # A bound may not change direction: "at most" is not "at least".
    claim_lower = any(w in low_claim for w in LOWER_WORDS)
    claim_upper = any(w in low_claim for w in UPPER_WORDS)
    quote_lower = any(w in low_quote for w in LOWER_WORDS)
    quote_upper = any(w in low_quote for w in UPPER_WORDS)
    if claim_lower and quote_upper and not quote_lower:
        return Verdict(claim.claim_id, "contradicted",
                       "the claim states a lower bound where the quote states an upper bound", checks)
    if claim_upper and quote_lower and not quote_upper:
        return Verdict(claim.claim_id, "contradicted",
                       "the claim states an upper bound where the quote states a lower bound", checks)

    # A hedge in the source may not become a universal in the claim.
    low_quote_pad = f" {quote.lower()} "
    if claim_universal and not any(u in low_quote_pad for u in UNIVERSALS) \
            and any(h in low_quote_pad for h in QUOTE_HEDGES):
        return Verdict(claim.claim_id, "contradicted",
                       "the claim states a universal where the quote hedges", checks)

    # -- dropped condition ---------------------------------------------------
    # A claim that is its quote with the qualifier cut out asserts more than the quote states.
    dropped = _dropped_condition(claim_text, quote)
    checks["dropped_condition"] = dropped
    if dropped.get("truncation"):
        return Verdict(claim.claim_id, "insufficient",
                       f"claim drops '{dropped['removed']}' from the quote, including "
                       f"'{dropped['qualifier']}'", checks)

    # -- a condition the quote does not have --------------------------------
    # Runs last: a prohibition or a stated condition is a more specific finding than "this claim says
    # more than the quote did".
    added = _added_condition(claim_text, quote)
    checks["added_condition"] = added
    if added.get("added"):
        return Verdict(claim.claim_id, "insufficient",
                       f"claim adds the condition '{added['marker']}' that the quote does not state", checks)

    # -- coverage ----------------------------------------------------------
    claim_words = {_stem(w) for w in _words(claim_text)}
    quote_words = {_stem(w) for w in _words(quote)}
    if claim_words:
        missing = claim_words - quote_words
        coverage = 1.0 - len(missing) / len(claim_words)
        checks["coverage"] = round(coverage, 2)
        checks["missing_terms"] = sorted(missing)
        if coverage < 0.25:
            return Verdict(claim.claim_id, "insufficient",
                           f"claim introduces terms the quote does not support ({', '.join(sorted(missing))})", checks)

    return Verdict(claim.claim_id, "supported", "quote supports the claim on every check", checks)


def repair_with_quote(claim: Claim) -> Claim:
    """The one allowed repair: fall back to the quote itself."""
    return Claim(claim_id=claim.claim_id, block_id=claim.block_id, text=claim.quote,
                 span_id=claim.span_id, quote=claim.quote, kind=claim.kind)


def repair_with_text(claim: Claim, text: str) -> Claim:
    """A candidate replacement line, still tied to the same quote and span.

    The quote does not change: a repair may reword the line but it may not point at
    different evidence, so the citation the reader sees stays the one the writer
    chose.
    """
    return Claim(claim_id=claim.claim_id, block_id=claim.block_id, text=text.strip(),
                 span_id=claim.span_id, quote=claim.quote, kind=claim.kind)


def verify_blocks(blocks: list[DraftBlock], store, allowlist: set[str], trace=None,
                  repair_fn=None, repair_attempts: int = 1
                  ) -> tuple[list[DraftBlock], list[Verdict], list[dict], list[dict]]:
    """Verify every claim, repair once, withhold what still fails.

    Returns the kept blocks, the final verdicts, the withheld lines, and the
    repairs. Repairs are returned separately because a repair that hides the
    first-pass failure would make a writer look faithful when it was not.

    repair_fn, when given, is called as repair_fn(claim, span, verdict) and may
    return a replacement line for the model to try before the exact quote is used.
    Each repair records which of the two produced the kept line, so a run cannot
    report a model repair it did not make. repair_attempts above one re-asks with the
    verdict from the failed attempt, so the second ask carries the new reason.
    """
    verdicts: list[Verdict] = []
    withheld: list[dict] = []
    repaired_lines: list[dict] = []
    kept_blocks: list[DraftBlock] = []

    for block in blocks:
        if not block.claims:
            kept_blocks.append(block)
            continue
        kept_claims = []
        for claim in block.claims:
            span = store.get_span(claim.span_id)
            verdict = verify_claim(claim, span, allowlist)
            if verdict.verdict != "supported":
                if trace is not None:
                    trace.decide("verifier", "line_rejected", {"claim_id": claim.claim_id, "verdict": verdict.verdict,
                                                               "reason": verdict.reason})
                repaired, method = None, "quote"
                first_verdict = verdict
                if repair_fn is not None:
                    told = verdict
                    for _ in range(max(1, repair_attempts)):
                        candidate = repair_fn(claim, span, told)
                        if not candidate:
                            break
                        attempt = repair_with_text(claim, candidate)
                        attempt_verdict = verify_claim(attempt, span, allowlist)
                        if attempt_verdict.verdict == "supported":
                            repaired, method = attempt, "model"
                            break
                        told = attempt_verdict
                if repaired is None:
                    repaired = repair_with_quote(claim)
                recheck = verify_claim(repaired, span, allowlist)
                if recheck.verdict == "supported":
                    repaired_lines.append({"claim_id": claim.claim_id, "first_pass_verdict": first_verdict.verdict,
                                           "first_pass_reason": first_verdict.reason, "original_text": claim.text,
                                           "method": method})
                    claim.text = repaired.text
                    block.text = repaired.text
                    verdict = Verdict(claim.claim_id, "supported",
                                      "repaired by the writer with the failure reason" if method == "model"
                                      else "repaired by falling back to the exact quote", recheck.checks)
                    if trace is not None:
                        trace.decide("verifier", "line_repaired", {"claim_id": claim.claim_id})
                else:
                    withheld.append({"claim_id": claim.claim_id, "text": claim.text, "span_id": claim.span_id,
                                     "verdict": verdict.verdict, "reason": verdict.reason})
                    verdicts.append(verdict)
                    continue
            verdicts.append(verdict)
            kept_claims.append(claim)
        if kept_claims:
            block.claims = kept_claims
            kept_blocks.append(block)

    if trace is not None:
        supported = sum(1 for v in verdicts if v.verdict == "supported")
        trace.decide("verifier", "section_verified", {"claims": len(verdicts), "supported": supported,
                                                      "withheld": len(withheld)})
    return kept_blocks, verdicts, withheld, repaired_lines
