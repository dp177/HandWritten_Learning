"""Run the shipped writer harness once on the fresh answerable set (D103, D104).

The harness, prompt, parser and checker are exactly the ones shipped in round 71; nothing here is tuned to
this set, and the number is reported whatever it says.
"""
from __future__ import annotations

import importlib.util
import json
import os
import math
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

spec = importlib.util.spec_from_file_location("m2", ROOT / "scripts" / "measure_outcomes_v2.py")
m2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m2)

from notes_after_midterms.agents.verifier import verify_claim  # noqa: E402
from notes_after_midterms.models import Claim, PageSpan  # noqa: E402

SET = ROOT / "fixtures" / "probes" / "writer_fresh.json"
# --tag keeps a second model's run beside the first instead of resuming into it (round 100: the 7B on a GPU).
_TAG = sys.argv[sys.argv.index("--tag") + 1] if "--tag" in sys.argv else ""
_SUFFIX = f"-{_TAG}" if _TAG else ""
OUT = ROOT / "runs" / f"writer-fresh{_SUFFIX}.jsonl"


def wilson(successes: int, total: int) -> tuple[float, float]:
    if total == 0:
        return (0.0, 0.0)
    z = 1.96
    p = successes / total
    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    spread = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return (max(0.0, centre - spread), min(1.0, centre + spread))


def main(argv: list[str]) -> None:
    from llama_cpp import Llama

    model_path = argv[1] if len(argv) > 1 else "/tmp/models/qwen1.5b.gguf"
    label = argv[2] if len(argv) > 2 else "Qwen2.5-1.5B-Instruct Q4_K_M (CPU, llama.cpp)"

    payload = json.loads(SET.read_text())
    done = {}
    if OUT.exists():
        for line in OUT.read_text().splitlines():
            if line.strip():
                rec = json.loads(line)
                done[rec["probe_id"]] = rec
    todo = [row for row in payload["rows"] if row["probe_id"] not in done]
    if todo:
        llm = Llama(model_path=model_path, n_ctx=2048, n_threads=os.cpu_count() or 1, verbose=False, seed=0)
        started = time.time()
        with OUT.open("a") as handle:
            for index, row in enumerate(todo, 1):
                prompt = (f"{m2.INSTRUCTION}\n\nExcerpts:\n{row['evidence']}\n\n"
                          f"Requirement: {row['requirement']}\n")
                out = llm(prompt, max_tokens=90, temperature=0.0)
                reply = out["choices"][0]["text"].strip()
                line, quote, how = m2.parse(reply, row["evidence"])
                span = PageSpan("span-fresh", "doc-fresh", 0, 1, None, "s", ["fresh"], 0,
                                len(quote), quote, 10)
                verdict = verify_claim(Claim("c", "b", line, "span-fresh", quote), span, {"span-fresh"})
                outcome = "kept" if (line and verdict.verdict == "supported") else "withheld"
                handle.write(json.dumps({"probe_id": row["probe_id"], "reply": reply, "line": line,
                                         "quote": quote, "quote_source": how, "verdict": verdict.verdict,
                                         "outcome": outcome, "model": label}) + "\n")
                handle.flush()
                done[row["probe_id"]] = {"outcome": outcome}
                if index % 5 == 0 or index == len(todo):
                    print(f"{index}/{len(todo)} in {time.time() - started:.0f}s", flush=True)

    total = len(payload["rows"])
    kept = sum(1 for rec in done.values() if rec["outcome"] == "kept")
    lo, hi = wilson(kept, total)
    print(f"fresh answerable set ({payload['hash']}): kept {kept}/{total} = {kept / total:.3f} "
          f"(interval {lo:.2f} to {hi:.2f}); model {label}")


if __name__ == "__main__":
    main(sys.argv)
