"""The review screen's data: one run, every line, its citation, and the human's mark.

A generated line is only useful if a person can check it and correct it. The
screen shows the line, the exact sentence it was built from, the page that
sentence is on, and two actions: keep it as it is, or edit it and say it was
wrong. An edit never detaches the citation: the claim id, the span id and the
quote stay with the line, so a corrected line still points at the page it came
from and the diff between what the writer said and what the person wrote is on
the record.

Nothing here writes a claim or a quote. It records a verdict and, at most, a
replacement text next to the original.
"""
from __future__ import annotations

import json

from .storage import Store


def review_payload(store: Store, run_id: str) -> dict:
    """Everything the screen needs for one run, in reading order."""
    claims = store.claims_for_run(run_id)
    if not claims:
        return {"run_id": run_id, "found": False, "lines": [], "counts": {}}

    edits = store.review_edits([c["claim_id"] for c in claims])
    lines: list[dict] = []
    for claim in claims:
        span = store.span(claim["span_id"])
        block_type = claim["block_type"] if "block_type" in claim.keys() else None
        block_confidence = claim["block_confidence"] if "block_confidence" in claim.keys() else None
        raw_flags = claim["block_flags"] if "block_flags" in claim.keys() else None
        flags = json.loads(raw_flags) if raw_flags else []
        edit = edits.get(claim["claim_id"], {})
        verdict = edit.get("verdict") or ("supported" if claim["verdict"] == "supported" else claim["verdict"] or "unsupported")
        lines.append(
            {
                "claim_id": claim["claim_id"],
                "block_id": claim["block_id"],
                "text": claim["text"],
                "effective_text": edit.get("edited_text") or claim["text"],
                "edited": bool(edit.get("edited_text")),
                "block_type": block_type,
                "block_confidence": block_confidence,
                "layout_flags": flags,
                "layout_uncertain": bool(
                    (block_confidence is not None and block_confidence < 0.8)
                    or (block_type and "uncertain" in block_type)
                    or flags
                ),
                "quote": claim["quote"],
                "span_id": claim["span_id"],
                "page": {
                    "viewer_page": span.viewer_page if span else None,
                    "page_index": span.page_index if span else None,
                    "section_id": span.section_id if span else None,
                    "heading": " > ".join(span.heading_path) if span else None,
                },
                "verifier_verdict": claim["verdict"],
                "verifier_reason": claim["reason"],
                "review_verdict": verdict,
                "review_note": edit.get("note"),
                "reviewed_at": edit.get("updated_at"),
            }
        )

    counts = {"lines": len(lines), "edited": sum(1 for l in lines if l["edited"]),
              "wrong": sum(1 for l in lines if l["review_verdict"] == "wrong"),
              "unreviewed": sum(1 for l in lines if not l["reviewed_at"])}
    return {"run_id": run_id, "found": True, "lines": lines, "counts": counts}


def record_review(store: Store, run_id: str, claim_id: str, verdict: str, edited_text: str | None, note: str | None) -> dict:
    """Record one line's review. The citation is read from the claim, never from the request."""
    claim = next((c for c in store.claims_for_run(run_id) if c["claim_id"] == claim_id), None)
    if claim is None:
        raise KeyError(claim_id)
    if verdict not in {"supported", "wrong", "edited"}:
        raise ValueError(verdict)
    clean = (edited_text or "").strip() or None
    store.save_review_edit(claim_id, verdict, clean, (note or "").strip() or None)
    return {
        "claim_id": claim_id,
        "verdict": verdict,
        "edited_text": clean,
        "span_id": claim["span_id"],
        "quote": claim["quote"],
        "kept_citation": True,
    }
