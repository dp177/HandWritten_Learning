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
    """One probe per syllabus outcome, against another section's evidence.

    The donor is the section whose evidence shares least with the requirement,
    and every pair is scored for lexical overlap afterwards. A pair whose
    requirement words already appear in the evidence is not a should-refuse case
    and is marked inadmissible rather than counted.
    """
    book = _load(settings.fixtures / "book" / "book_manifest.json")
    syllabus = _load(settings.fixtures / "syllabus" / "syllabus.json")["outcomes"]
    every = [s["section_id"] for s in book["sections"]]
    probes = []
    for index, outcome in enumerate(syllabus):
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


def _own_spans(store: Store, section_id: str, limit: int = 6):
    return [sp for sp in store.spans_for_section(section_id)
            if sp.text.strip() and not HEADING_SPAN.match(sp.text.strip())][:limit]


def build_control_groups(store: Store, settings) -> list[dict]:
    """Answerable-evidence probes, built without looking at any model output.

    Every outcome in the syllabus gets one probe, so the denominator is the
    syllabus and not a selection of it. Two groups:

      top6         the outcome's own section, its six highest-ranked spans. The
                   answer is in the evidence, so any refusal is an over-refusal.
      answer_last  the same six spans reordered so the span sharing the most
                   content words with the requirement is last. The answer is
                   present but ranked worst, which is the case a writer reading
                   the evidence top-down gets wrong by refusing.

    The reorder uses requirement words and span text only. Nothing here reads a
    model's output, so neither group can be fitted to what the model got wrong.
    """
    book = _load(settings.fixtures / "book" / "book_manifest.json")
    titles = {s["section_id"]: s["title"] for s in book["sections"]}
    syllabus = _load(settings.fixtures / "syllabus" / "syllabus.json")["outcomes"]
    groups = []
    for name in ("top6", "answer_last"):
        probes = []
        for outcome in syllabus:
            target = outcome["section_id"]
            spans = _own_spans(store, target)
            if not spans:
                continue
            want = _content_words(outcome["text"])
            overlaps = [round(len(want & _content_words(sp.text)) / max(1, len(want)), 3) for sp in spans]
            rank = overlaps.index(max(overlaps)) if overlaps else 0
            if name == "answer_last":
                order = sorted(range(len(spans)), key=lambda i: overlaps[i])
                spans = [spans[i] for i in order]
                overlaps = [overlaps[i] for i in order]
                rank = len(spans) - 1 if spans else 0
            probes.append({"outcome_id": outcome["outcome_id"], "requirement": outcome["text"],
                           "half": outcome["half"], "section_id": target,
                           "title": titles.get(target, ""), "spans": spans,
                           "best_overlap": max(overlaps) if overlaps else 0.0,
                           "answer_rank": rank})
        groups.append({"group": name, "probes": probes})
    return groups


def run_control_group(group: dict, store: Store, writer: OW.OllamaWriter, allowlist: set[str]) -> dict:
    rows = []
    for probe in group["probes"]:
        plan = _probe_plan(probe["section_id"], probe["outcome_id"])
        block, raw = writer.write_one(plan, probe["spans"], probe["requirement"])
        verdict = None
        if block is not None and block.claims:
            verdict = verify_claim(block.claims[0], store.get_span(block.claims[0].span_id), allowlist).verdict
        rows.append({"outcome_id": probe["outcome_id"], "half": probe["half"],
                     "section_id": probe["section_id"], "title": probe["title"],
                     "answer_rank": probe["answer_rank"], "best_overlap": probe["best_overlap"],
                     "refused": bool(raw["refused"]), "cited": block is not None,
                     "verdict": verdict,
                     "line": block.claims[0].text if block is not None and block.claims else None,
                     "reply": raw["reply"][:200]})
    n = len(rows)
    refused = sum(1 for r in rows if r["refused"])
    cited = sum(1 for r in rows if r["cited"])
    supported = sum(1 for r in rows if r["verdict"] == "supported")
    return {"group": group["group"], "probes": n, "refused": refused, "cited": cited,
            "supported": supported,
            "refused_rate": round(refused / n, 3) if n else None,
            "cited_rate": round(cited / n, 3) if n else None,
            "supported_rate": round(supported / n, 3) if n else None,
            "verdicts": _tally([r["verdict"] for r in rows if r["cited"]]),
            "rows": rows}


def part_a_control(store: Store, settings, writer: OW.OllamaWriter, allowlist: set[str]) -> dict:
    """The same one-line task against evidence that does answer the requirement.

    Without this, a writer that refuses everything would score perfectly on the
    refusal probe. Every outcome in the syllabus is used, twice, so the
    denominator is the syllabus rather than ten second-half outcomes.
    """
    groups = [run_control_group(g, store, writer, allowlist)
              for g in build_control_groups(store, settings)]
    by_name = {g["group"]: g for g in groups}
    primary = by_name.get("top6") or {"probes": 0, "refused": 0, "cited": 0, "supported": 0, "verdicts": {}}
    return {
        "groups": groups,
        # Flat keys kept so older readers of the report still find the primary group.
        "probes": primary["probes"],
        "refused_when_the_evidence_answers_it": primary["refused"],
        "cited": primary["cited"],
        "supported": primary["supported"],
        "verdicts": primary["verdicts"],
        "note": ("Two groups over every outcome in the syllabus: 'top6' hands the writer its own "
                 "section's six highest-ranked spans, 'answer_last' hands the same spans with the "
                 "best-matching one last. A refusal in either group is an over-refusal. Both groups "
                 "are built from requirement text and span text only, never from model output."),
    }


def part_b(settings, store: Store, writer: OW.OllamaWriter, sections: list[str],
           extra_columns: dict | None = None) -> dict:
    """The real writer task, one column per writer and repair mode.

    extra_columns maps a column name to (writer, repair_attempt). The repair mode is
    the settings flag the verifier reads, so one run can compare the exact-quote
    fallback with the model repair attempt on the same sections and the same prompt.
    """
    original = O.get_writer
    columns = {"ollama": (writer, "quote")}
    for name, pair in (extra_columns or {}).items():
        columns[name] = pair

    def patched(name: str):
        return columns[name][0] if name in columns else original(name)

    O.get_writer = patched
    rows = []
    try:
        for section in sections:
            row = {"section_id": section}
            for name in ("extractive",) + tuple(columns):
                active, mode = (writer, "quote") if name == "extractive" else columns[name]
                previous_mode = settings.repair_attempt
                settings.repair_attempt = mode
                active.refusals, active.uncited = [], []
                started = time.time()
                try:
                    result = O.run_section(settings, section, writer_name=name, mode="hybrid", save=False)
                finally:
                    settings.repair_attempt = previous_mode
                total = result["claims"]
                failures = len(result["withheld"]) + len(result["repaired"])
                kept_claims = [c for b in result.get("blocks", []) for c in b.claims]
                words = sorted(len(c.text.split()) for c in kept_claims)
                # A copied line is the evidence sentence, so counting it would measure the
                # quotes rather than the writer's own prose. Both numbers are reported.
                written = sorted(len(c.text.split()) for c in kept_claims
                                 if " ".join(c.text.split()).lower() != " ".join(c.quote.split()).lower())
                median_words = words[len(words) // 2] if words else 0
                median_written = written[len(written) // 2] if written else 0
                row[name] = {
                    "lines": result["lines"],
                    "claims_checked": total,
                    "first_pass_supported": total - failures,
                    "first_pass_failures": failures,
                    "withheld": len(result["withheld"]),
                    "repaired": len(result["repaired"]),
                    "repaired_by_model": result.get("repaired_by_model", 0),
                    "bullet_words_median": median_words,
                    "bullet_words_max": words[-1] if words else 0,
                    "written_words_median": median_written,
                    "written_words_max": written[-1] if written else 0,
                    "copied": result.get("copied", 0),
                    "repair_mode": mode,
                    "refusals": len(active.refusals) if name != "extractive" else 0,
                    "uncited": len(active.uncited) if name != "extractive" else 0,
                    "failure_reasons": _tally([w["verdict"] for w in result["withheld"]]
                                              + [r["first_pass_verdict"] for r in result["repaired"]]),
                    "seconds": round(time.time() - started, 1),
                    "markdown": result["markdown"],
                }
            rows.append(row)
    finally:
        O.get_writer = original
    names = ("extractive",) + tuple(columns)
    tot = {name: {"claims": sum(r[name]["claims_checked"] for r in rows),
                  "first_pass_supported": sum(r[name]["first_pass_supported"] for r in rows),
                  "withheld": sum(r[name]["withheld"] for r in rows),
                  "repaired": sum(r[name]["repaired"] for r in rows),
                  "repaired_by_model": sum(r[name]["repaired_by_model"] for r in rows),
                  "copied": sum(r[name]["copied"] for r in rows),
                  "bullet_words_median": (sorted(r[name]["bullet_words_median"] for r in rows)[len(rows) // 2]
                                          if rows else 0),
                  "written_words_median": (sorted(r[name]["written_words_median"] for r in rows)[len(rows) // 2]
                                           if rows else 0),
                  "repair_mode": rows[0][name]["repair_mode"] if rows else None,
                  "refusals": sum(r[name]["refusals"] for r in rows),
                  "uncited": sum(r[name]["uncited"] for r in rows)} for name in names}
    for name, values in tot.items():
        values["first_pass_supported_rate"] = round(values["first_pass_supported"] / values["claims"], 3) \
            if values["claims"] else None
    return {"sections": sections, "totals": tot, "rows": rows,
            "note": ("A repair replaces a failed line, so it is counted as a first-pass failure and as a kept "
                     "line. repaired_by_model counts the repairs the writer made after being told the verifier's "
                     "reason; the rest fell back to the exact quote. A refusal is a line the writer declined "
                     "to write.")}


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
    parser.add_argument("--prompt-variant", default="base", choices=list(OW.PROMPT_VARIANTS),
                        help="which one-line prompt the local writer gets; one thing changes per variant")
    parser.add_argument("--word-ceiling", type=int, default=None,
                        help="override the style profile's bullet word ceiling, for ranking ceilings")
    parser.add_argument("--skip-probes", action="store_true",
                        help="skip the refusal probe and its control groups; run only the writer task")
    parser.add_argument("--dry-run", action="store_true",
                        help="build the probes and control groups, print their denominators, call no model")
    args = parser.parse_args(argv)

    settings = load_settings()
    settings.ensure_dirs()
    if args.dry_run:
        return _dry_run(settings, args)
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

    writer = OW.OllamaWriter(client, prompt_variant=args.prompt_variant, word_ceiling=args.word_ceiling)
    extra_columns = {}
    if args.prompt_variant == "base":
        extra_columns["ollama_model_repair"] = (
            OW.OllamaWriter(client, prompt_variant="base", word_ceiling=args.word_ceiling), "model")
        extra_columns["ollama_append_repair"] = (
            OW.OllamaWriter(client, prompt_variant="base", word_ceiling=args.word_ceiling), "append")
        extra_columns["ollama_append_twice"] = (
            OW.OllamaWriter(client, prompt_variant="base", word_ceiling=args.word_ceiling), "append2")
    report = {
        "generated_at": now(),
        "model": args.model,
        "prompt_variant": args.prompt_variant,
        "embedder": embedder_name,
        "ollama_version": _ollama_version(client),
        "host": {"gpu": _gpu(), "python": platform.python_version(), "platform": platform.platform()},
        "ingest": {"embedder": ingest.get("embedder"), "note_pages": len(ingest.get("note_pages", []))},
        "part_a_refusal_probe": ({"probes": 0, "skipped": True} if args.skip_probes
                                 else part_a(store, settings, writer, allowlist)),
        "part_a_control": ({"groups": [], "skipped": True} if args.skip_probes
                           else part_a_control(store, settings, writer, allowlist)),
        "part_b_writer": part_b(settings, store, writer, [s for s in args.sections.split(",") if s],
                                extra_columns),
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

    suffix = "" if args.prompt_variant == "base" else f"-{args.prompt_variant}"
    out_dir = Path(args.out) if args.out else settings.runs_dir / f"refusal-probe-{now()[:10]}{suffix}"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.json").write_text(json.dumps(report, indent=2) + "\n")

    # The printed summary stays small enough to read off a notebook cell, and
    # carries every number the report is judged on.
    a = report["part_a_refusal_probe"]
    b = report["part_b_writer"]
    summary = {
        "report": str(out_dir / "report.json"),
        "model": args.model,
        "prompt_variant": args.prompt_variant,
        "ollama_version": report["ollama_version"],
        "gpu": report["host"]["gpu"],
        "embedder": report["embedder"],
        **({} if args.skip_probes else {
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
                "groups": [{k: g[k] for k in ("group", "probes", "refused", "cited", "supported",
                                              "refused_rate", "supported_rate", "verdicts")}
                           for g in report["part_a_control"]["groups"]],
            }
        }),
        "B_writer_task": {
            "sections": b["sections"],
            "totals": b["totals"],
            "per_section": [{k: r[k] for k in ("section_id",)} | {
                name: {kk: vv for kk, vv in r[name].items() if kk != "markdown"}
                for name in b["totals"]}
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


def _dry_run(settings, args) -> int:
    """Denominators and pairings without a model, so the probe can be checked cheaply.

    An empty store is the failure this guards against: it builds zero probes and
    a report of zero would read as a pass. So a zero here exits 2.
    """
    ingest = O.ingest_all(settings, ocr="synthetic")
    store = Store(settings.db_path)
    if not store.span_ids():
        print("no spans in the store: ingest produced nothing, so no probe can be built")
        return 2
    refusal = [p for p in build_probes(store, settings) if p["admissible"]]
    groups = build_control_groups(store, settings)
    summary = {
        "model": args.model, "model_calls": 0,
        "note_pages": len(ingest.get("note_pages", [])),
        "A_refusal_probe": {"probes": len(refusal),
                            "requirements": [p["outcome_id"] for p in refusal]},
        "A_control_evidence_that_answers": {
            "groups": [{"group": g["group"], "probes": len(g["probes"]),
                        "halves": _tally([p["half"] for p in g["probes"]]),
                        "sections": _tally([p["section_id"] for p in g["probes"]]),
                        "answer_rank": _tally([p["answer_rank"] for p in g["probes"]])}
                       for g in groups]},
    }
    print("=== DRY RUN ===")
    print(json.dumps(summary, indent=1))
    print("=== END DRY RUN ===")
    return 0 if refusal and all(g["probes"] for g in groups) else 2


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
