"""The harness.

Six sections, each answering a question the design says has to be answerable:

  extraction    can it read the material at all
  emphasis      does the depth it predicts match the labels
  retrieval     does the graph buy anything over vectors alone
  faithfulness  does every line hold up against its citation
  coverage      are the syllabus outcomes actually covered
  style         does the output look like the notes

Every number carries its denominator and the thing it was measured on. Where a
number cannot be measured honestly it is reported as not measured, with the
reason, instead of being filled in with a plausible figure.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from notes_after_midterms import retrieve as R
from notes_after_midterms.agents.verifier import verify_claim
from notes_after_midterms.config import Settings
from notes_after_midterms.emphasis import page_count_only_bands, uniform_bands
from notes_after_midterms.ingest.notes import ingest_page
from notes_after_midterms.ingest.ocr.synthetic import SyntheticSidecarRecognizer
from notes_after_midterms.models import Claim, PageSpan, RunTrace
from notes_after_midterms.orchestrator import ingest_all, load_index, load_json, run_section
from notes_after_midterms.storage import Store, now
from notes_after_midterms.style import style_rubric

from .metrics import band_agreement, cer, precision_recall, rate, recall_at_k, wer


def _sections(settings: Settings) -> list[dict]:
    return load_json(settings.fixtures / "book" / "book_manifest.json")["sections"]


# ---------------------------------------------------------------------------
# 1. Extraction
# ---------------------------------------------------------------------------


def eval_extraction(settings: Settings, store: Store) -> dict:
    """Line detection and block typing from pixels, plus a CER self-test.

    The characters on these pages come from the fixture sidecar, so character
    error rate here measures nothing about OCR. It is reported as not measured,
    and the metric itself is exercised in a separate pass with known damage so
    the number is known to move.
    """
    per_page = []
    tp = fp = fn = 0
    block_total = block_ok = 0
    failures = []

    for note in load_json(settings.fixtures / "MANIFEST.json")["notes"]:
        page_id = note["page_id"]
        truth = load_json(settings.fixtures / "notes" / f"{page_id}.json")["lines"]
        blocks = store.note_blocks(page_id)
        matched = 0
        for block in blocks:
            cy = (block.bbox[1] + block.bbox[3]) / 2
            best, best_d = None, 1e9
            for item in truth:
                ty = (item["bbox"][1] + item["bbox"][3]) / 2
                if abs(ty - cy) < best_d:
                    best, best_d = item, abs(ty - cy)
            if best is not None and best_d <= 42:
                matched += 1
                block_total += 1
                if block.block_type == best["block_type"]:
                    block_ok += 1
                elif len(failures) < 12:
                    failures.append({"page": page_id, "predicted": block.block_type,
                                     "labelled": best["block_type"], "text": block.effective_text[:50]})
        tp += matched
        fn += max(0, len(truth) - matched)
        fp += max(0, len(blocks) - matched)
        per_page.append({"page": page_id, "detected": len(blocks), "labelled": len(truth), "matched": matched})

    detection = precision_recall(tp, fp, fn)
    return {
        "line_detection": detection,
        "block_type_agreement": rate(block_ok, block_total),
        "block_type_failures": failures,
        "per_page": per_page,
        "character_error_rate": {
            "measured": False,
            "reason": "characters come from the fixture sidecar, not from a recognition pass on pixels",
            "self_test": _cer_self_test(settings),
        },
        "caveat": "Thresholds for marker and size rules were set on these six pages, so agreement here is an upper bound, not a held-out measurement.",
    }


def _cer_self_test(settings: Settings) -> dict:
    """Feed known damage through the CER machinery so the metric is known to work."""
    store = Store(settings.db_path.parent / "cer-selftest.db")
    trace = RunTrace(run_id="cer-selftest", mode="test", stage="extraction", started_at=now())
    recognizer = SyntheticSidecarRecognizer(noise_rate=0.15)
    scores = []
    for note in load_json(settings.fixtures / "MANIFEST.json")["notes"][:3]:
        page_id = note["page_id"]
        truth = load_json(settings.fixtures / "notes" / f"{page_id}.json")["lines"]
        ingest_page(store, settings.fixtures / "notes" / note["png"], page_id, recognizer, trace, synthetic=True)
        blocks = store.note_blocks(page_id)
        hyp = " ".join(b.effective_text for b in blocks)
        ref = " ".join(t["text"] for t in truth)
        scores.append({"page": page_id, "cer": round(cer(hyp, ref), 3), "wer": round(wer(hyp, ref), 3),
                       "injected_noise": 0.15})
    store.close()
    (settings.db_path.parent / "cer-selftest.db").unlink(missing_ok=True)
    return {"injected_noise_rate": 0.15, "pages": scores,
            "note": "Measured on characters corrupted on purpose; proves the metric responds, not that OCR is accurate."}


# ---------------------------------------------------------------------------
# 2. Emphasis
# ---------------------------------------------------------------------------


def eval_emphasis(settings: Settings, store: Store) -> dict:
    labels = load_json(settings.fixtures / "heldout" / "emphasis_labels.json")["topics"]
    topics = store.topics()
    by_section = {t.section_id: t.band for t in topics if t.section_id}
    sections = _sections(settings)
    section_by_id = {s["section_id"]: s for s in sections}

    label_map = {}
    skipped = []
    for item in labels:
        if item["band"] == "dont_know":
            skipped.append(item["topic_id"])
            continue
        if item["section_id"] and item["section_id"] in by_section:
            label_map[item["topic_id"]] = item["band"]

    predicted = {tid: by_section[labels_by_id["section_id"]] for tid, labels_by_id in
                 ((i["topic_id"], i) for i in labels) if tid in label_map}

    # Baselines over the same labels.
    first_half_topics = [t for t in topics if t.section_id in {s["section_id"] for s in sections if s["half"] == "first"}]
    uniform = uniform_bands(first_half_topics)
    page_only = page_count_only_bands(first_half_topics)
    uniform_pred = {tid: uniform.get(i["section_id"], "standard") for tid, i in
                    ((i["topic_id"], i) for i in labels) if tid in label_map}
    page_pred = {tid: page_only.get(i["section_id"], "standard") for tid, i in
                 ((i["topic_id"], i) for i in labels) if tid in label_map}

    return {
        "full_model": band_agreement(predicted, label_map),
        "baseline_uniform_standard": band_agreement(uniform_pred, label_map),
        "baseline_page_count_only": band_agreement(page_pred, label_map),
        "abstained_labels": skipped,
        "coverage": rate(len(label_map), len([l for l in labels if l["band"] != "dont_know"])),
        "section_bands": {t.section_id: {"band": t.band, "reason": t.band_reason} for t in topics},
        "coarseness": (
            "Several labels share one section, so every topic in a section receives the same "
            "predicted band. The fixture supports a section-level measurement, not a topic-level one."
        ),
        "transfer_note": "Second-half sections receive a transferred band only when two earlier observations agree; otherwise standard with a reason.",
    }


# ---------------------------------------------------------------------------
# 3. Retrieval
# ---------------------------------------------------------------------------


def eval_retrieval(settings: Settings, store: Store) -> dict:
    index, embedder = load_index(store, settings)
    prompts = load_json(settings.fixtures / "retrieval_prompts.json")["prompts"]
    modes = ["dense", "hybrid", "graph"]
    per_mode = {m: {"single_hits": 0, "single_n": 0, "cross_all_hits": 0, "cross_n": 0,
                    "cross_any_hits": 0, "graph_spans": 0, "tokens": []} for m in modes}
    rows = []

    for prompt in prompts:
        row = {"prompt_id": prompt["prompt_id"], "kind": prompt["kind"], "query": prompt["query"]}
        for mode in modes:
            result = R.retrieve(store, index, prompt["query"], mode=mode, top_k=6, sections=None)
            pages = [s.page_index for s in result["spans"]]
            hit = recall_at_k(pages, prompt["gold_pages"], 6)
            stats = per_mode[mode]
            stats["tokens"].append(result["tokens"])
            stats["graph_spans"] += len(result["graph_trail"])
            if prompt["kind"] == "single":
                stats["single_n"] += 1
                stats["single_hits"] += int(hit["hit"])
            else:
                stats["cross_n"] += 1
                stats["cross_all_hits"] += int(hit["all_hit"])
                stats["cross_any_hits"] += int(hit["hit"])
            row[mode] = {"pages": pages, "any_hit": hit["hit"], "all_hit": hit["all_hit"],
                         "tokens": result["tokens"], "graph_spans": len(result["graph_trail"])}
        rows.append(row)

    summary = {}
    for mode, s in per_mode.items():
        summary[mode] = {
            "single_page_recall": rate(s["single_hits"], s["single_n"]),
            "cross_section_all_pages_recall": rate(s["cross_all_hits"], s["cross_n"]),
            "cross_section_any_page_recall": rate(s["cross_any_hits"], s["cross_n"]),
            "graph_spans_added": s["graph_spans"],
            "mean_evidence_tokens": round(sum(s["tokens"]) / len(s["tokens"]), 1) if s["tokens"] else 0,
        }

    gain = summary["graph"]["cross_section_all_pages_recall"]["n"] - summary["hybrid"]["cross_section_all_pages_recall"]["n"]
    return {
        "embedder": embedder,
        "prompts": len(prompts),
        "single_page_prompts": per_mode["hybrid"]["single_n"],
        "cross_section_prompts": per_mode["hybrid"]["cross_n"],
        "modes": summary,
        "graph_gain_cross_section_all_pages": gain,
        "per_prompt": rows,
        "note": "All modes use top-6 and the same evidence token cap. The graph may take at most two slots.",
    }


# ---------------------------------------------------------------------------
# 4. Faithfulness
# ---------------------------------------------------------------------------


def eval_faithfulness(settings: Settings, store: Store) -> dict:
    sections = [s["section_id"] for s in _sections(settings) if s["half"] == "second"]
    out = {}
    for writer in ["extractive", "naive"]:
        claims = supported = withheld = repaired = 0
        first_pass_failures = 0
        first_pass_reasons = {}
        lines = 0
        for section in sections:
            result = run_section(settings, section, writer_name=writer, mode="hybrid", save=False)
            lines += result["lines"]
            claims += result["claims"]
            supported += result["supported"]
            withheld += len(result["withheld"])
            repaired += len(result.get("repaired", []))
            for rep in result.get("repaired", []):
                first_pass_failures += 1
                first_pass_reasons[rep["first_pass_verdict"]] = first_pass_reasons.get(rep["first_pass_verdict"], 0) + 1
            for w in result["withheld"]:
                first_pass_failures += 1
                first_pass_reasons[w["verdict"]] = first_pass_reasons.get(w["verdict"], 0) + 1
        total = claims + withheld
        out[writer] = {
            "sections": len(sections),
            "rendered_lines": lines,
            "claims_checked": total,
            "first_pass_supported": total - first_pass_failures,
            "first_pass_supported_rate": rate(total - first_pass_failures, total),
            "first_pass_failure_reasons": first_pass_reasons,
            "repaired": repaired,
            "withheld": withheld,
            "supported_after_repair": supported,
            "supported_after_repair_rate": rate(supported, claims),
            "note": "A repair replaces a failed line with its exact quote, so a repaired line is faithful but is not evidence that the writer was.",
        }

    audit = load_json(settings.fixtures / "heldout" / "claim_audit.json")["pairs"]
    agree = 0
    disagreements = []
    for item in audit:
        span = PageSpan("span-audit", "doc-audit", 0, 1, None, item["section_id"], ["audit"], 0, len(item["quote"]),
                        item["quote"], 10)
        verdict = verify_claim(Claim("c-audit", "b-audit", item["claim"], "span-audit", item["quote"]), span, {"span-audit"})
        if verdict.verdict == item["label"]:
            agree += 1
        else:
            disagreements.append({"audit_id": item["audit_id"], "human": item["label"], "checker": verdict.verdict,
                                  "reason": verdict.reason})
    # A wrong citation is the failure a repair cannot rescue. This probes the
    # withhold path directly instead of assuming it works.
    probe_total = probe_caught = 0
    for section in sections[:1]:
        result = run_section(settings, section, writer_name="extractive", mode="hybrid", save=False)
        spans = [sp for sp in store.spans_for_section(section) if sp.text and not sp.text[:1].isdigit()]
        if len(spans) < 2:
            continue
        from notes_after_midterms.agents.verifier import verify_blocks as _vb
        from notes_after_midterms.models import Claim as _C, DraftBlock as _D
        for a, b in zip(spans, spans[1:]):
            block = _D("probe", "bullet", 1, "probe line",
                       [_C("probe-claim", "probe", "probe line", b.span_id, a.text)])
            _, verdicts, withheld, repaired = _vb([block], store, store.span_ids())
            probe_total += 1
            probe_caught += int(len(withheld) == 1 and withheld[0]["verdict"] == "unsupported_source" and not repaired)
    out["bad_citation_probe"] = {
        "cases": probe_total,
        "caught_and_withheld": probe_caught,
        "note": "Quote taken from one span, span id pointing at another. Repair keeps the bad id, so the line must be withheld.",
    }

    out["checker_vs_human"] = {
        "agreement": rate(agree, len(audit)),
        "disagreements": disagreements,
        "caveat": "The audit pairs and the checker were written in the same session. This is a consistency check, not independent validation.",
    }
    return out


# ---------------------------------------------------------------------------
# 5. Coverage
# ---------------------------------------------------------------------------


def eval_coverage(settings: Settings, store: Store) -> dict:
    outcomes = load_json(settings.fixtures / "syllabus" / "syllabus.json")["outcomes"]
    second = [o for o in outcomes if o["half"] == "second"]
    covered, detail = 0, []
    for outcome in second:
        result = run_section(settings, outcome["section_id"], writer_name="extractive", mode="hybrid", save=False)
        text = result["markdown"].lower()
        words = [w for w in "".join(c if c.isalnum() else " " for c in outcome["text"].lower()).split() if len(w) > 4]
        hits = sum(1 for w in words if w in text)
        is_covered = hits >= max(2, len(words) // 2)
        covered += int(is_covered)
        detail.append({"outcome_id": outcome["outcome_id"], "section": outcome["section_id"],
                       "covered": is_covered, "keyword_hits": hits, "keywords": len(words)})
    return {
        "outcomes_total": len(second),
        "covered": covered,
        "coverage_rate": rate(covered, len(second)),
        "detail": detail,
        "note": "Coverage is checked by keyword presence in the rendered section, which is a weak proxy for a human reading it.",
    }


# ---------------------------------------------------------------------------
# 6. Style
# ---------------------------------------------------------------------------


def eval_style(settings: Settings, store: Store) -> dict:
    profile = store.latest_style_profile()
    reference = load_json(settings.fixtures / "heldout" / "style_reference.json")
    if profile is None:
        return {"measured": False, "reason": "no style profile"}
    rubric = style_rubric(profile, reference)
    return {"measured": True, "profile": profile.__dict__, "reference": reference, "rubric": rubric,
            "note": "Only structural items are scored. A blind preference test needs a person and is not measured here."}


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------


def run_harness(settings: Settings, out_dir: Path | None = None) -> dict:
    settings.ensure_dirs()
    ingest_summary = ingest_all(settings)
    store = Store(settings.db_path)

    report = {
        "run_date": date.today().isoformat(),
        "fixtures": "synthetic, authored for this repo",
        "embedder": ingest_summary["embedder"],
        "ocr_path": "synthetic-sidecar (characters) + pixel layout",
        "extraction": eval_extraction(settings, store),
        "emphasis": eval_emphasis(settings, store),
        "retrieval": eval_retrieval(settings, store),
        "faithfulness": eval_faithfulness(settings, store),
        "coverage": eval_coverage(settings, store),
        "style": eval_style(settings, store),
    }
    report["summary_text"] = summary_text(report)

    out = out_dir or (settings.runs_dir / f"eval-{report['run_date']}")
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    (out / "report.md").write_text(summary_text(report) + "\n")
    write_csv(report, out / "report.csv")
    (out / "report.html").write_text(html_report(report))
    report["report_dir"] = str(out)
    store.close()
    return report


def summary_text(report: dict) -> str:
    e, m, r, f, c, s = (report["extraction"], report["emphasis"], report["retrieval"],
                        report["faithfulness"], report["coverage"], report["style"])
    lines = [
        f"# Evaluation report, {report['run_date']}",
        "",
        f"Fixtures: {report['fixtures']}. Embedder: {report['embedder']}. Characters: {report['ocr_path']}.",
        "",
        "## Extraction",
        f"- line detection precision {e['line_detection']['precision']}, recall {e['line_detection']['recall']} "
        f"(tp {e['line_detection']['tp']}, fp {e['line_detection']['fp']}, fn {e['line_detection']['fn']})",
        f"- block-type agreement {e['block_type_agreement']['value']} ({e['block_type_agreement']['n']}/{e['block_type_agreement']['d']})",
        f"- character error rate: not measured. {e['character_error_rate']['reason']}",
        f"- CER machinery self-test at {e['character_error_rate']['self_test']['injected_noise_rate']} injected noise: "
        + ", ".join(f"{p['page']} {p['cer']}" for p in e['character_error_rate']['self_test']['pages']),
        f"- {e['caveat']}",
        "",
        "## Emphasis",
        f"- full model exact band agreement {m['full_model']['exact_rate']} ({m['full_model']['exact']}/{m['full_model']['scored']})",
        f"- uniform-standard baseline {m['baseline_uniform_standard']['exact_rate']} ({m['baseline_uniform_standard']['exact']}/{m['baseline_uniform_standard']['scored']})",
        f"- page-count-only baseline {m['baseline_page_count_only']['exact_rate']} ({m['baseline_page_count_only']['exact']}/{m['baseline_page_count_only']['scored']})",
        f"- abstained labels: {', '.join(m['abstained_labels']) or 'none'}",
        f"- {m['coarseness']}",
        "",
        "## Retrieval",
        f"- {r['prompts']} prompts: {r['single_page_prompts']} single-page, {r['cross_section_prompts']} cross-section",
    ]
    for mode, stats in r["modes"].items():
        lines.append(
            f"- {mode}: single-page recall {stats['single_page_recall']['value']} "
            f"({stats['single_page_recall']['n']}/{stats['single_page_recall']['d']}), "
            f"cross all-pages recall {stats['cross_section_all_pages_recall']['value']} "
            f"({stats['cross_section_all_pages_recall']['n']}/{stats['cross_section_all_pages_recall']['d']}), "
            f"graph spans added {stats['graph_spans_added']}, mean tokens {stats['mean_evidence_tokens']}"
        )
    lines += [
        f"- graph gain over hybrid on cross-section all-pages recall: {r['graph_gain_cross_section_all_pages']} cases",
        "",
        "## Faithfulness",
    ]
    for writer in ["extractive", "naive"]:
        w = f[writer]
        lines.append(
            f"- {writer}: first pass {w['first_pass_supported']}/{w['claims_checked']} supported "
            f"({w['first_pass_supported_rate']['value']}); {w['repaired']} repaired, {w['withheld']} withheld; "
            f"after repair {w['supported_after_repair']}/{w['claims_checked']} supported "
            f"({w['supported_after_repair_rate']['value']})"
        )
        if w["first_pass_failure_reasons"]:
            lines.append(f"  - first-pass failure reasons: {w['first_pass_failure_reasons']}")
    probe = f["bad_citation_probe"]
    lines.append(f"- bad-citation probe: {probe['caught_and_withheld']}/{probe['cases']} wrong citations caught and withheld")
    lines += [
        f"- evidence checker vs hand labels: {f['checker_vs_human']['agreement']['value']} "
        f"({f['checker_vs_human']['agreement']['n']}/{f['checker_vs_human']['agreement']['d']}). "
        f"{f['checker_vs_human']['caveat']}",
        "",
        "## Coverage",
        f"- {c['covered']}/{c['outcomes_total']} second-half syllabus outcomes covered ({c['coverage_rate']['value']})",
        f"- {c['note']}",
        "",
        "## Style",
    ]
    if s.get("measured"):
        lines.append(f"- rubric score {s['rubric']['score']} over {s['rubric']['scored_items']} structural items")
        lines.append(f"- unscored: {', '.join(s['rubric']['unscored'])}")
    else:
        lines.append(f"- not measured: {s.get('reason')}")
    return "\n".join(lines)


def write_csv(report: dict, path: Path) -> None:
    rows = [("section", "metric", "numerator", "denominator", "value")]
    e = report["extraction"]
    rows.append(("extraction", "block_type_agreement", e["block_type_agreement"]["n"], e["block_type_agreement"]["d"], e["block_type_agreement"]["value"]))
    rows.append(("extraction", "line_precision", e["line_detection"]["tp"], e["line_detection"]["tp"] + e["line_detection"]["fp"], e["line_detection"]["precision"]))
    rows.append(("extraction", "line_recall", e["line_detection"]["tp"], e["line_detection"]["tp"] + e["line_detection"]["fn"], e["line_detection"]["recall"]))
    m = report["emphasis"]
    for name in ["full_model", "baseline_uniform_standard", "baseline_page_count_only"]:
        rows.append(("emphasis", name, m[name]["exact"], m[name]["scored"], m[name]["exact_rate"]))
    r = report["retrieval"]
    for mode, stats in r["modes"].items():
        rows.append(("retrieval", f"{mode}_single_recall", stats["single_page_recall"]["n"], stats["single_page_recall"]["d"], stats["single_page_recall"]["value"]))
        rows.append(("retrieval", f"{mode}_cross_all_recall", stats["cross_section_all_pages_recall"]["n"], stats["cross_section_all_pages_recall"]["d"], stats["cross_section_all_pages_recall"]["value"]))
    for writer in ["extractive", "naive"]:
        w = report["faithfulness"][writer]
        rows.append(("faithfulness", f"{writer}_first_pass_supported", w["first_pass_supported"], w["claims_checked"], w["first_pass_supported_rate"]["value"]))
        rows.append(("faithfulness", f"{writer}_withheld", w["withheld"], w["claims_checked"], None))
    rows.append(("faithfulness", "checker_vs_human", report["faithfulness"]["checker_vs_human"]["agreement"]["n"],
                 report["faithfulness"]["checker_vs_human"]["agreement"]["d"],
                 report["faithfulness"]["checker_vs_human"]["agreement"]["value"]))
    c = report["coverage"]
    rows.append(("coverage", "outcomes_covered", c["covered"], c["outcomes_total"], c["coverage_rate"]["value"]))
    if report["style"].get("measured"):
        rows.append(("style", "rubric", report["style"]["rubric"]["score"], report["style"]["rubric"]["scored_items"],
                     report["style"]["rubric"]["score"]))
    path.write_text("\n".join(",".join(str(x) for x in row) for row in rows) + "\n")


def html_report(report: dict) -> str:
    import html as h

    body = h.escape(summary_text(report)).replace("\n", "<br>")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Evaluation report {report['run_date']}</title>
<style>body{{font:14px/1.6 -apple-system,Segoe UI,Roboto,sans-serif;max-width:900px;margin:40px auto;padding:0 20px;color:#1c2234}}
pre{{white-space:pre-wrap}}</style></head><body><pre>{body}</pre></body></html>"""
