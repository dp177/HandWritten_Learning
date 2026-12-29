"""How many threads is right on this machine? Every measurement script hardcodes 8, on one vCPU.

`fixtures/environment.json` records 1 vCPU and 2.04 GB. `llama.cpp` with eight threads on one core spends time in
context switches rather than in matrix multiplies, so the number every published run used may be the slow one.
This measures it: the same prompt, the same 60 tokens, at 1, 2, 4 and 8 threads, with the model reloaded for each
count so the load time is not hidden inside the first generation.

The output text is hashed for each thread count. If the hashes agree, the thread count changes only the wall clock
and no published number has to be re-run; if they disagree, the thread count is a sampling variable and every row
would need its threads recorded.

Run:  python scripts/measure_threads.py [model.gguf]
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "runs" / "thread-timing.json"
PROMPT = (
    "Answer in exactly two lines and nothing else.\n"
    "LINE: one factual sentence for revision notes, using only the excerpts.\n"
    "QUOTE: copy, word for word, the single excerpt sentence that LINE is based on.\n\n"
    "Excerpts:\nA stack is a collection with last-in-first-out order. Push adds an element to the top and pop "
    "removes the most recently pushed element. Both operations cost O(1) when the stack is implemented over a "
    "dynamic array or a linked list.\n\nRequirement: State what the excerpt says about stack.\n"
)


def main(argv: list[str]) -> None:
    from llama_cpp import Llama

    model_path = argv[1] if len(argv) > 1 else "/tmp/models/qwen1.5b.gguf"
    results = []
    for threads in (1, 2, 4, 8):
        started = time.time()
        llm = Llama(model_path=model_path, n_ctx=2048, n_threads=threads, verbose=False, seed=0)
        loaded = time.time()
        out = llm(PROMPT, max_tokens=60, temperature=0.0)
        finished = time.time()
        text = out["choices"][0]["text"]
        results.append({
            "n_threads": threads,
            "load_seconds": round(loaded - started, 1),
            "generate_seconds": round(finished - loaded, 1),
            "tokens": out["usage"]["completion_tokens"],
            "text_sha": hashlib.sha256(text.encode()).hexdigest()[:16],
            "text_head": text.strip()[:60],
        })
        print(f"threads {threads}: load {loaded - started:.1f}s, generate {finished - loaded:.1f}s, "
              f"{out['usage']['completion_tokens']} tokens, sha {results[-1]['text_sha']}", flush=True)
        del llm
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"model": model_path, "prompt": PROMPT, "results": results}, indent=1) + "\n")
    times = {row["n_threads"]: row["generate_seconds"] for row in results}
    best = min(times, key=times.get)
    print(f"\nfastest generation: {best} thread(s) at {times[best]}s; "
          f"8 threads took {times[8]}s, which is {times[8] / times[best]:.2f}x the fastest")
    hashes = {row["text_sha"] for row in results}
    print(f"identical output at every thread count: {len(hashes) == 1}")


if __name__ == "__main__":
    main(sys.argv)
