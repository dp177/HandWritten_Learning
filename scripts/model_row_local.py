"""Fill the model row locally, with a small open model on CPU, when no GPU is reachable.

The target configuration is a 7B-class instruct model served by Ollama on a free GPU (D81); this
script exists for the case where neither is available and a number is still wanted. It runs a
quantised GGUF through llama.cpp on the CPU, asks the same question the notebook asks, and writes
the same JSON Lines the importer reads, so the model row is measured the same way either route
fills it.

What it is not: the 7B writer. A 1.5B model's judgement of whether a quote contradicts a claim is a
floor, not the shipped configuration's score, and the report says which model produced which row.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IN = ROOT / "runs" / "probes-for-model.jsonl"
OUT = ROOT / "runs" / "model-verdicts-local.jsonl"

GRAMMAR = r"""
root ::= "SUPPORTED" | "INSUFFICIENT" | "CONTRADICTED"
"""


def main(argv: list[str]) -> None:
    from llama_cpp import Llama, LlamaGrammar

    model_path = argv[1] if len(argv) > 1 else "/tmp/models/qwen1.5b.gguf"
    limit = int(argv[2]) if len(argv) > 2 else 0
    label = argv[3] if len(argv) > 3 else "Qwen2.5-1.5B-Instruct Q4_K_M (CPU, llama.cpp)"

    rows = [json.loads(line) for line in IN.read_text().splitlines() if line.strip()]
    if limit:
        rows = rows[:limit]
    # Resumable: a CPU run takes minutes, so a run that is cut off keeps what it finished.
    done: dict[str, str] = {}
    if OUT.exists():
        for line in OUT.read_text().splitlines():
            if line.strip():
                row = json.loads(line)
                done[row["probe_id"]] = row["verdict"]
    rows = [r for r in rows if r["probe_id"] not in done]
    if not rows:
        print(f"nothing to do: {len(done)} verdicts already in {OUT}")
        return
    llm = Llama(model_path=model_path, n_ctx=2048, n_threads=os.cpu_count() or 1, verbose=False, seed=0)
    grammar = LlamaGrammar.from_string(GRAMMAR)
    started = time.time()
    with OUT.open("a") as handle:
        for i, row in enumerate(rows, 1):
            prompt = (f"{row['instruction']}\n\nClaim: {row['claim']}\nQuote: {row['quote']}\n"
                      f"Answer with one word.\n")
            out = llm(prompt, max_tokens=8, temperature=0.0, grammar=grammar)
            verdict = out["choices"][0]["text"].strip().upper()
            handle.write(json.dumps({"probe_id": row["probe_id"], "verdict": verdict,
                                     "model": label}) + "\n")
            if i % 10 == 0 or i == len(rows):
                print(f"{i}/{len(rows)} in {time.time() - started:.1f}s", flush=True)
    print(f"wrote {OUT} with {len(rows)} verdicts, model: {label}")


if __name__ == "__main__":
    main(sys.argv)
