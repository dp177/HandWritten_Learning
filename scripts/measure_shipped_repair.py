"""Measure the SHIPPED repair prompt on the rows the shipped single-pass path withheld (D117).

Rounds 85 and 87 measured a repair prompt written for the probe harness and reported it as the pipeline's
headroom (D114, D115, corrected in D116). The pipeline has its own repair since D53/D59:
`OllamaWriter.repair_claim`, called from `verify_blocks` with the claim, the span and the verdict, with
`repair_with_quote` as the fallback. This script calls that method unchanged, with the shipped style, so the
number it reports is the prompt the product uses.

Run: python scripts/measure_shipped_repair.py /tmp/models/qwen1.5b.gguf
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from notes_after_midterms.agents.ollama_writer import OllamaWriter  # noqa: E402
from notes_after_midterms.agents.verifier import repair_with_quote, repair_with_text, verify_claim  # noqa: E402
from notes_after_midterms.models import Claim, PageSpan  # noqa: E402

SETS = [
    ("frozen", ROOT / "runs" / "refusal-outcomes-v2.jsonl", ROOT / "fixtures" / "probes" / "refusal_set.json"),
    ("fresh2", ROOT / "runs" / "answerable-fresh2-single.jsonl", ROOT / "fixtures" / "probes" / "answerable_fresh2.json"),
]
OUT = ROOT / "runs" / ("shipped-repair-chatml.jsonl" if "--chatml" in sys.argv else "shipped-repair.jsonl")
SUMMARY = ROOT / "runs" / ("shipped-repair-chatml-summary.json" if "--chatml" in sys.argv
                              else "shipped-repair-summary.json")


class LlamaClient:
    """The writer's own client interface, backed by the local model instead of an Ollama server.

    `chatml=True` renders the model's own chat template (Qwen2.5 uses ChatML, read from the GGUF metadata) the way
    an Ollama chat call would. Without it the prompt goes in raw, which is the format every other number in this
    repo was measured with and is not how the product calls the model.
    """

    def __init__(self, llm, chatml: bool = False) -> None:
        self.llm = llm
        self.chatml = chatml
        self.calls = 0

    def chat(self, user: str, system: str = "", temperature: float = 0.0, num_ctx: int = 8192,
             seed: int = 0) -> str:
        if self.chatml:
            persona = system or "You are Qwen, created by Alibaba Cloud. You are a helpful assistant."
            prompt = ("<|im_start|>system\n" + persona + "<|im_end|>\n"
                      "<|im_start|>user\n" + user + "<|im_end|>\n"
                      "<|im_start|>assistant\n")
        else:
            prompt = (system + "\n\n" + user) if system else user
        self.calls += 1
        return self.llm(prompt, max_tokens=120, temperature=0.0)["choices"][0]["text"].strip()


def evidence_for(rows: dict, pid: str, kind: str) -> str:
    if kind == "frozen":
        return rows[pid]["evidence"]
    return rows[pid]["evidence"]


def main(argv: list[str]) -> None:
    from llama_cpp import Llama

    model_path = argv[1] if len(argv) > 1 else "/tmp/models/qwen1.5b.gguf"
    label = argv[2] if len(argv) > 2 else "Qwen2.5-1.5B-Instruct Q4_K_M (CPU, llama.cpp)"
    chatml = "--chatml" in argv
    llm = Llama(model_path=model_path, n_ctx=2048, n_threads=os.cpu_count() or 1, verbose=False, seed=0)
    writer = OllamaWriter(client=LlamaClient(llm, chatml=chatml))

    jobs = []
    for kind, outcomes_path, set_path in SETS:
        rows = {row["probe_id"]: row for row in json.loads(set_path.read_text())["rows"]}
        for line in outcomes_path.read_text().splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            if rec.get("outcome") == "kept":
                continue
            jobs.append((kind, rec, rows[rec["probe_id"]]))

    done = {}
    if OUT.exists():
        for line in OUT.read_text().splitlines():
            if line.strip():
                rec = json.loads(line)
                done[(rec["set"], rec["probe_id"])] = rec
    todo = [job for job in jobs if (job[0], job[1]["probe_id"]) not in done]

    if todo:
        started = time.time()
        with OUT.open("a") as handle:
            for index, (kind, rec, row) in enumerate(todo, 1):
                span = PageSpan("span-rep", "doc-rep", 0, 1, None, "s", ["rep"], 0,
                                len(rec["quote"]), rec["quote"], 10)
                claim = Claim("c", "b", rec["line"], "span-rep", rec["quote"])
                verdict = verify_claim(claim, span, {"span-rep"})
                candidate = writer.repair_claim(claim, span, verdict, style="append")
                method, final_verdict = None, None
                if candidate:
                    attempt = repair_with_text(claim, candidate)
                    attempt_verdict = verify_claim(attempt, span, {"span-rep"})
                    if attempt_verdict.verdict == "supported":
                        method, final_verdict = "model", attempt_verdict
                        repaired_text = attempt.text
                if method is None:
                    fallback = repair_with_quote(claim)
                    fallback_verdict = verify_claim(fallback, span, {"span-rep"})
                    if fallback_verdict.verdict == "supported":
                        method, final_verdict = "quote", fallback_verdict
                        repaired_text = fallback.text
                record = {"set": kind, "probe_id": rec["probe_id"], "first_pass_reason": verdict.reason,
                          "candidate": candidate, "method": method or "withheld",
                          "final_verdict": final_verdict.verdict if final_verdict else "",
                          "final_text": repaired_text if method else "", "model": label}
                handle.write(json.dumps(record) + "\n")
                handle.flush()
                done[(kind, rec["probe_id"])] = record
                if index % 4 == 0 or index == len(todo):
                    print(f"{index}/{len(todo)} in {time.time() - started:.0f}s", flush=True)

    summary = {}
    for kind, _, _ in SETS:
        records = [rec for (set_name, _), rec in done.items() if set_name == kind]
        summary[kind] = {
            "n_withheld": len(records),
            "repaired_by_model": sum(1 for rec in records if rec["method"] == "model"),
            "repaired_by_quote": sum(1 for rec in records if rec["method"] == "quote"),
            "still_withheld": sum(1 for rec in records if rec["method"] == "withheld"),
        }
    summary["model"] = label
    SUMMARY.write_text(json.dumps(summary, indent=1) + "\n")
    for kind, _, _ in SETS:
        s = summary[kind]
        print(f"{kind}: withheld {s['n_withheld']}, model repairs {s['repaired_by_model']}, "
              f"quote fallbacks {s['repaired_by_quote']}, still withheld {s['still_withheld']}")


if __name__ == "__main__":
    main(sys.argv)
