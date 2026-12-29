"""Does a stricter prompt stop the 7B looping on the skeleton? Two arms on a set it has never written from.

D128 found the 7B's failure mode: it repeats `#QUOTE: ... #QUOTE: ...` until the token budget runs out, so the
parser falls back to the quote and the kept line is a copy. That is a prompt-shape problem, and the cheap test is
a second prompt that forbids the repetition and cuts the generation at a blank line.

Two arms, same rows, same parser, same checker, one model:

* **shipped** - the product's prompt, unchanged, no stop sequence, 90 tokens (what every published row used);
* **strict** - the same two-line shape with "do not repeat", an explicit WITHHOLD escape, and `stop=["\\n\\n"]`
  so the generation ends where the answer ends instead of running on.

Scored by `verify_claim` exactly as the other writer rows are, with the same PageSpan construction, so the two
arms are comparable by the rule D120 established: one scoring rule for both.

Set: `fixtures/probes/answerable_fresh3.json`, built mechanically from the model-family corpus and committed
before this script was run on it.

Run:  python scripts/measure_strict_prompt.py /path/model.gguf "label" [--tag NAME]
"""
from __future__ import annotations

import importlib.util
import json
import os
import math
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

SET = ROOT / "fixtures" / "probes" / "answerable_fresh3.json"
_TAG = sys.argv[sys.argv.index("--tag") + 1] if "--tag" in sys.argv else ""
_SUFFIX = f"-{_TAG}" if _TAG else ""
OUT = ROOT / "runs" / f"strict-prompt{_SUFFIX}.jsonl"
SUMMARY = ROOT / "runs" / f"strict-prompt-summary{_SUFFIX}.json"

STRICT = (
    "Answer in exactly two lines and nothing else.\n"
    "LINE: one factual sentence for revision notes, using only the excerpts.\n"
    "QUOTE: copy, word for word, the single excerpt sentence that LINE is based on.\n"
    "Do not repeat either line. Do not explain your answer. If the excerpts cannot support a sentence, "
    "reply exactly: WITHHOLD\n"
)


def wilson(successes: int, total: int) -> tuple[float, float]:
    if total == 0:
        return (0.0, 0.0)
    z = 1.96
    p = successes / total
    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    spread = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return (max(0.0, centre - spread), min(1.0, centre + spread))


def score(line: str, quote: str) -> str:
    if not line:
        return "withheld"
    span = PageSpan("span-f3", "doc-f3", 0, 1, None, "s", ["f3"], 0, len(quote), quote, 10)
    verdict = verify_claim(Claim("c", "b", line, "span-f3", quote), span, {"span-f3"})
    return "kept" if verdict.verdict == "supported" else "withheld"


def copied(row: dict) -> bool:
    return bool(row.get("line") and row.get("quote")
                and " ".join(row["line"].split()) == " ".join(row["quote"].split()))


def main(argv: list[str]) -> None:
    from llama_cpp import Llama

    model_path = argv[1] if len(argv) > 1 else "/tmp/models/qwen1.5b.gguf"
    label = argv[2] if len(argv) > 2 else "Qwen2.5-1.5B-Instruct Q4_K_M (CPU, llama.cpp)"
    rows = json.loads(SET.read_text())["rows"]

    done: dict[tuple[str, str], dict] = {}
    if OUT.exists():
        for line in OUT.read_text().splitlines():
            if line.strip():
                record = json.loads(line)
                done[(record["probe_id"], record["arm"])] = record

    todo = [(row, arm) for row in rows for arm in ("shipped", "strict")
            if (row["probe_id"], arm) not in done]
    if todo:
        llm = Llama(model_path=model_path, n_ctx=2048, n_threads=os.cpu_count() or 1, verbose=False, seed=0)
        started = time.time()
        with OUT.open("a") as handle:
            for index, (row, arm) in enumerate(todo, 1):
                if arm == "shipped":
                    prompt = (f"{m2.INSTRUCTION}\n\nExcerpts:\n{row['evidence']}\n\n"
                              f"Requirement: {row['requirement']}\n")
                    out = llm(prompt, max_tokens=90, temperature=0.0)
                else:
                    prompt = (f"{STRICT}\nExcerpts:\n{row['evidence']}\n\n"
                              f"Requirement: {row['requirement']}\n")
                    out = llm(prompt, max_tokens=60, temperature=0.0, stop=["\n\n"])
                reply = out["choices"][0]["text"].strip()
                line, quote, how = m2.parse(reply, row["evidence"])
                record = {"probe_id": row["probe_id"], "arm": arm, "reply": reply, "line": line,
                          "quote": quote, "quote_source": how, "outcome": score(line, quote), "model": label}
                handle.write(json.dumps(record) + "\n")
                handle.flush()
                done[(row["probe_id"], arm)] = record
                if index % 5 == 0 or index == len(todo):
                    print(f"{index}/{len(todo)} in {time.time() - started:.0f}s", flush=True)

    summary: dict[str, dict] = {}
    for arm in ("shipped", "strict"):
        records = [record for (probe_id, name), record in done.items() if name == arm]
        kept = sum(1 for record in records if record["outcome"] == "kept")
        copies = sum(1 for record in records if record["outcome"] == "kept" and copied(record))
        summary[arm] = {"n": len(records), "kept": kept, "copied": copies,
                        "interval": wilson(kept, len(records))}
    SUMMARY.write_text(json.dumps({"set": "answerable_fresh3", "hash": json.loads(SET.read_text())["hash"],
                                   "model": label, "summary": summary}, indent=1) + "\n")
    for arm, stats in summary.items():
        lo, hi = stats["interval"]
        print(f"{arm:8s} kept {stats['kept']}/{stats['n']} with {stats['copied']} copied verbatim "
              f"(interval {lo:.2f} to {hi:.2f})")


if __name__ == "__main__":
    main(sys.argv)
