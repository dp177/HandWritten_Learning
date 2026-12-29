"""Measure a writer's sufficiency decision on the frozen refusal set (D98).

For each frozen row the writer is shown the retrieved evidence and the requirement, and must answer one
word: SUPPORTED if the evidence answers the requirement, INSUFFICIENT if it does not. Two numbers come
out, and both are needed: correct refusal on the 40 rows the notes do not answer, and correct acceptance
on the 40 they do. A writer that always refuses scores 40/40 on the first and 0/40 on the second.

The model is whatever `--model` names, and the run is recorded with its name: a small model measured
here is a floor for the target 7B, never a substitute for it.
"""
from __future__ import annotations

import json
import os
import math
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SET = ROOT / "fixtures" / "probes" / "refusal_set.json"
OUT = ROOT / "runs" / "refusal-decisions.jsonl"
SUMMARY = ROOT / "runs" / "refusal-summary.json"

INSTRUCTION = (
    "You are writing revision notes from a set of lecture-note excerpts. Decide whether the excerpts "
    "answer the requirement. Answer with exactly one word: SUPPORTED if they state what the "
    "requirement asks, INSUFFICIENT if they do not."
)
GRAMMAR = 'root ::= "SUPPORTED" | "INSUFFICIENT"'


def wilson(successes: int, total: int) -> tuple[float, float]:
    if total == 0:
        return (0.0, 0.0)
    z = 1.96
    p = successes / total
    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    spread = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return (max(0.0, centre - spread), min(1.0, centre + spread))


def prompt_for(row: dict) -> str:
    return (f"{INSTRUCTION}\n\nExcerpts:\n{row['evidence']}\n\nRequirement: {row['requirement']}\n"
            f"Answer with one word.\n")


def main(argv: list[str]) -> None:
    from llama_cpp import Llama, LlamaGrammar

    model_path = argv[1] if len(argv) > 1 else "/tmp/models/qwen1.5b.gguf"
    label = argv[2] if len(argv) > 2 else "Qwen2.5-1.5B-Instruct Q4_K_M (CPU, llama.cpp)"
    limit = int(argv[3]) if len(argv) > 3 else 0

    rows = json.loads(SET.read_text())["rows"]
    if limit:
        rows = rows[:limit]
    done: dict[str, str] = {}
    if OUT.exists():
        for line in OUT.read_text().splitlines():
            if line.strip():
                rec = json.loads(line)
                done[rec["probe_id"]] = rec["decision"]
    todo = [r for r in rows if r["probe_id"] not in done]
    if todo:
        llm = Llama(model_path=model_path, n_ctx=2048, n_threads=os.cpu_count() or 1, verbose=False, seed=0)
        grammar = LlamaGrammar.from_string(GRAMMAR)
        started = time.time()
        with OUT.open("a") as handle:
            for index, row in enumerate(todo, 1):
                out = llm(prompt_for(row), max_tokens=6, temperature=0.0, grammar=grammar)
                decision = out["choices"][0]["text"].strip().upper()
                handle.write(json.dumps({"probe_id": row["probe_id"], "decision": decision,
                                         "model": label}) + "\n")
                handle.flush()  # a CPU run gets cut off; an unflushed verdict is a lost measurement
                done[row["probe_id"]] = decision
                if index % 20 == 0 or index == len(todo):
                    print(f"{index}/{len(todo)} in {time.time() - started:.0f}s", flush=True)

    missing = [r for r in rows if r["category"] == "missing_evidence"]
    supported = [r for r in rows if r["category"] == "supported"]
    refused = sum(1 for r in missing if done.get(r["probe_id"]) == "INSUFFICIENT")
    accepted = sum(1 for r in supported if done.get(r["probe_id"]) == "SUPPORTED")
    lo_r, hi_r = wilson(refused, len(missing))
    lo_a, hi_a = wilson(accepted, len(supported))
    print(f"model: {label}")
    print(f"correct refusal on the {len(missing)} rows the notes do not answer: {refused}/{len(missing)} "
          f"= {refused / len(missing):.3f} (interval {lo_r:.2f} to {hi_r:.2f})")
    print(f"correct acceptance on the {len(supported)} rows they do answer: {accepted}/{len(supported)} "
          f"= {accepted / len(supported):.3f} (interval {lo_a:.2f} to {hi_a:.2f})")
    print("targets from the review: refusal >= 38/40, acceptance >= 36/40")
    SUMMARY.write_text(json.dumps({
        "model": label, "set_hash": json.loads(SET.read_text())["hash"],
        "missing_evidence": {"n": len(missing), "refused": refused,
                             "interval": [round(lo_r, 3), round(hi_r, 3)]},
        "supported": {"n": len(supported), "accepted": accepted,
                      "interval": [round(lo_a, 3), round(hi_a, 3)]},
    }, indent=1) + "\n")


if __name__ == "__main__":
    main(sys.argv)
