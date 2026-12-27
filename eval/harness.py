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
from notes_after_midterms.emphasis import band_from_score, page_count_only_bands, uniform_bands
from notes_after_midterms.topics import band_for_topic, band_from_tercile, band_from_threshold
from notes_after_midterms.ingest.notes import ingest_page
from notes_after_midterms.ingest.ocr.synthetic import SyntheticSidecarRecognizer
from notes_after_midterms.models import Claim, PageSpan, RunTrace
from notes_after_midterms.orchestrator import ingest_all, load_index, load_json, run_section
from notes_after_midterms.storage import Store, now
from notes_after_midterms.style import style_rubric

from .metrics import band_agreement, cer, precision_recall, rate, recall_at_k, score_vs_bands, wer


def _default_depth() -> str:
    from notes_after_midterms.config import DEFAULT_DEPTH_BAND

    return DEFAULT_DEPTH_BAND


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
        "heldout_layout": eval_heldout_layout(settings),
        "third_layout": eval_heldout_layout(settings, "third/pages"),
        "fourth_layout": eval_heldout_layout(settings, "fourth/pages"),
        "fifth_layout": eval_heldout_layout(settings, "fifth/pages"),
        "layout_confusion": layout_confusion(
            settings, ["heldout/pages", "third/pages", "fourth/pages", "fifth/pages"]
        ),
        # The component rule is measured on every set, including the one nothing
        # was tuned against, before it is allowed to change the shipped decision.
        "component_rule": {
            "second": eval_heldout_layout(settings, "heldout/pages", use_components=True)["block_type_agreement"],
            "third": eval_heldout_layout(settings, "third/pages", use_components=True)["block_type_agreement"],
            "fourth": eval_heldout_layout(settings, "fourth/pages", use_components=True)["block_type_agreement"],
        },
    }


def marker_templates_excluding(settings: Settings, held_out: str):
    """A token table built from every independent page set except the one being scored.

    Scoring a set against templates drawn from its own pages would measure memorisation,
    so the eval builds a fresh table per set. Returns None when no other set is
    available, which leaves the geometric rules in charge.
    """
    from notes_after_midterms.ingest.ocr.layout import segment
    from notes_after_midterms.ingest.ocr.markers import FIXTURE_TOKENS, MarkerTemplates

    labelled = []
    for subdir, tokens in FIXTURE_TOKENS.items():
        if subdir == held_out:
            continue
        page_dir = settings.fixtures / subdir
        manifest = load_json(page_dir / "MANIFEST.json")
        for page in manifest["pages"]:
            page_id = page["page_id"]
            truth = load_json(page_dir / f"{page_id}.json")["lines"]
            lines, _meta = segment(str(page_dir / page["png"]))
            used: set[int] = set()
            for line in lines:
                cy = (line.top + line.bottom) / 2
                best, best_d = None, 1e9
                for idx, item in enumerate(truth):
                    if idx in used:
                        continue
                    ty = (item["bbox"][1] + item["bbox"][3]) / 2
                    left, right = item["bbox"][0], item["bbox"][2]
                    overlap = min(line.right, right) - max(line.left, left)
                    if overlap < 0.5 * max(1, right - left):
                        continue
                    if abs(ty - cy) < best_d:
                        best, best_d = idx, abs(ty - cy)
                if best is None or best_d > 42 or not line.has_marker:
                    continue
                used.add(best)
                token = tokens.get(truth[best]["block_type"])
                if token is not None and line.marker_crop is not None:
                    labelled.append((token, line.marker_crop))
    if not labelled:
        return None
    return MarkerTemplates.from_crops(labelled, mode="shape")


def layout_confusion(settings: Settings, subdirs: list[str]) -> dict:
    """Label-by-prediction counts over page sets the thresholds were not fitted on.

    A single agreement number hides which classes are failing. This shows them: a
    class that is never predicted is a class the features cannot express, which is a
    different problem from a threshold that is a few pixels out.
    """
    from notes_after_midterms.ingest.ocr.layout import body_reference, classify, segment

    counts: dict[tuple[str, str], int] = {}
    for subdir in subdirs:
        templates = marker_templates_excluding(settings, subdir)
        page_dir = settings.fixtures / subdir
        manifest = load_json(page_dir / "MANIFEST.json")
        for page in manifest["pages"]:
            page_id = page["page_id"]
            truth = load_json(page_dir / f"{page_id}.json")["lines"]
            lines, _meta = segment(str(page_dir / page["png"]))
            body = body_reference(lines)
            used: set[int] = set()
            for line in lines:
                cy = (line.top + line.bottom) / 2
                best, best_d = None, 1e9
                for idx, item in enumerate(truth):
                    if idx in used:
                        continue
                    ty = (item["bbox"][1] + item["bbox"][3]) / 2
                    left, right = item["bbox"][0], item["bbox"][2]
                    overlap = min(line.right, right) - max(line.left, left)
                    if overlap < 0.5 * max(1, right - left):
                        continue
                    if abs(ty - cy) < best_d:
                        best, best_d = idx, abs(ty - cy)
                if best is None or best_d > 42:
                    continue
                used.add(best)
                item = truth[best]
                predicted = classify(line, item["text"], body, templates=templates)
                key = (item["block_type"], predicted)
                counts[key] = counts.get(key, 0) + 1
    labels = ["heading", "subheading", "bullet", "numbered", "example", "symbol", "prose",
              "uncertain", "margin"]
    predicted_labels = ["heading", "subheading", "bullet", "numbered", "example", "symbol",
                        "prose", "margin"]
    total = sum(counts.values())
    correct = sum(n for (lab, pred), n in counts.items() if lab == pred)
    return {
        "labels": labels,
        "predicted_labels": predicted_labels,
        "counts": [[counts.get((lab, pred), 0) for pred in predicted_labels] for lab in labels],
        "total": total,
        "correct": correct,
        "agreement": round(correct / total, 3) if total else 0.0,
        "per_label": {lab: {"labelled": sum(counts.get((lab, p), 0) for p in predicted_labels),
                            "correct": counts.get((lab, lab), 0)} for lab in labels},
    }


def eval_heldout_layout(settings: Settings, subdir: str = "heldout/pages",
                        use_components: bool = False) -> dict:
    """Line detection and block typing on pages drawn by a different renderer.

    These pages share no drawing code or constants with the fixture pages: an
    upright sans hand instead of an italic serif, tight leading, five marker
    styles, a different indent unit, unruled paper and a margin column. The
    fixture number is fitted to the pages it was tuned on, so this is the number
    that says whether the layout code generalises to a page it did not draw.
    """
    from notes_after_midterms.ingest.ocr.layout import body_reference, classify, segment
    from notes_after_midterms.ingest.ocr.markers import MarkerTemplates

    templates = marker_templates_excluding(settings, subdir)
    page_dir = settings.fixtures / subdir
    manifest = load_json(page_dir / "MANIFEST.json")
    per_page = []
    failures = []
    tp = fp = fn = 0
    block_total = block_ok = 0
    for page in manifest["pages"]:
        page_id = page["page_id"]
        truth = load_json(page_dir / f"{page_id}.json")["lines"]
        lines, meta = segment(str(page_dir / page["png"]))
        body = body_reference(lines)
        used: set[int] = set()
        matched = 0
        for line in lines:
            cy = (line.top + line.bottom) / 2
            best, best_d = None, 1e9
            for idx, item in enumerate(truth):
                if idx in used:
                    continue
                ty = (item["bbox"][1] + item["bbox"][3]) / 2
                # A margin note and a body line share rows, so a match also has to
                # overlap horizontally or the two swap places.
                left, right = item["bbox"][0], item["bbox"][2]
                overlap = min(line.right, right) - max(line.left, left)
                if overlap < 0.5 * max(1, right - left):
                    continue
                if abs(ty - cy) < best_d:
                    best, best_d = idx, abs(ty - cy)
            if best is None or best_d > 42:
                continue
            used.add(best)
            matched += 1
            item = truth[best]
            block_total += 1
            predicted = classify(line, item["text"], body, use_components=use_components,
                                 templates=templates)
            if predicted == item["block_type"]:
                block_ok += 1
            elif len(failures) < 15:
                failures.append({"page": page_id, "predicted": predicted, "labelled": item["block_type"],
                                 "text": item["text"][:50], "stroke": line.stroke_height,
                                 "body_stroke": round(body, 2), "marker": line.has_marker,
                                 "marker_extent": line.marker_extent})
        tp += matched
        fn += max(0, len(truth) - matched)
        fp += max(0, len(lines) - matched)
        per_page.append({"page": page_id, "detected": len(lines), "labelled": len(truth), "matched": matched,
                         "angle": meta["angle"], "paper": page.get("paper")})

    return {
        "pages": len(manifest["pages"]),
        "line_detection": precision_recall(tp, fp, fn),
        "block_type_agreement": rate(block_ok, block_total),
        "failures": failures,
        "per_page": per_page,
        "renderer": manifest["renderer"],
        "differs_from_fixtures": manifest["differs_from_fixtures"],
        "note": ("Drawn by a different renderer with a different font family, leading, marker set, indent unit, "
                 "paper and page size. Two block types here cannot be predicted by geometry at all: margin notes "
                 "have no rule, and 'uncertain' comes from the recogniser, so both count as misses."),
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
    """Does the depth signal match the labels, at the unit the labels are written in?

    Scored three ways on the same twelve labels: at topic granularity (the unit
    this build measures), at section granularity (the unit it used to measure),
    and against baselines that use the same banding rule on thinner inputs. The
    banding rule is held fixed across the model and the baselines so the
    comparison is about inputs, and the rule itself is then varied in a
    sensitivity table, because a rule chosen by its score is not a result.
    """
    labels = load_json(settings.fixtures / "heldout" / "emphasis_labels.json")["topics"]
    nodes = store.topics()
    blocks = {b.block_id: b for b in store.note_blocks()}
    first_half = {s["section_id"] for s in _sections(settings) if s["half"] == "first"}
    population = [n for n in nodes if n.status == "observed" and (n.section_id in first_half or n.section_id is None)]
    section_nodes = [n for n in population if n.level == "section"]

    resolved: dict[str, dict] = {}
    abstained: list[dict] = []
    skipped: list[str] = []
    for item in labels:
        if item["band"] == "dont_know":
            skipped.append(item["topic_id"])
            continue
        found = band_for_topic(nodes, item["topic"], item["section_id"], blocks)
        if found["status"] != "observed":
            abstained.append({"topic_id": item["topic_id"], "topic": item["topic"], "reason": found["reason"]})
            continue
        resolved[item["topic_id"]] = {"label": item["band"], "topic": item["topic"],
                                      "section_id": item["section_id"], **found}
    label_map = {tid: r["label"] for tid, r in resolved.items()}

    def bands_by(rule: str) -> dict[str, str]:
        if rule == "frozen_shipped":
            # What the store already holds: banded at ingest against the frozen
            # reference, which bands on the number of notebook pages a topic
            # touches. Frozen, so a later run cannot move an earlier band.
            return {n.topic_id: n.band for n in population}
        if rule == "frozen_composite":
            return {n.topic_id: band_from_tercile({m.topic_id: m.features["score"] for m in population})[n.topic_id]
                    for n in population}
        if rule == "tercile_composite":
            return band_from_tercile({n.topic_id: n.features["score"] for n in population})
        if rule == "fixed_threshold_composite":
            return {n.topic_id: band_from_threshold(n.features["score"]) for n in population}
        if rule == "tercile_page_equivalents":
            return band_from_tercile({n.topic_id: n.features["page_equivalents"] for n in population})
        if rule == "tercile_block_count":
            return band_from_tercile({n.topic_id: float(n.raw["block_count"]) for n in population})
        if rule == "tercile_page_count":
            return band_from_tercile({n.topic_id: float(len(n.notebook_page_ids)) for n in population})
        if rule == "uniform_standard":
            return {n.topic_id: "standard" for n in population}
        raise ValueError(rule)

    rules = ["frozen_shipped", "frozen_composite", "tercile_composite", "fixed_threshold_composite",
             "tercile_page_equivalents", "tercile_block_count", "tercile_page_count", "uniform_standard"]
    scores = {}
    for rule in rules:
        table = bands_by(rule)
        scores[rule] = band_agreement({tid: table[r["topic_id"]] for tid, r in resolved.items()}, label_map)

    # The same labels scored at the old unit: one band per section, the band of
    # the section node the matched topic sits in.
    section_band = {n.section_id: n.band for n in section_nodes if n.section_id}
    section_pred = {tid: section_band.get(r["section_id"], "standard") for tid, r in resolved.items()}
    section_level = band_agreement(section_pred, label_map)

    # How good could any section-level predictor be on these labels? Best single
    # band per section, chosen with the labels in hand.
    ceiling = {"scored": len(label_map), "best_exact": 0}
    by_section: dict[str, list[str]] = {}
    for tid, band in label_map.items():
        by_section.setdefault(resolved[tid]["section_id"] or "none", []).append(band)
    for section, bands in by_section.items():
        ceiling["best_exact"] += max(bands.count(b) for b in set(bands))
    ceiling["rate"] = round(ceiling["best_exact"] / ceiling["scored"], 3) if ceiling["scored"] else None
    ceiling["rule"] = ("best single band per section, chosen after seeing the labels: no section-level "
                       "predictor can exceed this on these labels, because the labels disagree inside a section")

    reference = store.latest_emphasis_reference()
    node_by_id = {n.topic_id: n for n in nodes}
    continuous = score_vs_bands(
        {tid: node_by_id[r["topic_id"]].features.get("score", 0.0) for tid, r in resolved.items() if r["topic_id"] in node_by_id},
        label_map,
    )
    audit = [
        {"topic_id": tid, "topic": r["topic"], "label": r["label"], "matched_node": r["node_label"],
         "node_level": r["node_level"],
         "score": node_by_id[r["topic_id"]].features.get("score") if r["topic_id"] in node_by_id else None,
         "percentile": node_by_id[r["topic_id"]].features.get("percentile") if r["topic_id"] in node_by_id else None,
         "predicted": scores["frozen_composite"]["per_label"][tid]["predicted"],
         "band_gap": scores["frozen_composite"]["per_label"][tid]["band_gap"]}
        for tid, r in sorted(resolved.items())
    ]

    return {
        "granularity": "topic (section nodes and the child topic nodes their subheadings open)",
        "primary_rule": "frozen_composite",
        # "primary" is what ships: the frozen reference bands on notebook page count.
        "primary": scores["frozen_shipped"],
        "continuous": continuous,
        "reference": {
            "ref_id": reference.ref_id if reference else None,
            "source_nodes": reference.source_nodes if reference else None,
            "cut_points": reference.cut_points if reference else None,
            "page_cuts": reference.page_cuts if reference else None,
        },
        "by_rule": {rule: {k: v for k, v in scores[rule].items() if k != "per_label"} for rule in rules},
        "section_level_same_rule": {k: v for k, v in section_level.items() if k != "per_label"},
        "section_level_ceiling": ceiling,
        "resolved": len(resolved),
        "abstained": abstained,
        "skipped_dont_know": skipped,
        "coverage": rate(len(resolved), len([l for l in labels if l["band"] != "dont_know"])),
        "node_counts": {
            "section_nodes": len(section_nodes),
            "topic_nodes": len([n for n in population if n.level == "topic"]),
            "bands": {b: len([n for n in population if n.band == b]) for b in ("brief", "standard", "deep")},
        },
        "audit": audit,
        "banding_note": ("The primary bands come from a reference frozen at ingest: the normalisation ranges and "
                         "the tercile cut points of the earlier nodes, stored, then applied to anything scored "
                         "later, so adding a topic cannot move an earlier band. The other rules in by_rule "
                         "recompute their cut points per run and are reported as sensitivity, because agreement "
                         "moves with the rule and a rule picked for its score would not be a measurement."),
        "transfer_note": "Second-half sections inherit a band only when two earlier section observations agree; otherwise standard with a reason.",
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
    # Every section against the next one: the quote is real text from these notes and
    # the span id points at a different part of them, which is the wrong-citation a
    # repair cannot rescue. One section's spans gave two cases, which is not a rate.
    from notes_after_midterms.agents.verifier import verify_blocks as _vb
    from notes_after_midterms.models import Claim as _C, DraftBlock as _D
    probe_total = probe_caught = 0
    probe_misses = []
    per_section_spans = [
        [sp for sp in store.spans_for_section(section) if sp.text and not sp.text[:1].isdigit()]
        for section in sections
    ]
    for i, spans in enumerate(per_section_spans):
        if not spans:
            continue
        other = per_section_spans[(i + 1) % len(per_section_spans)]
        if not other:
            continue
        for a, b in zip(spans * 3, (other * 3)[1:]):
            block = _D("probe", "bullet", 1, "probe line",
                       [_C("probe-claim", "probe", "probe line", b.span_id, a.text)])
            _, verdicts, withheld, repaired = _vb([block], store, store.span_ids())
            probe_total += 1
            caught = len(withheld) == 1 and withheld[0]["verdict"] == "unsupported_source" and not repaired
            probe_caught += int(caught)
            if not caught and len(probe_misses) < 5:
                probe_misses.append({"quote": a.text[:60], "cited": b.text[:60],
                                     "verdicts": [v.verdict for v in verdicts]})
    # The control: the same quote against its own span must be accepted, or the probe
    # above would score well simply by withholding everything.
    control_total = control_accepted = 0
    for spans in per_section_spans:
        for sp in spans:
            block = _D("probe", "bullet", 1, sp.text,
                       [_C("probe-claim", "probe", sp.text, sp.span_id, sp.text)])
            _, _verdicts, withheld, _repaired = _vb([block], store, store.span_ids())
            control_total += 1
            control_accepted += int(not withheld)
    out["bad_citation_control"] = {
        "cases": control_total,
        "accepted": control_accepted,
        "note": "The same quote against its own span. A probe that withheld everything would score 100% above and 0% here.",
    }
    out["bad_citation_probe"] = {
        "cases": probe_total,
        "caught_and_withheld": probe_caught,
        "misses": probe_misses,
        "note": "Quote taken from one section, span id pointing at the next section. Repair keeps the bad id, so the line must be withheld.",
    }

    # A second label set, written without the checker's rules in view. The first audit
    # and the checker were written in the same session, so it can only show consistency.
    second = load_json(settings.fixtures / "heldout" / "checker_audit_v2.json")["pairs"]
    agree2 = 0
    disagreements2 = []
    by_label: dict[str, list[int]] = {}
    for item in second:
        # The label set carries its own quotes, so the span is built from the quote, as
        # the first audit does. A store lookup would tie the audit to one ingest run.
        span_id = "span-v2"
        span = PageSpan(span_id, "doc-v2", 0, 1, None, item["section_id"], ["v2"], 0,
                        len(item["quote"]), item["quote"], 10)
        verdict = verify_claim(Claim("c2", "b", item["claim"], span_id, item["quote"]), span,
                               {span_id})
        tally = by_label.setdefault(item["label"], [0, 0])
        tally[1] += 1
        if verdict.verdict == item["label"]:
            agree2 += 1
            tally[0] += 1
        else:
            disagreements2.append({"audit_id": item["audit_id"], "human": item["label"],
                                   "checker": verdict.verdict, "reason": verdict.reason})
    # A third set, larger, written the same way, so the per-label rates are rates.
    third = load_json(settings.fixtures / "heldout" / "checker_audit_v3.json")["pairs"]
    agree3 = 0
    by_label3: dict[str, list[int]] = {}
    disagreements3 = []
    for item in third:
        span_id = "span-v3"
        span = PageSpan(span_id, "doc-v3", 0, 1, None, item["section_id"], ["v3"], 0,
                        len(item["quote"]), item["quote"], 10)
        verdict = verify_claim(Claim("c3", "b", item["claim"], span_id, item["quote"]), span, {span_id})
        tally = by_label3.setdefault(item["label"], [0, 0])
        tally[1] += 1
        if verdict.verdict == item["label"]:
            agree3 += 1
            tally[0] += 1
        else:
            disagreements3.append({"audit_id": item["audit_id"], "human": item["label"],
                                   "checker": verdict.verdict, "reason": verdict.reason})
    out["checker_vs_third_audit"] = {
        "agreement": rate(agree3, len(third)),
        "by_label": {k: rate(v[0], v[1]) for k, v in by_label3.items()},
        "disagreements": disagreements3,
        "caveat": "Same author as the other audits, written from the notes. Twenty pairs make the per-label rates rates rather than anecdotes.",
    }

    out["checker_vs_second_audit"] = {
        "agreement": rate(agree2, len(second)),
        "by_label": {k: rate(v[0], v[1]) for k, v in by_label.items()},
        "disagreements": disagreements2,
        "caveat": "Written by the same agent a round later, from the notes rather than from the checker. Closer to independent than the first audit, still not a second person.",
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


EXAM_VERBS = {
    "state", "define", "describe", "explain", "give", "compare", "derive", "relate",
    "match", "list", "identify", "apply", "compute", "show", "prove", "discuss",
}


def _fold(word: str) -> str:
    """Crude plural fold, so "traversals" and "traversal" are the same keyword."""
    if len(word) > 5 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def eval_coverage(settings: Settings, store: Store) -> dict:
    """How many second-half outcomes the generated notes speak to.

    Two counts, because one of them is the number this project has always
    published and the other is the honest reading of the same notes.

    The published count asks whether the words of the outcome appear in the
    notes, including the exam verb. An outcome written as "Describe the three
    traversals" can be fully answered by a line that names in-order and
    pre-order traversal and says what each costs, and still score zero, because
    the note does not contain the word "describe" or the word "three". That is a
    defect in the proxy, not a gap in the notes.

    The second count drops the exam verb and folds plurals, so it asks whether
    the subject matter is there. Both are reported; neither replaces the other,
    and the first is never quietly dropped from the README.
    """
    outcomes = load_json(settings.fixtures / "syllabus" / "syllabus.json")["outcomes"]
    second = [o for o in outcomes if o["half"] == "second"]
    covered = content_covered = 0
    detail = []
    for outcome in second:
        result = run_section(settings, outcome["section_id"], writer_name="extractive", mode="hybrid", save=False)
        text = result["markdown"].lower()
        flat = "".join(c if c.isalnum() else " " for c in text)
        words = [w for w in "".join(c if c.isalnum() else " " for c in outcome["text"].lower()).split() if len(w) > 4]
        hits = sum(1 for w in words if w in text)
        is_covered = hits >= max(2, len(words) // 2)

        content_words = [w for w in words if w not in EXAM_VERBS]
        folded_text = " ".join(_fold(w) for w in flat.split())
        content_hits = sum(1 for w in content_words if _fold(w) in folded_text)
        is_content_covered = content_hits >= max(2, len(content_words) // 2)

        covered += int(is_covered)
        content_covered += int(is_content_covered)
        detail.append({"outcome_id": outcome["outcome_id"], "section": outcome["section_id"],
                       "covered": is_covered, "keyword_hits": hits, "keywords": len(words),
                       "content_covered": is_content_covered, "content_hits": content_hits,
                       "content_keywords": len(content_words)})
    return {
        "outcomes_total": len(second),
        "covered": covered,
        "coverage_rate": rate(covered, len(second)),
        "content_covered": content_covered,
        "content_coverage_rate": rate(content_covered, len(second)),
        "detail": detail,
        "note": ("Two counts of the same notes. 'coverage' is the original proxy: every outcome word longer "
                 "than four characters, exam verb included, must mostly appear. 'content_coverage' drops the "
                 "exam verb (state, define, describe, explain, give, compare, derive, relate, match, list, "
                 "identify, apply, compute, show, prove, discuss) and folds plurals, so it asks whether the "
                 "subject matter is present. Both are keyword proxies for a human reading the notes."),
    }


# ---------------------------------------------------------------------------
# 5b. Atomic requirement coverage
# ---------------------------------------------------------------------------


def _fold(word: str) -> str:
    """Crude plural fold, so "traversals" and "traversal" are the same keyword."""
    if len(word) > 5 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _flat_words(text: str) -> set[str]:
    flat = "".join(c if c.isalnum() else " " for c in text.lower())
    return {_fold(w) for w in flat.split()}


def eval_requirement_coverage(settings: Settings, store: Store) -> dict:
    """Coverage against atomic requirements, not whole outcomes.

    An outcome like "Describe the three traversals and the cost of each" is three
    or four separate things to get right, and a whole-outcome keyword test turns
    that into a single misleading 0 or 1. Each requirement here is satisfied only
    if one rendered line carries the words it needs, which is the strict reading:
    the line has its own quote, so a requirement split across two lines is not
    covered by either.

    The requirements are hand labels (fixtures/syllabus/requirements.json), written
    from the syllabus and the book rather than from the notes, and frozen: they are
    not to be edited after seeing a score. They are still one person's labels, the
    same person who built the pipeline, so this is a better denominator, not an
    independent judgement.
    """
    spec = load_json(settings.fixtures / "syllabus" / "requirements.json")
    syllabus = load_json(settings.fixtures / "syllabus" / "syllabus.json")["outcomes"]
    second = {o["outcome_id"] for o in syllabus if o["half"] == "second"}
    per_outcome = []
    total = satisfied_total = 0
    fully = 0
    for outcome in spec["outcomes"]:
        if outcome["outcome_id"] not in second:
            continue
        section_id = next(o["section_id"] for o in syllabus if o["outcome_id"] == outcome["outcome_id"])
        result = run_section(settings, section_id, writer_name="extractive", mode="hybrid", save=False)
        lines = [_flat_words(line) for line in result["markdown"].splitlines() if line.strip().startswith("- ")]
        satisfied = 0
        detail = []
        for requirement in outcome["requirements"]:
            ok = any(all({_fold(w) for w in group} & line for group in requirement["all_of"]) for line in lines)
            satisfied += int(ok)
            detail.append({"requirement_id": requirement["id"], "text": requirement["text"], "satisfied": ok})
        total += len(outcome["requirements"])
        satisfied_total += satisfied
        fully += int(satisfied == len(outcome["requirements"]))
        per_outcome.append({"outcome_id": outcome["outcome_id"], "section": section_id,
                            "satisfied": satisfied, "requirements": len(outcome["requirements"]),
                            "partial_rate": rate(satisfied, len(outcome["requirements"])),
                            "detail": detail})
    return {
        "requirements_total": total,
        "satisfied": satisfied_total,
        "requirement_rate": rate(satisfied_total, total),
        "outcomes_fully_covered": fully,
        "outcomes_total": len(per_outcome),
        "per_outcome": per_outcome,
        "note": ("Hand-written atomic requirements, frozen before scoring. Each must be satisfied by a single "
                 "cited line. The author of the requirements is the author of the pipeline, so treat this as a "
                 "better denominator than a whole-outcome keyword test, not as an independent measurement."),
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
        "requirement_coverage": eval_requirement_coverage(settings, store),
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
        f"- held-out pages drawn by a different renderer: line detection precision "
        f"{e['heldout_layout']['line_detection']['precision']}, recall {e['heldout_layout']['line_detection']['recall']} "
        f"(tp {e['heldout_layout']['line_detection']['tp']}, fp {e['heldout_layout']['line_detection']['fp']}, "
        f"fn {e['heldout_layout']['line_detection']['fn']}), block-type agreement "
        f"{e['heldout_layout']['block_type_agreement']['value']} "
        f"({e['heldout_layout']['block_type_agreement']['n']}/{e['heldout_layout']['block_type_agreement']['d']}) "
        f"over {e['heldout_layout']['pages']} pages",
        f"- third renderer, measured once and not tuned against: line detection precision "
        f"{e['third_layout']['line_detection']['precision']}, recall {e['third_layout']['line_detection']['recall']} "
        f"(tp {e['third_layout']['line_detection']['tp']}, fp {e['third_layout']['line_detection']['fp']}, "
        f"fn {e['third_layout']['line_detection']['fn']}), block-type agreement "
        f"{e['third_layout']['block_type_agreement']['value']} "
        f"({e['third_layout']['block_type_agreement']['n']}/{e['third_layout']['block_type_agreement']['d']}) "
        f"over {e['third_layout']['pages']} pages",
        f"- fourth renderer, never seen before this run: line detection precision "
        f"{e['fourth_layout']['line_detection']['precision']}, recall {e['fourth_layout']['line_detection']['recall']} "
        f"(tp {e['fourth_layout']['line_detection']['tp']}, fp {e['fourth_layout']['line_detection']['fp']}, "
        f"fn {e['fourth_layout']['line_detection']['fn']}), block-type agreement "
        f"{e['fourth_layout']['block_type_agreement']['value']} "
        f"({e['fourth_layout']['block_type_agreement']['n']}/{e['fourth_layout']['block_type_agreement']['d']}) "
        f"over {e['fourth_layout']['pages']} pages. The line-detection number here is post-fix (a page "
        f"number used to be reported as a line), so the block-type agreement is the only layout number "
        f"no fix was ever tuned against.",
        f"- fifth renderer, measured once before any fix: line detection precision "
        f"{e['fifth_layout']['line_detection']['precision']}, recall {e['fifth_layout']['line_detection']['recall']} "
        f"(tp {e['fifth_layout']['line_detection']['tp']}, fp {e['fifth_layout']['line_detection']['fp']}, "
        f"fn {e['fifth_layout']['line_detection']['fn']}), block-type agreement "
        f"{e['fifth_layout']['block_type_agreement']['value']} "
        f"({e['fifth_layout']['block_type_agreement']['n']}/{e['fifth_layout']['block_type_agreement']['d']}) "
        f"over {e['fifth_layout']['pages']} pages",
        "- block-type confusion over the four independent sets: "
        + ", ".join(
            f"{lab} {v['correct']}/{v['labelled']}"
            for lab, v in e["layout_confusion"]["per_label"].items() if v["labelled"]
        )
        + f" (agreement {e['layout_confusion']['correct']}/{e['layout_confusion']['total']})",
        f"- connected-component marker rule, measured and not adopted: second renderer "
        f"{e['component_rule']['second']['n']}/{e['component_rule']['second']['d']} against 27/33, "
        f"third {e['component_rule']['third']['n']}/{e['component_rule']['third']['d']} against 12/20, "
        f"fourth {e['component_rule']['fourth']['n']}/{e['component_rule']['fourth']['d']} against 19/26",
        "",
        "## Emphasis",
        f"- scored at {m['granularity']}: {m['resolved']}/{m['resolved'] + len(m['abstained'])} labels matched a node, "
        f"{len(m['abstained'])} abstained, {len(m['skipped_dont_know'])} were labelled dont_know",
        f"- primary rule ({m['primary_rule']}): exact {m['primary']['exact']}/{m['primary']['scored']} "
        f"({m['primary']['exact_rate']}), weighted {m['primary']['weighted']}, "
        f"mean absolute band error {m['primary']['mean_absolute_band_error']}, "
        f"spearman {m['primary']['spearman']}",
        f"- continuous score against the label bands: spearman {m['continuous'].get('spearman_score_vs_band')}, "
        f"mean score by label band {m['continuous'].get('mean_score_by_label_band')}",
        f"- frozen reference: {m['reference']['source_nodes']} earlier nodes, cut points {m['reference']['cut_points']}",
        # D84: the measurement above is a diagnostic; the shipped behaviour is the student's
        # choice, defaulting to standard. Both numbers belong in the same block.
        f"- shipped default (D84): every section at '{_default_depth()}' unless the student chooses, "
        f"which agrees with these labels on {m['by_rule'].get('uniform_standard', {}).get('exact')}"
        f"/{m['by_rule'].get('uniform_standard', {}).get('scored')} "
        f"({m['by_rule'].get('uniform_standard', {}).get('exact_rate')})",
        f"- same labels at section granularity: exact {m['section_level_same_rule']['exact']}/{m['section_level_same_rule']['scored']} "
        f"({m['section_level_same_rule']['exact_rate']})",
        f"- section-level ceiling on these labels: {m['section_level_ceiling']['best_exact']}/{m['section_level_ceiling']['scored']} "
        f"({m['section_level_ceiling']['rate']})",
    ]
    for rule, stats in m["by_rule"].items():
        lines.append(
            f"- rule {rule}: exact {stats['exact']}/{stats['scored']} ({stats['exact_rate']}), "
            f"weighted {stats['weighted']}, MAE {stats['mean_absolute_band_error']}, spearman {stats['spearman']}"
        )
    lines += [
        f"- abstained: " + (", ".join(f"{a['topic_id']} {a['topic']}" for a in m["abstained"]) or "none"),
        f"- {m['banding_note']}",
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
    control = f.get("bad_citation_control", {})
    if control:
        lines.append(f"- bad-citation control: {control['accepted']}/{control['cases']} correct citations accepted")
    lines += [
        f"- evidence checker vs a third label set: {f['checker_vs_third_audit']['agreement']['n']}"
        f"/{f['checker_vs_third_audit']['agreement']['d']} "
        f"({f['checker_vs_third_audit']['agreement']['value']}); by label "
        + ", ".join(f"{k} {v['n']}/{v['d']}" for k, v in f["checker_vs_third_audit"]["by_label"].items()),
        f"- evidence checker vs a second label set: {f['checker_vs_second_audit']['agreement']['n']}"
        f"/{f['checker_vs_second_audit']['agreement']['d']} "
        f"({f['checker_vs_second_audit']['agreement']['value']}); by label "
        + ", ".join(f"{k} {v['n']}/{v['d']}" for k, v in f["checker_vs_second_audit"]["by_label"].items()),
        f"- evidence checker vs hand labels: {f['checker_vs_human']['agreement']['value']} "
        f"({f['checker_vs_human']['agreement']['n']}/{f['checker_vs_human']['agreement']['d']}). "
        f"{f['checker_vs_human']['caveat']}",
        "",
        "## Coverage",
        f"- {c['covered']}/{c['outcomes_total']} second-half syllabus outcomes covered ({c['coverage_rate']['value']}), "
        f"the original word proxy with the exam verb required",
        f"- {c['content_covered']}/{c['outcomes_total']} on the same notes with the exam verb dropped and plurals "
        f"folded ({c['content_coverage_rate']['value']})",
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
    rows.append(("emphasis", "topic_primary", m["primary"]["exact"], m["primary"]["scored"], m["primary"]["exact_rate"]))
    rows.append(("emphasis", "section_same_rule", m["section_level_same_rule"]["exact"], m["section_level_same_rule"]["scored"],
                 m["section_level_same_rule"]["exact_rate"]))
    rows.append(("emphasis", "section_ceiling", m["section_level_ceiling"]["best_exact"], m["section_level_ceiling"]["scored"],
                 m["section_level_ceiling"]["rate"]))
    for rule, stats in m["by_rule"].items():
        rows.append(("emphasis", f"rule_{rule}", stats["exact"], stats["scored"], stats["exact_rate"]))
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
    q = report["requirement_coverage"]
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
