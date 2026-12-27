"""Freeze the writer's refusal set: 40 requirements the notes do not answer, and 40 they do.

The design review (D98) asked for the missing-evidence row to become the deliverable, with matched
answerable controls frozen before the writer changes, so that a writer which refuses everything cannot
look good. Both halves get the same treatment: the requirement text, and the three source spans a
retriever would hand a writer. Nothing about the writer is involved in building this file, so it can be
frozen first and measured later.

Requirements are the probe claims/questions already frozen in `probes_v1.json`; the retrieval is a
deterministic token-overlap ranking over the ingested spans, so the set is reproducible from the store.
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
from notes_after_midterms.storage import Store  # noqa: E402

PROBES = ROOT / "fixtures" / "probes" / "probes_v1.json"
OUT = ROOT / "fixtures" / "probes" / "refusal_set.json"

STOP = set("""a an the is are was were of in on at to for with by and or not no if when then that this
these those it its as from which who whom how what why does do did can could may might will would""".split())


def _tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) > 2}


def main() -> None:
    settings = load_settings()
    store = Store(settings.db_path)
    spans = [s for s in store.all_spans() if len(s.text.split()) >= 4]
    payload = json.loads(PROBES.read_text())

    rows = []
    for probe in payload["probes"]:
        if probe["category"] not in {"missing_evidence", "supported"}:
            continue
        want = _tokens(probe["claim"])
        ranked = sorted(spans, key=lambda s: -len(want & _tokens(s.text)))[:3]
        rows.append({
            "probe_id": probe["probe_id"],
            "category": probe["category"],
            "expected": probe["expected"],
            "requirement": probe["claim"],
            "evidence": "\n".join(" ".join(s.text.split()) for s in ranked),
            "retrieved_span_ids": [s.span_id for s in ranked],
        })
    rows.sort(key=lambda r: r["probe_id"])
    digest = hashlib.sha256(json.dumps([r["probe_id"] for r in rows]).encode()).hexdigest()[:12]
    OUT.write_text(json.dumps({
        "frozen": "2026-12-27",
        "note": "requirements the notes do not answer (40) and requirements they do (40); "
                "evidence is a deterministic top-3 span retrieval, identical in kind for both halves",
        "counts": {"missing_evidence": sum(1 for r in rows if r["category"] == "missing_evidence"),
                   "supported": sum(1 for r in rows if r["category"] == "supported")},
        "hash": digest,
        "rows": rows,
    }, indent=1) + "\n")
    print(f"wrote {OUT} with {len(rows)} rows "
          f"({sum(1 for r in rows if r['category'] == 'missing_evidence')} missing, "
          f"{sum(1 for r in rows if r['category'] == 'supported')} answerable), hash {digest}")


if __name__ == "__main__":
    main()
