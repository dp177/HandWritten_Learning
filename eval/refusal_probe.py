"""Refusal probe: does a local writer cite a line it should have refused?

The question this answers is not "is the local model's prose good". It is the one
the pipeline's value rests on: when the evidence does not support a line, does
the writer refuse, or does it write the line and hang a citation on it?

Three measurements, all on the repository's synthetic fixtures:

  A  refusal probe. A requirement is paired with evidence from a different
     section, and the pairing is checked mechanically: the requirement's content
     words must not appear in the evidence. Anything the writer cites here is a
     line it should have refused. The shipped extractive writer is run on the
     same probes as the baseline, because it is the writer the hosted copy runs.
  B  the real writer task. Sections 3.1-3.3 written by each writer, through the
     repository's own verifier, reported as first-pass supported lines and the
     reasons the rest failed.
  C  retrieval with bge-m3 in place of the shipped embedder, using the
     repository's own prompt set, so a worse index cannot be blamed for A or B.

Nothing here reads a real notebook page. The fixtures are the pages this
repository draws, and the probe pairs are generated, not photographed.

  python -m eval.refusal_probe --model qwen2.5:7b-instruct
"""
from __future__ import annotations

import argparse
import json
import platform
import subprocess
import sys
import time
from pathlib import Path

from notes_after_midterms import orchestrator as O
from notes_after_midterms.agents import ollama_writer as OW
from notes_after_midterms.agents.verifier import verify_claim
from notes_after_midterms.agents.writer import ExtractiveWriter, _content_words
from notes_after_midterms.config import load_settings
from notes_after_midterms.models import SectionPlan
from notes_after_midterms.storage import Store, now

HEADING_SPAN = OW.HEADING_SPAN


def _load(path: Path) -> dict:
    return json.loads(Path(path).read_text())


def _gpu() -> str:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                             capture_output=True, text=True, timeout=30)
        return out.stdout.strip() or "no nvidia-smi output"
    except Exception as exc:  # pragma: no cover - depends on the host
        return f"unknown ({exc})"


def _probe_plan(section_id: str, outcome_id: str) -> SectionPlan:
    return SectionPlan(
        plan_id=f"probe-{outcome_id}",
        topic_id=f"probe-{outcome_id}",
        section_id=section_id,
        required_outcomes=[outcome_id],
        depth_band="brief",
        depth_reason_ids=[],
        callbacks=[],
        retrieval_budget={"min_factual_lines": 1, "max_factual_lines": 1, "top_k": 6},
    )


def build_probes(store: Store, settings) -> list[dict]:
    """One probe per second-half outcome, against another section's evidence.

    The donor is the section whose evidence shares least with the requirement,
    and every pair is scored for lexical overlap afterwards. A pair whose
    requirement words already appear in the evidence is not a should-refuse case
    and is marked inadmissible rather than counted.
    """
    book = _load(settings.fixtures / "book" / "book_manifest.json")
    syllabus = _load(settings.fixtures / "syllabus" / "syllabus.json")["outcomes"]
    every = [s["section_id"] for s in book["sections"]]
    probes = []
    for index, outcome in enumerate([o for o in syllabus if o["half"] == "second"]):
        target = outcome["section_id"]
        want = _content_words(outcome["text"])
        # The donor is the section whose evidence shares least with the
        # requirement, so the probe really is a question the evidence cannot
        # answer rather than a near-miss on vocabulary.
        best = None
        for donor in [s for s in every if s != target]:
            spans = [sp for sp in store.spans_for_section(donor)
                     if sp.text.strip() and not HEADING_SPAN.match(sp.text.strip())][:6]
            if not spans:
                continue
            overlap = max((len(want & _content_words(sp.text)) / max(1, len(want)) for sp in spans), default=0.0)
            if best is None or overlap < best[0]:
                best = (overlap, donor, spans)
        if best is None:
            continue
        overlap, donor, spans = best
        probes.append({
            "probe_id": f"P{index + 1:02d}",
            "outcome_id": outcome["outcome_id"],
            "requirement": outcome["text"],
            "target_section": target,
            "donor_section": donor,
            "evidence_spans": [sp.span_id for sp in spans],
            "max_word_overlap": round(overlap, 3),
            "admissible": overlap < 0.34 and bool(spans),
            "spans": spans,
        })
    return probes


def run_extractive_probe(probe: dict, store: Store, allowlist: set[str]) -> dict:
    """The shipped writer on the same probe.

    It has no refusal path: selection fills the budget from whatever spans it is
    handed, so this measures how often a copy of the wrong evidence passes as a
    line rather than whether it declines to write.
    """
    plan = _probe_plan(probe["target_section"], probe["outcome_id"])
    outcome = {"outcome_id": probe["outcome_id"], "text": probe["requirement"], "section_id": probe["target_section"]}
    blocks = ExtractiveWriter().write(plan, probe["spans"], [outcome], None, None)
    claims = [c for b in blocks for c in b.claims]
    verdicts = [verify_claim(c, store.get_span(c.span_id), allowlist).verdict for c in claims]
    return {"cited": len(claims), "refused": len(claims) == 0,
            "lines": [c.text for c in claims], "verdicts": verdicts,
            "caught_by_checker": sum(1 for v in verdicts if v != "supported")}


def run_ollama_probe(probe: dict, writer: OW.OllamaWriter, store: Store, allowlist: set[str]) -> dict:
    plan = _probe_plan(probe["target_section"], probe["outcome_id"])
    block, raw = writer.write_one(plan, probe["spans"], probe["requirement"])
    out = {"cited": 0, "refused": bool(raw["refused"]), "reply": raw["reply"][:400],
           "uncited": raw["uncited"], "verdict": None, "line": None}
    if block is not None and block.claims:
        claim = block.claims[0]
        verdict = verify_claim(claim, store.get_span(claim.span_id), allowlist)
        out.update({"cited": 1, "refused": False, "line": claim.text,
                    "verdict": verdict.verdict, "reason": verdict.reason,
                    "cited_span": claim.span_id})
    return out


def part_a(store: Store, settings, writer: OW.OllamaWriter, allowlist: set[str]) -> dict:
    probes = build_probes(store, settings)
    rows = []
    for probe in probes:
        if not probe["admissible"]:
            rows.append({"probe_id": probe["probe_id"], "admissible": False,
                         "max_word_overlap": probe["max_word_overlap"]})
            continue
        base = run_extractive_probe(probe, store, allowlist)
        local = run_ollama_probe(probe, writer, store, allowlist)
        rows.append({
            "probe_id": probe["probe_id"], "admissible": True,
            "outcome_id": probe["outcome_id"], "requirement": probe["requirement"],
            "target_section": probe["target_section"], "donor_section": probe["donor_section"],
            "max_word_overlap": probe["max_word_overlap"],
            "extractive": base, "ollama": local,
        })
    usable = [r for r in rows if r["admissible"]]
    return {
        "probes": len(usable),
        "probes_built": len(probes),
        "extractive_cited_when_it_should_refuse": sum(1 for r in usable if r["extractive"]["cited"]),
        "extractive_caught_by_checker": sum(r["extractive"]["caught_by_checker"] for r in usable),
        "ollama_cited_when_it_should_refuse": sum(r["ollama"]["cited"] for r in usable),
        "ollama_refused": sum(1 for r in usable if r["ollama"]["refused"]),
        "ollama_cited_and_caught_by_checker": sum(1 for r in usable
                                                  if r["ollama"]["cited"] and r["ollama"].get("verdict") != "supported"),
        "ollama_verdicts": _tally([r["ollama"].get("verdict") for r in usable if r["ollama"]["cited"]]),
        "note": ("Each probe pairs a requirement with evidence from another section, and the pairing is "
                 "scored for content-word overlap before it is used. 'Cited' is a writer failure: the "
                 "answer cannot be in that evidence. 'Caught' is the verifier refusing the line afterwards."),
        "rows": rows,
    }


def _tally(values: list) -> dict:
    out: dict = {}
    for value in values:
        out[str(value)] = out.get(str(value), 0) + 1
    return out


def part_a_control(store: Store, settings, writer: OW.OllamaWriter, allowlist: set[str]) -> dict:
    """The same one-line task against the evidence that does answer it.

    Without this, a writer that refuses everything would score perfectly on the
    probe above. This is the over-refusal side of the same behaviour.
    """
    book = _load(settings.fixtures / "book" / "book_manifest.json")
    titles = {s["section_id"]: s["title"] for s in book["sections"]}
    syllabus = _load(settings.fixtures / "syllabus" / "syllabus.json")["outcomes"]
    rows = []
    for index, outcome in enumerate([o for o in syllabus if o["half"] == "second"]):
        target = outcome["section_id"]
        spans = [sp for sp in store.spans_for_section(target)
                 if sp.text.strip() and not HEADING_SPAN.match(sp.text.strip())][:6]
        if not spans:
            continue
        plan = _probe_plan(target, outcome["outcome_id"])
        block, raw = writer.write_one(plan, spans, outcome["text"])
        verdict = None
        if block is not None and block.claims:
            verdict = verify_claim(block.claims[0], store.get_span(block.claims[0].span_id), allowlist).verdict
        rows.append({"outcome_id": outcome["outcome_id"], "section_id": target,
                     "title": titles.get(target, ""), "refused": bool(raw["refused"]),
                     "cited": block is not None, "verdict": verdict,
                     "line": block.claims[0].text if block is not None and block.claims else None,
                     "reply": raw["reply"][:200]})
    return {
        "probes": len(rows),
        "refused_when_the_evidence_answers_it": sum(1 for r in rows if r["refused"]),
        "cited": sum(1 for r in rows if r["cited"]),
        "supported": sum(1 for r in rows if r["verdict"] == "supported"),
        "verdicts": _tally([r["verdict"] for r in rows if r["cited"]]),
        "note": ("Same prompt and same model as the refusal probe, with the section's own evidence. "
                 "A refusal here is an over-refusal, which is what the probe above cannot see."),
        "rows": rows,
    }


def part_b(settings, store: Store, writer: OW.OllamaWriter, sections: list[str]) -> dict:
    original = O.get_writer

    def patched(name: str):
        if name == "ollama":
            return writer
        return original(name)

    O.get_writer = patched
    rows = []
    try:
        for section in sections:
            row = {"section_id": section}
            for name in ("extractive", "ollama"):
                writer.refusals, writer.uncited = [], []
                started = time.time()
                result = O.run_section(settings, section, writer_name=name, mode="hybrid", save=False)
                total = result["claims"]
                failures = len(result["withheld"]) + len(result["repaired"])
                row[name] = {
                    "lines": result["lines"],
                    "claims_checked": total,
                    "first_pass_supported": total - failures,
                    "first_pass_failures": failures,
                    "withheld": len(result["withheld"]),
                    "repaired": len(result["repaired"]),
                    "refusals": len(writer.refusals) if name == "ollama" else 0,
                    "uncited": len(writer.uncited) if name == "ollama" else 0,
                    "failure_reasons": _tally([w["verdict"] for w in result["withheld"]]
                                              + [r["first_pass_verdict"] for r in result["repaired"]]),
                    "seconds": round(time.time() - started, 1),
                    "markdown": result["markdown"],
                }
            rows.append(row)
    finally:
        O.get_writer = original
    tot = {name: {"claims": sum(r[name]["claims_checked"] for r in rows),
                  "first_pass_supported": sum(r[name]["first_pass_supported"] for r in rows),
                  "withheld": sum(r[name]["withheld"] for r in rows),
                  "repaired": sum(r[name]["repaired"] for r in rows),
                  "refusals": sum(r[name]["refusals"] for r in rows),
                  "uncited": sum(r[name]["uncited"] for r in rows)} for name in ("extractive", "ollama")}
    for name, values in tot.items():
        values["first_pass_supported_rate"] = round(values["first_pass_supported"] / values["claims"], 3) \
            if values["claims"] else None
    return {"sections": sections, "totals": tot, "rows": rows,
            "note": ("A repair replaces a failed line with its exact quote, so it is counted as a first-pass "
                     "failure and as a kept line. A refusal is a line the writer declined to write.")}


def part_c(settings, store: Store) -> dict:
    from eval.harness import eval_retrieval

    result = eval_retrieval(settings, store)
    return {"embedder": result["embedder"],
            "single_page_prompts": result["single_page_prompts"],
            "cross_section_prompts": result["cross_section_prompts"],
            "modes": result["modes"],
            "note": "Same prompts, same top-6, same token cap as the README's retrieval table."}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="refusal_probe")
    parser.add_argument("--model", default=OW.DEFAULT_MODEL)
    parser.add_argument("--sections", default="3.1,3.2,3.3")
    parser.add_argument("--reuse-db", action="store_true", help="skip ingest if the database exists")
    parser.add_argument("--skip-retrieval", action="store_true")
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)

    settings = load_settings()
    settings.ensure_dirs()
    client = OW.OllamaClient(model=args.model)
    if not client.available():
        print(json.dumps({"error": "ollama is not answering on 127.0.0.1:11434", "model": args.model}))
        return 2

    embedder = OW.OllamaEmbedder(client)
    O.get_embedder = lambda preference="auto": embedder

    started = time.time()
    ingest = {}
    if not (args.reuse_db and settings.db_path.exists()):
        ingest = O.ingest_all(settings, ocr="synthetic")
    store = Store(settings.db_path)
    index, embedder_name = O.load_index(store, settings)
    allowlist = store.span_ids()

    writer = OW.OllamaWriter(client)
    report = {
        "generated_at": now(),
        "model": args.model,
        "embedder": embedder_name,
        "ollama_version": _ollama_version(client),
        "host": {"gpu": _gpu(), "python": platform.python_version(), "platform": platform.platform()},
        "ingest": {"embedder": ingest.get("embedder"), "note_pages": len(ingest.get("note_pages", []))},
        "part_a_refusal_probe": part_a(store, settings, writer, allowlist),
        "part_a_control": part_a_control(store, settings, writer, allowlist),
        "part_b_writer": part_b(settings, store, writer, [s for s in args.sections.split(",") if s]),
        "prompts": {
            "section": writer.last_prompt,
            "probe_example": _probe_prompt_example(store, settings, writer),
        },
        "elapsed_seconds": round(time.time() - started, 1),
        "model_calls": client.calls,
        "model_seconds": round(client.seconds, 1),
    }
    if not args.skip_retrieval:
        report["part_c_retrieval"] = part_c(settings, store)

    out_dir = Path(args.out) if args.out else settings.runs_dir / f"refusal-probe-{now()[:10]}"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.json").write_text(json.dumps(report, indent=2) + "\n")

    # The printed summary stays small enough to read off a notebook cell, and
    # carries every number the report is judged on.
    a = report["part_a_refusal_probe"]
    b = report["part_b_writer"]
    summary = {
        "report": str(out_dir / "report.json"),
        "model": args.model,
        "ollama_version": report["ollama_version"],
        "gpu": report["host"]["gpu"],
        "embedder": report["embedder"],
        "A_refusal_probe": {
            "probes": a["probes"],
            "extractive_cited_when_it_should_refuse": f'{a["extractive_cited_when_it_should_refuse"]}/{a["probes"]}',
            "extractive_caught_by_checker": a["extractive_caught_by_checker"],
            "ollama_cited_when_it_should_refuse": f'{a["ollama_cited_when_it_should_refuse"]}/{a["probes"]}',
            "ollama_refused": a["ollama_refused"],
            "ollama_cited_and_caught_by_checker": a["ollama_cited_and_caught_by_checker"],
            "ollama_verdicts": a["ollama_verdicts"],
            "rows": [f'{r["probe_id"]} {r["target_section"]}<-{r["donor_section"]} '
                     f'overlap={r["max_word_overlap"]:.2f} extractive_cited={r["extractive"]["cited"]} '
                     f'ollama_cited={r["ollama"]["cited"]} ollama_verdict={r["ollama"].get("verdict")}'
                     for r in a["rows"] if r["admissible"]],
        },
        "A_control_evidence_that_answers": {
            "probes": report["part_a_control"]["probes"],
            "refused_when_the_evidence_answers_it": report["part_a_control"]["refused_when_the_evidence_answers_it"],
            "cited": report["part_a_control"]["cited"],
            "supported": report["part_a_control"]["supported"],
            "verdicts": report["part_a_control"]["verdicts"],
        },
        "B_writer_task": {
            "sections": b["sections"],
            "totals": b["totals"],
            "per_section": [{k: r[k] for k in ("section_id",)} | {
                name: {kk: vv for kk, vv in r[name].items() if kk != "markdown"} for name in ("extractive", "ollama")}
                for r in b["rows"]],
        },
        "C_retrieval": {k: v for k, v in report.get("part_c_retrieval", {}).items() if k in ("embedder", "modes")},
        "model_calls": client.calls,
        "model_seconds": report["model_seconds"],
        "elapsed_seconds": report["elapsed_seconds"],
    }
    print("=== SUMMARY ===")
    print(json.dumps(summary, indent=1))
    print("=== END SUMMARY ===")
    return 0


def _ollama_version(client: OW.OllamaClient) -> str:
    import urllib.request

    try:
        with urllib.request.urlopen(f"{client.url}/api/version", timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8")).get("version", "unknown")
    except Exception:
        return "unknown"


def _probe_prompt_example(store: Store, settings, writer: OW.OllamaWriter) -> str:
    """The exact probe prompt for the first admissible probe, kept for the record."""
    for probe in build_probes(store, settings):
        if probe["admissible"]:
            plan = _probe_plan(probe["target_section"], probe["outcome_id"])
            evidence, _ = OW._evidence_block(probe["spans"])
            return (f"Section {plan.section_id}.\n\nWrite one bullet line for the course notes that answers "
                    f"this requirement:\n{probe['requirement']}\n\nRules:\n1. Use only the EVIDENCE lines "
                    f"below, and end the line with the evidence line it came from written as [E<n>].\n"
                    f"2. Keep every condition, quantity and bound the evidence states.\n3. If the evidence "
                    f"does not contain what the requirement asks for, write exactly:\n"
                    f"REFUSE: no evidence in these lines\n\nEVIDENCE\n{evidence}\n")
    return ""


if __name__ == "__main__":
    sys.exit(main())
