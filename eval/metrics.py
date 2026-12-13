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


def _ranks(values: list[float]) -> list[float]:
    """Average ranks, so ties do not tilt the correlation."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        shared = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = shared
        i = j + 1
    return ranks


def spearman(xs: list[float], ys: list[float]) -> float | None:
    """Rank correlation, so a mostly-right ordering is not scored as a total miss."""
    if len(xs) < 2 or len(xs) != len(ys):
        return None
    rx, ry = _ranks(xs), _ranks(ys)
    n = len(rx)
    mx, my = sum(rx) / n, sum(ry) / n
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return round(num / den, 3) if den else None


def band_agreement(predicted: dict[str, str], labels: dict[str, str]) -> dict:
    """Exact agreement, the weighted version that punishes a two-step miss, MAE and rank order.

    Exact agreement alone hides a predictor that is off by one band everywhere,
    which is a different failure from one that is wrong in both directions. The
    four numbers together say which one happened.
    """
    order = {"brief": 0, "standard": 1, "deep": 2}
    exact = 0
    weighted = 0.0
    scored = 0
    per_label = {}
    gaps: list[float] = []
    for topic, label in labels.items():
        if label not in order:
            continue
        pred = predicted.get(topic, "standard")
        scored += 1
        same = pred == label
        exact += int(same)
        gap = abs(order.get(pred, 1) - order[label])
        gaps.append(float(gap))
        weighted += 1.0 if gap == 0 else (0.5 if gap == 1 else 0.0)
        per_label[topic] = {"predicted": pred, "label": label, "exact": same, "band_gap": gap}
    truth = [order[labels[t]] for t in per_label]
    guess = [order[per_label[t]["predicted"]] for t in per_label]
    return {
        "scored": scored,
        "exact": exact,
        "exact_rate": round(exact / scored, 3) if scored else None,
        "weighted": round(weighted / scored, 3) if scored else None,
        "mean_absolute_band_error": round(sum(gaps) / len(gaps), 3) if gaps else None,
        "spearman": spearman([float(v) for v in truth], [float(v) for v in guess]),
        "per_label": per_label,
    }


def f1_from_counts(tp: int, fp: int, fn: int) -> float | None:
    p, r = (tp / (tp + fp) if tp + fp else 0.0), (tp / (tp + fn) if tp + fn else 0.0)
    return round(2 * p * r / (p + r), 3) if p + r else None


def score_vs_bands(scores: dict[str, float], labels: dict[str, str]) -> dict:
    """Does the continuous score order the labels the way the bands do?

    Bands are three cuts through an ordering, so when there are twelve labels the
    ordering is the part with signal in it. This reports the rank correlation
    between the score and the label band, plus the mean score and percentile per
    label band, so a reader can see whether "brief" labels really do score lower.
    """
    order = {"brief": 0, "standard": 1, "deep": 2}
    paired = [(t, scores[t], order[b]) for t, b in labels.items() if t in scores and b in order]
    if not paired:
        return {"scored": 0}
    rho = spearman([s for _, s, _ in paired], [float(b) for _, _, b in paired])
    by_band: dict[str, list[float]] = {}
    for _, score, band in paired:
        by_band.setdefault(["brief", "standard", "deep"][band], []).append(score)
    return {
        "scored": len(paired),
        "spearman_score_vs_band": rho,
        "mean_score_by_label_band": {b: round(sum(v) / len(v), 3) for b, v in sorted(by_band.items())},
        "labels_per_band": {b: len(v) for b, v in sorted(by_band.items())},
    }
