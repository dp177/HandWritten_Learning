"""Retrieval in three modes, under one budget.

dense       cosine over the span matrix
hybrid      dense plus SQLite FTS5, fused by reciprocal rank
graph       hybrid plus confirmed graph neighbours of the top sections

Every mode uses the same top-k, the same evidence token cap and the same
syllabus scoping, because a comparison where the graph gets more room is not a
comparison. Graph evidence may take at most two of the six slots; if it cannot
win a slot honestly it does not appear.
"""
from __future__ import annotations

from .config import EVIDENCE_TOKEN_CAP, GRAPH_SLOT_RESERVE, TOP_K
from .graph import neighbours
from .models import PageSpan
from .storage import Store

RRF_K = 60


def dense(store: Store, index, query: str, top_k: int = TOP_K, sections: list[str] | None = None) -> list[tuple[str, float]]:
    allowed = None
    if sections:
        allowed = {s.span_id for s in store.all_spans() if s.section_id in sections}
        if not allowed:
            return []
    return index.search(query, top_k, allowed)


def keyword(store: Store, query: str, top_k: int = TOP_K, sections: list[str] | None = None) -> list[tuple[str, float]]:
    return store.fts_search(query, top_k, sections)


def fuse(rankings: list[list[tuple[str, float]]], top_k: int = TOP_K) -> list[tuple[str, float]]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, (span_id, _) in enumerate(ranking):
            scores[span_id] = scores.get(span_id, 0.0) + 1.0 / (RRF_K + rank + 1)
    return sorted(scores.items(), key=lambda kv: -kv[1])[:top_k]


def hybrid(store: Store, index, query: str, top_k: int = TOP_K, sections: list[str] | None = None) -> list[tuple[str, float]]:
    return fuse([dense(store, index, query, top_k, sections), keyword(store, query, top_k, sections)], top_k)


def _fit_cap(spans: list[PageSpan], cap: int) -> list[PageSpan]:
    out: list[PageSpan] = []
    used = 0
    for s in spans:
        if used + s.token_estimate > cap and out:
            continue
        out.append(s)
        used += s.token_estimate
    return out


def graph_expand(
    store: Store,
    index,
    query: str,
    seeds: list[tuple[str, float]],
    top_k: int = TOP_K,
    sections: list[str] | None = None,
    reserve: int = GRAPH_SLOT_RESERVE,
) -> tuple[list[tuple[str, float]], list[dict]]:
    """Add confirmed neighbours of the top sections, within the reserved slots."""
    chosen = [sid for sid, _ in seeds]
    if not chosen:
        return seeds, []
    added: list[tuple[str, float]] = []
    trail: list[dict] = []
    seen_sections = {store.get_span(sid).section_id for sid in chosen if store.get_span(sid)}
    for seed_id in chosen[:3]:
        seed = store.get_span(seed_id)
        if seed is None:
            continue
        for nb in neighbours(store, seed.section_id):
            if nb["section_id"] in seen_sections:
                continue
            if sections and nb["section_id"] not in sections:
                continue
            cand = dense(store, index, query, 3, [nb["section_id"]])
            trail_note = {"via": seed.section_id, "to": nb["section_id"], "kind": nb["kind"], "hop": nb["hop"]}
            if not cand:
                continue
            span_id, score = cand[0]
            if span_id in chosen or any(span_id == a for a, _ in added):
                continue
            added.append((span_id, score))
            trail.append({"via": seed.section_id, "to": nb["section_id"], "kind": nb["kind"], "hop": nb["hop"], "span_id": span_id})
            seen_sections.add(nb["section_id"])
            if len(added) >= reserve:
                return fuse([seeds, added], top_k), trail
    if not added:
        return seeds, []
    return fuse([seeds, added], top_k), trail


def retrieve(
    store: Store,
    index,
    query: str,
    mode: str = "hybrid",
    top_k: int = TOP_K,
    sections: list[str] | None = None,
) -> dict:
    """One call for all three modes, returning spans, provenance and the trail."""
    if mode == "dense":
        ranked = dense(store, index, query, top_k, sections)
        trail: list[dict] = []
    elif mode == "hybrid":
        ranked = hybrid(store, index, query, top_k, sections)
        trail = []
    elif mode == "graph":
        base = hybrid(store, index, query, top_k, sections)
        ranked, trail = graph_expand(store, index, query, base, top_k, sections)
    else:
        raise ValueError(f"unknown retrieval mode: {mode}")

    spans = [store.get_span(sid) for sid, _ in ranked]
    spans = [s for s in spans if s is not None]
    kept = _fit_cap(spans, EVIDENCE_TOKEN_CAP)
    provenance = {}
    for sid, _ in ranked:
        provenance[sid] = "graph" if any(t["span_id"] == sid for t in trail) else mode
    return {
        "mode": mode,
        "spans": kept,
        "dropped_for_budget": len(spans) - len(kept),
        "tokens": sum(s.token_estimate for s in kept),
        "provenance": provenance,
        "graph_trail": trail,
        "rejected_alternatives": [
            {"section_id": s.section_id, "span_id": s.span_id} for s in spans if s not in kept
        ],
    }
