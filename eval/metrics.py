"""Small, boring, checkable metrics.

Every function returns the denominator it used, because a rate without a
denominator is how a five-case sample becomes a headline.
"""
from __future__ import annotations


def edit_distance(a: list, b: list) -> int:
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def cer(hyp: str, ref: str) -> float:
    if not ref:
        return 0.0 if not hyp else 1.0
    return edit_distance(list(hyp), list(ref)) / len(ref)


def wer(hyp: str, ref: str) -> float:
    h, r = hyp.split(), ref.split()
    if not r:
        return 0.0 if not h else 1.0
    return edit_distance(h, r) / len(r)


def rate(numerator: int, denominator: int) -> dict:
    return {"n": numerator, "d": denominator, "value": round(numerator / denominator, 3) if denominator else None}


def precision_recall(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    return {"tp": tp, "fp": fp, "fn": fn, "precision": round(p, 3) if p is not None else None,
            "recall": round(r, 3) if r is not None else None}


def recall_at_k(retrieved_pages: list[int], gold_pages: list[int], k: int) -> dict:
    top = retrieved_pages[:k]
    hit = bool(set(top) & set(gold_pages))
    all_hit = set(gold_pages) <= set(top)
    return {"hit": hit, "all_hit": all_hit, "top": top, "gold": gold_pages}


def band_agreement(predicted: dict[str, str], labels: dict[str, str]) -> dict:
    """Exact agreement, plus the weighted version that punishes a two-step miss."""
    order = {"brief": 0, "standard": 1, "deep": 2}
    exact = 0
    weighted = 0.0
    scored = 0
    per_label = {}
    for topic, label in labels.items():
        if label not in order:
            continue
        pred = predicted.get(topic, "standard")
        scored += 1
        same = pred == label
        exact += int(same)
        gap = abs(order.get(pred, 1) - order[label])
        weighted += 1.0 if gap == 0 else (0.5 if gap == 1 else 0.0)
        per_label[topic] = {"predicted": pred, "label": label, "exact": same}
    return {
        "scored": scored,
        "exact": exact,
        "exact_rate": round(exact / scored, 3) if scored else None,
        "weighted": round(weighted / scored, 3) if scored else None,
        "per_label": per_label,
    }


def f1_from_counts(tp: int, fp: int, fn: int) -> float | None:
    p, r = (tp / (tp + fp) if tp + fp else 0.0), (tp / (tp + fn) if tp + fn else 0.0)
    return round(2 * p * r / (p + r), 3) if p + r else None
