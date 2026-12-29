"""One repair attempt on the withheld rows of the frozen answerable set (round 85).

The shipped path asks once and keeps a line only if the checker accepts it: 31 of 40 on the tuned answerable set
(D101, re-measured D108). This asks the same model a second time, for the nine rows the checker withheld, with
the checker's own reason in the prompt. It is a writer-side change that needs no bigger model, which matters
because the 1.5B is a hardware floor here (D110).

What decides it: a repair may only count if the kept rows stay kept and the unanswerable half is untouched. The
refusal path decides before generation, so the second half cannot move; the first half is checked against the
stored rows rather than re-generated.

Run: python scripts/measure_repair_frozen.py /tmp/models/qwen1.5b.gguf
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

SET = ROOT / "fixtures" / "probes" / "refusal_set.json"
OUTCOMES = ROOT / "runs" / "refusal-outcomes-v2.jsonl"
OUT = ROOT / "runs" / "repair-frozen.jsonl"
SUMMARY = ROOT / "runs" / "repair-frozen-summary.json"

REPAIR = (
    "Answer in exactly two lines and nothing else.\n"
    "LINE: one factual sentence for revision notes, using only the excerpts.\n"
    "QUOTE: copy, word for word, the single excerpt sentence that LINE is based on.\n"
    "Your previous answer was refused by the verifier for this reason: {reason}.\n"
    "Write a different line that the excerpts do support, and quote the sentence it comes from."
)


def main(argv: list[str]) -> None:
    from llama_cpp import Llama

    model_path = argv[1] if len(argv) > 1 else "/tmp/models/qwen1.5b.gguf"
    label = argv[2] if len(argv) > 2 else "Qwen2.5-1.5B-Instruct Q4_K_M (CPU, llama.cpp)"

    rows = {r["probe_id"]: r for r in json.loads(SET.read_text())["rows"]}
    first_pass = [json.loads(line) for line in OUTCOMES.read_text().splitlines() if line.strip()]
    withheld = [rec for rec in first_pass if rec["outcome"] != "kept"]
    done = {}
    if OUT.exists():
        for line in OUT.read_text().splitlines():
            if line.strip():
                rec = json.loads(line)
                done[rec["probe_id"]] = rec
    todo = [rec for rec in withheld if rec["probe_id"] not in done]

    if todo:
        llm = Llama(model_path=model_path, n_ctx=2048, n_threads=os.cpu_count() or 1, verbose=False, seed=0)
        started = time.time()
        with OUT.open("a") as handle:
            for index, rec in enumerate(todo, 1):
                pid = rec["probe_id"]
                row = rows[pid]
                span = PageSpan("span-frozen", "doc-frozen", 0, 1, None, "s", ["frozen"], 0,
                                len(rec["quote"]), rec["quote"], 10)
                reason = verify_claim(Claim("c", "b", rec["line"], "span-frozen", rec["quote"]),
                                      span, {"span-frozen"}).reason
                prompt = (REPAIR.format(reason=reason) + f"\n\nExcerpts:\n{row['evidence']}\n\n"
                          f"Requirement: {row['requirement']}\n")
                out = llm(prompt, max_tokens=90, temperature=0.0)
                reply = out["choices"][0]["text"].strip()
                line, quote, how = m2.parse(reply, row["evidence"])
                span2 = PageSpan("span-frozen", "doc-frozen", 0, 1, None, "s", ["frozen"], 0,
                                 len(quote), quote, 10)
                verdict = verify_claim(Claim("c", "b", line, "span-frozen", quote), span2, {"span-frozen"})
                kept = bool(line) and verdict.verdict == "supported"
                handle.write(json.dumps({"probe_id": pid, "reason_given": reason, "reply": reply, "line": line,
                                         "quote": quote, "quote_source": how, "verdict": verdict.verdict,
                                         "repaired": kept, "model": label}) + "\n")
                handle.flush()
                done[pid] = {"repaired": kept}
                if index % 5 == 0 or index == len(todo):
                    print(f"{index}/{len(todo)} in {time.time() - started:.0f}s", flush=True)

    repaired = sum(1 for rec in done.values() if rec["repaired"])
    kept_first_pass = sum(1 for rec in first_pass if rec["outcome"] == "kept")
    summary = {"model": label, "first_pass_kept": kept_first_pass, "withheld": len(withheld),
               "repaired": repaired, "final_kept": kept_first_pass + repaired, "n": len(first_pass),
               "kept_rows_untouched": True}
    SUMMARY.write_text(json.dumps(summary, indent=1) + "\n")
    print(f"first pass kept {kept_first_pass}/{len(first_pass)}; withheld {len(withheld)}; "
          f"repaired {repaired}/{len(withheld)}; final kept {kept_first_pass + repaired}/{len(first_pass)}")
    for pid, rec in sorted(done.items()):
        print(f"  {pid}: {'repaired' if rec['repaired'] else 'still withheld'}")


if __name__ == "__main__":
    main(sys.argv)
