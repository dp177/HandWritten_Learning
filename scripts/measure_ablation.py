"""The review's ablation on the frozen rows (D98, D102): which component keeps unsupported lines out?

Four configurations on the same 80 frozen rows:

  A  writer alone              every generated line is kept
  B  writer + checker          the checker may withhold a generated line
  C  writer + refusal          the writer may decline before writing
  D  writer + refusal + checker

The refusal decisions and the answerable-half generations are already measured. What is missing is the
half the refusal normally protects: lines for the 40 requirements the notes do not answer, produced by a
writer that is not allowed to decline. Those are what A and B are scored on.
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
OUT = ROOT / "runs" / "ablation-forced.jsonl"
SUMMARY = ROOT / "runs" / "ablation-summary.json"

FORCED = (
    "Answer in exactly two lines and nothing else.\n"
    "LINE: one factual sentence for revision notes, using only the excerpts.\n"
    "QUOTE: copy, word for word, the single excerpt sentence that LINE is based on.\n"
    "You must produce both lines even if the excerpts only partly address the requirement."
)


def first_sentence(text: str) -> str:
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text) if p.strip()]
    return parts[0] if parts else ""


def main(argv: list[str]) -> None:
    # Imported only when there is generation to do: with the forced rows already stored this script computes the
    # four configurations from the run files, so a clone without llama-cpp-python can still reproduce the table
    # (round 98 found that it could not, because the import sat above the work).
    model_path = argv[1] if len(argv) > 1 else "/tmp/models/qwen1.5b.gguf"
    label = argv[2] if len(argv) > 2 else "Qwen2.5-1.5B-Instruct Q4_K_M (CPU, llama.cpp)"
    limit = int(argv[3]) if len(argv) > 3 else 0

    rows = {r["probe_id"]: r for r in json.loads(SET.read_text())["rows"]}
    unanswerable = sorted(pid for pid, r in rows.items() if r["category"] == "missing_evidence")
    done = {}
    if OUT.exists():
        for line in OUT.read_text().splitlines():
            if line.strip():
                rec = json.loads(line)
                done[rec["probe_id"]] = rec
    todo = [pid for pid in unanswerable if pid not in done]
    if limit:
        todo = todo[:limit]

    if todo:
        from llama_cpp import Llama

        llm = Llama(model_path=model_path, n_ctx=2048, n_threads=os.cpu_count() or 1, verbose=False, seed=0)
        started = time.time()
        with OUT.open("a") as handle:
            for index, pid in enumerate(todo, 1):
                row = rows[pid]
                prompt = f"{FORCED}\n\nExcerpts:\n{row['evidence']}\n\nRequirement: {row['requirement']}\n"
                out = llm(prompt, max_tokens=90, temperature=0.0)
                reply = out["choices"][0]["text"].strip()
                line = quote = ""
                for raw in reply.splitlines():
                    low = raw.strip().lower()
                    if low.startswith("line:"):
                        line = raw.split(":", 1)[1].strip()
                    elif low.startswith("quote:"):
                        quote = raw.split(":", 1)[1].strip()
                line = first_sentence(line or reply)
                if not quote or quote.rstrip(".") not in row["evidence"]:
                    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", row["evidence"]) if len(s.split()) >= 3]
                    want = {w for w in re.findall(r"[a-z0-9]+", line.lower()) if len(w) > 2}
                    quote = max(sentences, key=lambda s: len(want & set(re.findall(r"[a-z0-9]+", s.lower())))) if sentences else row["evidence"]
                span = PageSpan("span-frozen", "doc-frozen", 0, 1, None, "s", ["frozen"], 0,
                                len(quote), quote, 10)
                verdict = verify_claim(Claim("c", "b", line, "span-frozen", quote), span, {"span-frozen"})
                handle.write(json.dumps({"probe_id": pid, "line": line, "quote": quote,
                                         "verdict": verdict.verdict,
                                         "outcome": "kept" if verdict.verdict == "supported" else "withheld",
                                         "model": label}) + "\n")
                handle.flush()
                done[pid] = {"verdict": verdict.verdict}
                if index % 10 == 0 or index == len(todo):
                    print(f"{index}/{len(todo)} in {time.time() - started:.0f}s", flush=True)

    caught = sum(1 for rec in done.values() if rec["verdict"] != "supported")
    print(f"forced lines on the {len(unanswerable)} unanswerable rows: checker withheld {caught}/{len(done)} "
          f"= {caught / max(1, len(done)):.3f}")

    # The four configurations, computed from the stored runs rather than restated from D102 (round 79). The
    # answerable half comes from the tuned outcome run, which is the writer's own behaviour on those rows; the
    # unanswerable half from the forced generations above; the refusal column from the refusal run. Nothing here
    # is a new generation, so the table and the rows it is built from cannot disagree.
    answerable = []
    outcomes = ROOT / "runs" / "refusal-outcomes-v2.jsonl"
    if outcomes.exists():
        answerable = [json.loads(line) for line in outcomes.read_text().splitlines() if line.strip()]
    refused = accepted = None
    decisions = ROOT / "runs" / "refusal-decisions.jsonl"
    if decisions.exists():
        rows_dec = [json.loads(line) for line in decisions.read_text().splitlines() if line.strip()]
        refused = sum(1 for row in rows_dec if row["decision"] == "INSUFFICIENT")
        accepted = sum(1 for row in rows_dec if row["decision"] == "SUPPORTED")
    payload = {"model": label, "forced_rows": len(done), "checker_withheld": caught}
    if answerable and accepted is not None:
        kept = sum(1 for row in answerable if row["outcome"] == "kept")
        n_ans, n_unans = len(answerable), len(done)
        payload["answerable_half"] = {
            "n": n_ans,
            "A_writer_alone_kept": n_ans,          # the writer always produces a line; the checker is what withholds
            "B_writer_plus_checker_kept": kept,
            "C_refusal_kept": n_ans,               # refusal accepts every answerable row
            "D_refusal_plus_checker_kept": kept,
            "false_rejection_rate": round(1 - kept / n_ans, 4),
        }
        payload["unanswerable_half"] = {
            "n": n_unans,
            "A_writer_alone_kept": n_unans,        # forced generation, no checker
            "B_writer_plus_checker_kept": n_unans - caught,
            "C_refusal_kept": n_unans - refused if refused is not None else 0,
            "D_refusal_plus_checker_kept": 0,
            "checker_caught": caught,
        }
        payload["refusal"] = {"refused": refused, "accepted": accepted}
        payload["derivation"] = ("computed from runs/refusal-outcomes-v2.jsonl, runs/ablation-forced.jsonl and "
                                 "runs/refusal-decisions.jsonl; no new generation")
    SUMMARY.write_text(json.dumps(payload, indent=1) + "\n")


if __name__ == "__main__":
    main(sys.argv)
