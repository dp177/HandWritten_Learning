"""Section-task prompt: shipped prose against the skeleton, on the same section (D123).

The one-line probe path was measured in D121 (skeleton 7/10 against prose 0/9). The section task is what a user
actually receives, and it asks for several lines in one call, so it needs its own measurement rather than an
assumption. Both arms run on the same section, the same retrieved spans and the same checker; what is compared is
first-pass kept lines, withheld lines, and the copied share (kept lines that are the cited sentence verbatim).

Run: python scripts/measure_section_prompt.py /tmp/models/qwen1.5b.gguf 3.1
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from notes_after_midterms.agents.ollama_writer import OllamaWriter  # noqa: E402
from notes_after_midterms.agents.verifier import verify_claim  # noqa: E402
from notes_after_midterms.config import load_settings  # noqa: E402
from notes_after_midterms.models import Claim, PageSpan  # noqa: E402
from notes_after_midterms.orchestrator import (  # noqa: E402
    callbacks_for, load_index, load_json, plan_section, DEFAULT_DEPTH_BAND,
)
from notes_after_midterms.emphasis import transfer_band  # noqa: E402
from notes_after_midterms.graph import neighbours  # noqa: E402
from notes_after_midterms import retrieve as R  # noqa: E402
from notes_after_midterms.storage import Store  # noqa: E402

OUT = ROOT / "runs" / "section-prompt.jsonl"
SUMMARY = ROOT / "runs" / "section-prompt-summary.json"


class LlamaClient:
    def __init__(self, llm) -> None:
        self.llm = llm
        self.calls = 0
        self.model = "qwen1.5b-gguf"

    def chat(self, user: str, system: str = "", temperature: float = 0.0, num_ctx: int = 8192,
             seed: int = 0) -> str:
        persona = system or "You are Qwen, created by Alibaba Cloud. You are a helpful assistant."
        prompt = ("<|im_start|>system\n" + persona + "<|im_end|>\n<|im_start|>user\n" + user +
                  "<|im_end|>\n<|im_start|>assistant\n")
        self.calls += 1
        return self.llm(prompt, max_tokens=700, temperature=0.0)["choices"][0]["text"].strip()


def build(settings, section_id: str):
    store = Store(settings.db_path)
    index, _ = load_index(store, settings)
    syllabus = load_json(settings.fixtures / "syllabus" / "syllabus.json")["outcomes"]
    book = load_json(settings.fixtures / "book" / "book_manifest.json")
    titles = {s["section_id"]: s["title"] for s in book["sections"]}
    topics = store.topics()
    linked = [nb["section_id"] for nb in neighbours(store, section_id)]
    measured = transfer_band(titles.get(section_id, section_id), topics, linked)
    plan = plan_section(section_id=section_id, topic_label=titles.get(section_id, section_id), outcomes=syllabus,
                        earlier_topics=topics, transfer=(DEFAULT_DEPTH_BAND, "default", measured[2]),
                        callbacks=callbacks_for(store, section_id, {t.section_id for t in topics
                                                                    if t.status == "observed"}),
                        allowed_span_ids=store.span_ids(), trace=None)
    query = f"{titles.get(section_id, '')} " + " ".join(
        o["text"] for o in syllabus if o["section_id"] == section_id)
    scope = [section_id] + sorted({nb["section_id"] for nb in neighbours(store, section_id)})
    evidence = R.retrieve(store, index, query, mode="hybrid", top_k=plan.retrieval_budget["top_k"],
                          sections=scope)
    return store, plan, evidence["spans"], store.latest_style_profile(), syllabus


def score(store, blocks) -> dict:
    kept = withheld = copied = 0
    for block in blocks:
        for claim in block.claims:
            span = store.get_span(claim.span_id)
            verdict = verify_claim(claim, span, store.span_ids())
            if verdict.verdict == "supported":
                kept += 1
                if claim.text.strip().rstrip(".") == claim.quote.strip().rstrip("."):
                    copied += 1
            else:
                withheld += 1
    return {"kept": kept, "withheld": withheld, "copied": copied}


def main(argv: list[str]) -> None:
    from llama_cpp import Llama

    model_path = argv[1] if len(argv) > 1 else "/tmp/models/qwen1.5b.gguf"
    sections = argv[2].split(",") if len(argv) > 2 else ["3.1"]
    settings = load_settings()
    llm = Llama(model_path=model_path, n_ctx=4096, n_threads=os.cpu_count() or 1, verbose=False, seed=0)
    all_results: dict[str, dict] = {}
    if OUT.exists():
        all_results = json.loads(OUT.read_text())
    for section_id in sections:
        store, plan, spans, style, syllabus = build(settings, section_id)
        for variant in ("base", "skeleton"):
            if section_id in all_results.get(variant, {}):
                continue
            writer = OllamaWriter(client=LlamaClient(llm), prompt_variant=variant)
            blocks = writer.write(plan, spans, syllabus, style, None, requirements=None)
            scored = score(store, blocks)
            scored["uncited"] = len(writer.uncited)
            scored["refusals"] = len(writer.refusals)
            all_results.setdefault(variant, {})[section_id] = scored
            OUT.write_text(json.dumps(all_results, indent=1) + "\n")
            print(f"{section_id} {variant}: {scored}", flush=True)
    OUT.write_text(json.dumps(all_results, indent=1) + "\n")
    for variant, per_section in all_results.items():
        totals = {key: sum(s[key] for s in per_section.values())
                  for key in ("kept", "withheld", "copied", "uncited")}
        SUMMARY.write_text(json.dumps({v: {k: sum(s[k] for s in per.values())
                                           for k in ("kept", "withheld", "copied", "uncited")}
                                       for v, per in all_results.items()}, indent=1) + "\n")
        print(f"TOTAL {variant}: {totals}")


if __name__ == "__main__":
    main(sys.argv)
