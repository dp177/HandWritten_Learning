"""The bounded controller.

It owns the order of work and nothing else: plan, retrieve, write, verify,
render. No worker talks to another worker, no worker chooses a source, and the
only loop is the single allowed repair. The controller decides which evidence is
allowed, so a writer cannot reach a span the plan did not include.
"""
from __future__ import annotations

import json
import re
import uuid
from pathlib import Path

from . import retrieve as R
from .agents.planner import plan_section
from .agents.verifier import verify_blocks
from .agents.writer import get_writer
from .config import BAND_ORDER, DEFAULT_DEPTH_BAND, Settings
from .embed import VectorIndex, get_embedder
from .emphasis import transfer_band
from .topics import apply_reference, build_reference, segment_topics
from .graph import build_edges, neighbours
from .ingest.book import ingest_book
from .ingest.notes import ingest_page
from .ingest.ocr.gemini import GeminiVisionRecognizer
from .ingest.ocr.synthetic import SyntheticSidecarRecognizer
from .models import RunTrace
from .render import render_html, render_markdown
from .storage import Store, now
from .style import infer_profile


def load_json(path: Path) -> dict:
    return json.loads(Path(path).read_text())


def build_index(store: Store, settings: Settings) -> tuple[VectorIndex, str]:
    embedder = get_embedder(settings.embedder)
    index = VectorIndex(settings.index_dir, embedder)
    items = [(s.span_id, " ".join(s.heading_path) + " " + s.text) for s in store.all_spans()]
    index.build(items)
    return index, embedder.name


def load_index(store: Store, settings: Settings) -> tuple[VectorIndex, str]:
    embedder = get_embedder(settings.embedder)
    index = VectorIndex(settings.index_dir, embedder)
    if not index.load():
        index, _ = build_index(store, settings)
    return index, embedder.name


def ingest_all(settings: Settings, ocr: str = "synthetic", noise_rate: float = 0.0, trace: RunTrace | None = None,
               pages: list[dict] | None = None, recognizer=None) -> dict:
    """Ingest the fixtures, or a caller's own pages.

    ``pages`` is a list of ``{"page_id", "png", "sidecar"}`` where the paths are
    absolute. An upload uses this so the same pipeline runs on material that never
    touches the fixtures directory, and so nothing has to be copied into the repo.
    """
    """Fixtures in: note pages, textbook, graph, style profile, topic signals."""
    settings.ensure_dirs()
    trace = trace or RunTrace(run_id=uuid.uuid4().hex[:12], mode="ingest", stage="ingest", started_at=now())
    store = Store(settings.db_path)
    fixtures = settings.fixtures

    book_summary = ingest_book(store, fixtures / "book" / "unit3.pdf", "doc-unit3", trace)

    if recognizer is not None:
        pass
    elif ocr == "gemini":
        recognizer = GeminiVisionRecognizer(
            api_key=settings.gemini_api_key,
            model=settings.vision_model,
            allow_cloud=settings.allow_cloud,
            allow_private_upload=settings.allow_private_upload,
        )
    else:
        recognizer = SyntheticSidecarRecognizer(noise_rate=noise_rate)

    hints: dict[str, str | None] = {}
    page_summaries = []
    if pages is None:
        manifest = load_json(fixtures / "MANIFEST.json")
        pages = [
            {"page_id": note["page_id"], "png": str(fixtures / "notes" / note["png"]),
             "sidecar": str(fixtures / "notes" / f"{note['page_id']}.json")}
            for note in manifest["notes"]
        ]
    for note in pages:
        page_id = note["page_id"]
        side = load_json(note["sidecar"]) if note.get("sidecar") else {}
        hints[page_id] = side.get("section_hint")
        page_summaries.append(
            ingest_page(
                store,
                Path(note["png"]),
                page_id,
                recognizer,
                trace,
                synthetic=side.get("synthetic", True),
                section_hint=side.get("section_hint"),
            )
        )

    edges = build_edges(store, fixtures / "graph_confirmations.json")
    titles = dict(book_summary["sections"])
    blocks = store.note_blocks()
    profile = infer_profile(blocks, store.note_page_ids())
    store.save_style_profile(profile)
    # Freeze the earlier notes' own scale once, then band against it. A topic
    # scored in a later run inherits these cut points instead of whatever
    # population that run happens to contain.
    topics = segment_topics(blocks, hints, titles)
    reference = build_reference(topics, now())
    apply_reference(topics, reference)
    store.save_emphasis_reference(reference)
    store.upsert_topics(topics)

    index, embedder_name = build_index(store, settings)
    store.save_run(trace.run_id, trace.mode, trace.started_at, now(), "ok", {"stage": "ingest", "embedder": embedder_name})
    return {
        "run_id": trace.run_id,
        "book": {k: v for k, v in book_summary.items() if k != "failures"},
        "note_pages": page_summaries,
        "edges": len(edges),
        "topics": [{"level": t.level, "label": t.label, "section": t.section_id, "band": t.band,
                    "score": t.features.get("score"), "percentile": t.features.get("percentile"),
                    "reason": t.band_reason} for t in topics],
        "emphasis_reference": {"ref_id": reference.ref_id, "source_nodes": reference.source_nodes,
                               "cut_points": reference.cut_points},
        "style_profile": profile.__dict__,
        "embedder": embedder_name,
        "failures": trace.failures,
    }


def callbacks_for(store: Store, section_id: str, taught_sections: set[str]) -> list[dict]:
    """A bridge only where a confirmed link meets a genuinely taught topic."""
    out: list[dict] = []
    for nb in neighbours(store, section_id):
        if nb["section_id"] not in taught_sections:
            continue
        spans = [sp for sp in store.spans_for_section(nb["section_id"]) if not re.match(r"^\d+(?:\.\d+)+\s", sp.text.strip())]
        if not spans:
            continue
        span = spans[0]
        # The quote must be an exact sentence of the span, or the hard gate will
        # (correctly) refuse the bridge.
        sentence = span.text.split(". ")[0].strip()
        if not sentence.endswith("."):
            sentence = sentence.rstrip(".") + "."
        if sentence not in span.text:
            sentence = span.text.strip()
        out.append(
            {
                "to": nb["section_id"],
                "kind": nb["kind"],
                "span_id": span.span_id,
                "quote": sentence,
                "text": sentence,
                "page_index": span.page_index,
                "viewer_page": span.viewer_page,
            }
        )
    return out


def run_section(
    settings: Settings,
    section_id: str,
    writer_name: str = "extractive",
    mode: str = "hybrid",
    save: bool = True,
    depth: str | None = None,
) -> dict:
    """One section in, notes out, every line carrying a page reference."""
    store = Store(settings.db_path)
    index, embedder_name = load_index(store, settings)
    trace = RunTrace(run_id=uuid.uuid4().hex[:12], mode=mode, stage="generate", started_at=now())

    syllabus = load_json(settings.fixtures / "syllabus" / "syllabus.json")["outcomes"]
    book = load_json(settings.fixtures / "book" / "book_manifest.json")
    titles = {s["section_id"]: s["title"] for s in book["sections"]}
    topics = store.topics()
    taught = {t.section_id for t in topics if t.status == "observed" and t.section_id}

    linked = [nb["section_id"] for nb in neighbours(store, section_id)]
    # What the earlier notes measured, kept as a diagnostic.
    measured = transfer_band(titles.get(section_id, section_id), topics, linked)
    # What the notes will actually be written at: the student's choice, or the
    # default band when they have not made one (D84). The measurement does not set it.
    chosen = depth or DEFAULT_DEPTH_BAND
    if chosen not in BAND_ORDER:
        raise ValueError(f"depth must be one of {BAND_ORDER}, got {chosen!r}")
    transfer = (
        chosen,
        f"the student chose '{chosen}'" if depth else f"no depth chosen; the default is '{chosen}' (D84)",
        measured[2],
    )
    callbacks = callbacks_for(store, section_id, taught)

    allowed = store.span_ids()
    plan = plan_section(
        section_id=section_id,
        topic_label=titles.get(section_id, section_id),
        outcomes=syllabus,
        earlier_topics=topics,
        transfer=transfer,
        callbacks=callbacks,
        allowed_span_ids=allowed,
        trace=trace,
    )

    query = f"{titles.get(section_id, '')} " + " ".join(
        o["text"] for o in syllabus if o["section_id"] == section_id
    )
    # Every mode sees the same candidate set: the section plus the sections a
    # confirmed link reaches. The only difference between modes is whether graph
    # expansion is allowed to pull a neighbour into the top-k. Scoping graph mode
    # to the section alone would make it impossible for the graph to do its job;
    # widening the scope for graph mode alone would make the comparison unfair.
    scope = [section_id] + sorted({nb["section_id"] for nb in neighbours(store, section_id)})
    evidence = R.retrieve(store, index, query, mode=mode, top_k=plan.retrieval_budget["top_k"], sections=scope)
    trace.decide("controller", "evidence_selected", {
        "section_id": section_id, "mode": mode, "spans": [s.span_id for s in evidence["spans"]],
        "tokens": evidence["tokens"], "graph_trail": evidence["graph_trail"],
    })

    writer = get_writer(writer_name)
    requirements_spec = load_json(settings.fixtures / "syllabus" / "requirements.json")
    requirements = [
        {**requirement, "outcome_id": outcome["outcome_id"]}
        for outcome in requirements_spec["outcomes"]
        if outcome["outcome_id"] in plan.required_outcomes
        for requirement in outcome["requirements"]
    ]
    draft = writer.write(plan, evidence["spans"], syllabus, store.latest_style_profile(), trace,
                         requirements=requirements)
    repair_fn = None
    repair_attempts = 1
    if settings.repair_attempt in ("model", "append", "append2") and hasattr(writer, "repair_claim"):
        style = "rewrite" if settings.repair_attempt == "model" else "append"
        repair_attempts = 2 if settings.repair_attempt == "append2" else 1

        def repair_fn(claim, span, verdict):  # noqa: ANN001 - the verifier's own signature
            return writer.repair_claim(claim, span, verdict, style=style)
    kept, verdicts, withheld, repaired = verify_blocks(
        draft, store, allowed, trace, repair_fn=repair_fn,
        repair_attempts=repair_attempts)

    if settings.require_requirement_match and requirements:
        # The requirement gate (D52). A line whose cited sentence satisfies no
        # atomic requirement of any outcome this section must cover is withheld,
        # not repaired: a repair to a faithful but irrelevant quotation is the
        # failure this gate exists to stop.
        from .agents.writer import _content_words, _satisfies

        gated = []
        for block in kept:
            keep = []
            for claim in block.claims:
                met = any(_satisfies(_content_words(claim.quote), r) for r in requirements)
                if met:
                    keep.append(claim)
                else:
                    withheld.append({"claim_id": claim.claim_id, "text": claim.text,
                                     "span_id": claim.span_id, "verdict": "no_requirement",
                                     "reason": "the cited sentence satisfies no atomic requirement of this section"})
            if keep:
                block.claims = keep
                gated.append(block)
        kept = gated
        if trace is not None:
            trace.decide("verifier", "requirement_gate", {
                "section_id": section_id, "requirements": len(requirements),
                "withheld_by_gate": sum(1 for w in withheld if w["verdict"] == "no_requirement")})

    for v in verdicts:
        claim = next((c for b in kept for c in b.claims if c.claim_id == v.claim_id), None)
        if claim is None:
            continue
        store.save_claim(claim.claim_id, trace.run_id, claim.block_id, claim.text, claim.span_id, claim.quote,
                         claim.kind, v.verdict, v.reason,
                         block_type=next((b.block_type for b in kept if b.block_id == claim.block_id), None),
                         block_confidence=None,
                         block_flags=None)

    markdown = render_markdown(kept, store, section_id, titles.get(section_id, ""), plan.depth_band)
    html = render_html(kept, store, section_id, titles.get(section_id, ""), plan.depth_band, evidence, trace)

    out_dir = settings.runs_dir / trace.run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "notes.md").write_text(markdown)
    (out_dir / "notes.html").write_text(html)
    (out_dir / "trace.json").write_text(json.dumps(
        {"run_id": trace.run_id, "mode": mode, "decisions": trace.decisions, "failures": trace.failures,
         "evidence": {"tokens": evidence["tokens"], "graph_trail": evidence["graph_trail"],
                      "provenance": evidence["provenance"]}},
        indent=2) + "\n")

    trace.finished_at = now()
    trace.status = "ok"
    if save:
        store.save_run(trace.run_id, mode, trace.started_at, trace.finished_at, "ok", {
            "section_id": section_id, "writer": writer_name, "band": plan.depth_band,
            "claims": len(verdicts), "withheld": len(withheld),
        })
        for i, d in enumerate(trace.decisions):
            store.add_run_event(trace.run_id, i, d["stage"], "decision", d["decision"], d["detail"])
        for i, f in enumerate(trace.failures):
            store.add_run_event(trace.run_id, 1000 + i, f["stage"], "failure", f["kind"], f["detail"])

    return {
        "run_id": trace.run_id,
        "section_id": section_id,
        "title": titles.get(section_id, ""),
        "mode": mode,
        "writer": writer_name,
        "embedder": embedder_name,
        "depth_band": plan.depth_band,
        "depth_reason": transfer[1],
        "measured_depth_band": measured[0],
        "measured_depth_reason": measured[1],
        "markdown": markdown,
        "html_path": str(out_dir / "notes.html"),
        "markdown_path": str(out_dir / "notes.md"),
        "lines": sum(1 for b in kept if b.claims),
        "claims": len(verdicts),
        "supported": sum(1 for v in verdicts if v.verdict == "supported"),
        "withheld": withheld,
        "repaired": repaired,
        # The kept blocks, for callers that measure the shape of the output rather
        # than its text (the style probe). Not written to the run row.
        "blocks": kept,
        # The two numbers the writer comparison is judged on. repaired_by_model
        # counts repairs the writer made after being told the verifier's reason;
        # copied counts kept lines that are the evidence sentence itself.
        "repaired_by_model": sum(1 for r in repaired if r.get("method") == "model"),
        "copied": sum(1 for b in kept for c in b.claims
                      if " ".join(c.text.split()).lower() == " ".join(c.quote.split()).lower()),
        "callbacks": len(plan.callbacks),
        "evidence_tokens": evidence["tokens"],
        "graph_trail": evidence["graph_trail"],
        "failures": trace.failures,
    }
