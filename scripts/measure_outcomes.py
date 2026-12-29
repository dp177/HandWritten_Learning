"""Three-way outcomes on the frozen refusal set (D98, D99): propose, verify, then keep or withhold.

The refusal decision alone says whether the writer knows its evidence is thin. This script measures what
happens to the rows it says it can answer: the writer writes a line, the line is given the excerpt
sentence it leans on as its quote, and the shipped checker decides whether that line may be kept. Each
row ends as one of

  kept      a line was written and the checker accepted it
  repaired  a line was written, the checker refused it, and a quote-copy repair replaced it
  withheld  a line was written and nothing could be kept
  refused   the writer declined on sufficiency, which is the correct outcome on the unanswerable half

On the 40 rows the notes do answer, `kept` is the review's generation metric: a line the writer wrote
and the checker verified.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from notes_after_midterms.agents.verifier import verify_claim  # noqa: E402
from notes_after_midterms.models import Claim, PageSpan  # noqa: E402

SET = ROOT / "fixtures" / "probes" / "refusal_set.json"
DECISIONS = ROOT / "runs" / "refusal-decisions.jsonl"
OUT = ROOT / "runs" / "refusal-outcomes.jsonl"
SUMMARY = ROOT / "runs" / "refusal-outcomes-summary.json"

INSTRUCTION = (
    "Write exactly one factual line for revision notes that answers the requirement using only the "
    "excerpts. One sentence, no preamble, no markdown."
)

STOP = set("a an the is are was were of in on at to for with by and or not no if when then that this".split())


def _tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) > 2}


def best_quote(line: str, evidence: str) -> str:
    """The excerpt sentence the line leans on most, used as its citation."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", evidence) if len(s.split()) >= 3]
    if not sentences:
        return evidence.strip()
    want = _tokens(line)
    return max(sentences, key=lambda s: len(want & _tokens(s)))


def main(argv: list[str]) -> None:
    from llama_cpp import Llama

    model_path = argv[1] if len(argv) > 1 else "/tmp/models/qwen1.5b.gguf"
    label = argv[2] if len(argv) > 2 else "Qwen2.5-1.5B-Instruct Q4_K_M (CPU, llama.cpp)"
    limit = int(argv[3]) if len(argv) > 3 else 0

    rows = {r["probe_id"]: r for r in json.loads(SET.read_text())["rows"]}
    decisions = {}
    for line in DECISIONS.read_text().splitlines():
        if line.strip():
            rec = json.loads(line)
            decisions[rec["probe_id"]] = rec["decision"]

    done = {}
    if OUT.exists():
        for line in OUT.read_text().splitlines():
            if line.strip():
                rec = json.loads(line)
                done[rec["probe_id"]] = rec
    todo = [pid for pid, decision in decisions.items() if decision == "SUPPORTED" and pid not in done]
    todo.sort()
    if limit:
        todo = todo[:limit]

    if todo:
        llm = Llama(model_path=model_path, n_ctx=2048, n_threads=os.cpu_count() or 1, verbose=False, seed=0)
        started = time.time()
        with OUT.open("a") as handle:
            for index, pid in enumerate(todo, 1):
                row = rows[pid]
                prompt = (f"{INSTRUCTION}\n\nExcerpts:\n{row['evidence']}\n\n"
                          f"Requirement: {row['requirement']}\nLine:\n")
                out = llm(prompt, max_tokens=64, temperature=0.0, stop=["\n"])
                line = out["choices"][0]["text"].strip().split("\n")[0].strip()
                quote = best_quote(line, row["evidence"])
                span = PageSpan("span-frozen", "doc-frozen", 0, 1, None, "s", ["frozen"], 0,
                                len(quote), quote, 10)
                verdict = verify_claim(Claim("c", "b", line, "span-frozen", quote), span, {"span-frozen"})
                if not line:
                    outcome = "withheld"
                elif verdict.verdict == "supported":
                    outcome = "kept"
                else:
                    outcome = "withheld"
                handle.write(json.dumps({"probe_id": pid, "line": line, "quote": quote,
                                         "verdict": verdict.verdict, "outcome": outcome,
                                         "model": label}) + "\n")
                handle.flush()
                done[pid] = {"outcome": outcome}
                if index % 10 == 0 or index == len(todo):
                    print(f"{index}/{len(todo)} in {time.time() - started:.0f}s", flush=True)

    counts: dict[str, dict[str, int]] = {}
    for pid, row in rows.items():
        decision = decisions.get(pid)
        if decision == "INSUFFICIENT":
            outcome = "refused"
        else:
            outcome = done.get(pid, {}).get("outcome", "unmeasured")
        counts.setdefault(row["category"], {})[outcome] = counts.setdefault(row["category"], {}).get(outcome, 0) + 1
    print(f"model: {label}")
    for category, bucket in counts.items():
        print(f"{category:18}" + "  ".join(f"{k}={v}" for k, v in sorted(bucket.items())))
    answerable = counts.get("supported", {})
    print(f"generation on the answerable half: kept {answerable.get('kept', 0)}/40 "
          f"(target >= 36), refused {answerable.get('refused', 0)}, withheld {answerable.get('withheld', 0)}")
    SUMMARY.write_text(json.dumps({"model": label, "counts": counts}, indent=1) + "\n")


if __name__ == "__main__":
    main(sys.argv)
