"""Single pass, then one repair attempt, on the pre-registered fresh answerable set (D115).

Same writer, same parser, same checker as the shipped path. For each row: generate once; if the checker withholds
the line, re-ask once with the checker's reason in the prompt; keep the repaired line only if the checker accepts
it. Reports both numbers so the gain and its cost are visible together.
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

spec = importlib.util.spec_from_file_location("m2", ROOT / "scripts" / "measure_outcomes_v2.py")
m2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m2)

from notes_after_midterms.agents.verifier import verify_claim  # noqa: E402
from notes_after_midterms.models import Claim, PageSpan  # noqa: E402

SET = ROOT / "fixtures" / "probes" / "answerable_fresh2.json"
# --tag keeps a second model's run beside the first instead of resuming into it (round 99: the 3B at Q2_K).
_TAG = sys.argv[sys.argv.index("--tag") + 1] if "--tag" in sys.argv else ""
_SUFFIX = f"-{_TAG}" if _TAG else ""
SINGLE = ROOT / "runs" / f"answerable-fresh2-single{_SUFFIX}.jsonl"
REPAIRED = ROOT / "runs" / f"answerable-fresh2-repair{_SUFFIX}.jsonl"
SUMMARY = ROOT / "runs" / f"answerable-fresh2-summary{_SUFFIX}.json"

REPAIR = (
    "Answer in exactly two lines and nothing else.\n"
    "LINE: one factual sentence for revision notes, using only the excerpts.\n"
    "QUOTE: copy, word for word, the single excerpt sentence that LINE is based on.\n"
    "Your previous answer was refused by the verifier for this reason: {reason}.\n"
    "Write a different line that the excerpts do support, and quote the sentence it comes from."
)


def verify(line: str, quote: str):
    span = PageSpan("span-f2", "doc-f2", 0, 1, None, "s", ["f2"], 0, len(quote), quote, 10)
    return verify_claim(Claim("c", "b", line, "span-f2", quote), span, {"span-f2"})


def main(argv: list[str]) -> None:
    from llama_cpp import Llama

    model_path = argv[1] if len(argv) > 1 else "/tmp/models/qwen1.5b.gguf"
    label = argv[2] if len(argv) > 2 else "Qwen2.5-1.5B-Instruct Q4_K_M (CPU, llama.cpp)"
    rows = json.loads(SET.read_text())["rows"]
    single = {}
    if SINGLE.exists():
        for line in SINGLE.read_text().splitlines():
            if line.strip():
                rec = json.loads(line)
                single[rec["probe_id"]] = rec
    repaired = {}
    if REPAIRED.exists():
        for line in REPAIRED.read_text().splitlines():
            if line.strip():
                rec = json.loads(line)
                repaired[rec["probe_id"]] = rec

    todo = [row for row in rows if row["probe_id"] not in single]
    if todo:
        llm = Llama(model_path=model_path, n_ctx=2048, n_threads=os.cpu_count() or 1, verbose=False, seed=0)
        started = time.time()
        with SINGLE.open("a") as handle:
            for index, row in enumerate(todo, 1):
                prompt = (f"{m2.INSTRUCTION}\n\nExcerpts:\n{row['evidence']}\n\n"
                          f"Requirement: {row['requirement']}\n")
                out = llm(prompt, max_tokens=90, temperature=0.0)
                reply = out["choices"][0]["text"].strip()
                line, quote, how = m2.parse(reply, row["evidence"])
                verdict = verify(line, quote) if line else None
                kept = bool(line) and verdict is not None and verdict.verdict == "supported"
                handle.write(json.dumps({"probe_id": row["probe_id"], "reply": reply, "line": line, "quote": quote,
                                         "quote_source": how, "verdict": verdict.verdict if verdict else "",
                                         "outcome": "kept" if kept else "withheld", "model": label}) + "\n")
                handle.flush()
                single[row["probe_id"]] = {"outcome": "kept" if kept else "withheld"}
                if index % 5 == 0 or index == len(todo):
                    print(f"single {index}/{len(todo)} in {time.time() - started:.0f}s", flush=True)

    withheld = [row for row in rows if single[row["probe_id"]]["outcome"] != "kept"
                and row["probe_id"] not in repaired]
    if withheld:
        llm = Llama(model_path=model_path, n_ctx=2048, n_threads=os.cpu_count() or 1, verbose=False, seed=0)
        started = time.time()
        with REPAIRED.open("a") as handle:
            for index, row in enumerate(withheld, 1):
                first = json.loads(next(line for line in SINGLE.read_text().splitlines()
                                        if json.loads(line)["probe_id"] == row["probe_id"]))
                verdict = verify(first["line"], first["quote"]) if first["line"] else None
                reason = verdict.reason if verdict else "the reply did not contain a usable line"
                prompt = (REPAIR.format(reason=reason) + f"\n\nExcerpts:\n{row['evidence']}\n\n"
                          f"Requirement: {row['requirement']}\n")
                out = llm(prompt, max_tokens=90, temperature=0.0)
                reply = out["choices"][0]["text"].strip()
                line, quote, how = m2.parse(reply, row["evidence"])
                verdict2 = verify(line, quote) if line else None
                kept = bool(line) and verdict2 is not None and verdict2.verdict == "supported"
                handle.write(json.dumps({"probe_id": row["probe_id"], "reason_given": reason, "reply": reply,
                                         "line": line, "quote": quote, "verdict": verdict2.verdict if verdict2 else "",
                                         "repaired": kept, "model": label}) + "\n")
                handle.flush()
                repaired[row["probe_id"]] = {"repaired": kept}
                if index % 5 == 0 or index == len(withheld):
                    print(f"repair {index}/{len(withheld)} in {time.time() - started:.0f}s", flush=True)

    first_pass = sum(1 for rec in single.values() if rec["outcome"] == "kept")
    fixed = sum(1 for rec in repaired.values() if rec["repaired"])
    summary = {"model": label, "n": len(rows), "first_pass_kept": first_pass, "withheld": len(rows) - first_pass,
               "repaired": fixed, "final_kept": first_pass + fixed}
    SUMMARY.write_text(json.dumps(summary, indent=1) + "\n")
    print(f"fresh2: first pass {first_pass}/{len(rows)}, repaired {fixed}/{len(rows) - first_pass}, "
          f"final {first_pass + fixed}/{len(rows)}")


if __name__ == "__main__":
    main(sys.argv)
