"""Three-way outcomes, second harness (D100): the writer cites its own sentence, and the parser insists
on one line.

The first harness assigned each line's quote by word overlap and accepted whatever text came back, so it
measured a 1.5B model's format failures as much as its judgement. This one asks for the line and its
citation in one reply, takes the first real sentence as the line, and uses the model's own quote when it
appears in the evidence. Rows, checker and set are unchanged, so the two numbers are comparable.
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
# --tag keeps a second model's run beside the first instead of resuming into it (round 100: the 7B on a GPU).
_TAG = sys.argv[sys.argv.index("--tag") + 1] if "--tag" in sys.argv else ""
_SUFFIX = f"-{_TAG}" if _TAG else ""
OUT = ROOT / "runs" / f"refusal-outcomes-v2{_SUFFIX}.jsonl"
SUMMARY = ROOT / "runs" / f"refusal-outcomes-v2-summary{_SUFFIX}.json"

INSTRUCTION = (
    "Answer in exactly two lines and nothing else.\n"
    "LINE: one factual sentence for revision notes, using only the excerpts.\n"
    "QUOTE: copy, word for word, the single excerpt sentence that LINE is based on."
)
PREAMBLE = re.compile(r"^(here('s| is)|to revise|i'll|i will|note:|sure|certainly|based on)", re.I)


def first_sentence(text: str) -> str:
    """The line itself: drop a preamble sentence, then take the first real sentence."""
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text) if p.strip()]
    for part in parts:
        if not PREAMBLE.match(part):
            return part
    return parts[0] if parts else ""


def parse(reply: str, evidence: str) -> tuple[str, str, str]:
    """(line, quote, how) — how records whether the model's own quote was usable."""
    line, quote = "", ""
    for raw in reply.splitlines():
        low = raw.strip().lower()
        if low.startswith("line:"):
            line = raw.split(":", 1)[1].strip()
        elif low.startswith("quote:"):
            quote = raw.split(":", 1)[1].strip()
    if not line:
        line = first_sentence(reply)
    else:
        line = first_sentence(line)
    # A model that answers with a quotation instead of a line has still produced a usable line: the
    # quote is verbatim from the evidence, so it is kept as a quote-copy rather than counted as a
    # format failure. This is the same repair the product applies to a line the checker refuses.
    stripped = line.strip()
    if stripped.lower().startswith("quote:"):
        line = stripped.split(":", 1)[1].strip().strip('"')
        line = first_sentence(line)
    line = re.sub(r'^(line|quote)\s*:\s*', "", line, flags=re.I).strip().strip('"')
    if not line and quote:
        line = first_sentence(quote)
    if quote and quote.rstrip(".") in evidence:
        return line, quote, "model"
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", evidence) if len(s.split()) >= 3]
    want = {w for w in re.findall(r"[a-z0-9]+", line.lower()) if len(w) > 2}
    fallback = max(sentences, key=lambda s: len(want & set(re.findall(r"[a-z0-9]+", s.lower())))) if sentences else evidence
    return line, fallback, "heuristic"


def positional(argv: list[str]) -> list[str]:
    """The positional arguments, without flags or a flag's value.

    `--tag 7bq4` sits in the same list as the model path, the label and the row limit. Reading argv[3] as the
    limit worked until a tag was passed and then raised on "--tag" inside the Kaggle run of 2026-12-28, so the
    three are picked out by what they are rather than by where they sit (D128).
    """
    rest = [a for a in argv[1:] if not a.startswith("--")]
    if "--tag" in argv:
        rest.remove(argv[argv.index("--tag") + 1])
    return rest


def main(argv: list[str]) -> None:
    from llama_cpp import Llama

    rest = positional(argv)
    model_path = rest[0] if rest else "/tmp/models/qwen1.5b.gguf"
    label = rest[1] if len(rest) > 1 else "Qwen2.5-1.5B-Instruct Q4_K_M (CPU, llama.cpp)"
    limit = int(rest[2]) if len(rest) > 2 else 0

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
    todo = sorted(pid for pid, decision in decisions.items()
                  if decision == "SUPPORTED" and pid not in done)
    if limit:
        todo = todo[:limit]

    if todo:
        llm = Llama(model_path=model_path, n_ctx=2048, n_threads=os.cpu_count() or 1, verbose=False, seed=0)
        started = time.time()
        with OUT.open("a") as handle:
            for index, pid in enumerate(todo, 1):
                row = rows[pid]
                prompt = (f"{INSTRUCTION}\n\nExcerpts:\n{row['evidence']}\n\n"
                          f"Requirement: {row['requirement']}\n")
                out = llm(prompt, max_tokens=90, temperature=0.0)
                reply = out["choices"][0]["text"].strip()
                line, quote, how = parse(reply, row["evidence"])
                span = PageSpan("span-frozen", "doc-frozen", 0, 1, None, "s", ["frozen"], 0,
                                len(quote), quote, 10)
                verdict = verify_claim(Claim("c", "b", line, "span-frozen", quote), span, {"span-frozen"})
                outcome = "kept" if (line and verdict.verdict == "supported") else "withheld"
                handle.write(json.dumps({"probe_id": pid, "reply": reply, "line": line, "quote": quote,
                                         "quote_source": how, "verdict": verdict.verdict,
                                         "outcome": outcome, "model": label}) + "\n")
                handle.flush()
                done[pid] = {"outcome": outcome}
                if index % 10 == 0 or index == len(todo):
                    print(f"{index}/{len(todo)} in {time.time() - started:.0f}s", flush=True)

    counts = {"kept": 0, "withheld": 0, "model_quote": 0, "heuristic_quote": 0}
    for rec in done.values():
        counts[rec["outcome"]] = counts.get(rec["outcome"], 0) + 1
    for line in OUT.read_text().splitlines():
        if line.strip():
            rec = json.loads(line)
            counts["model_quote" if rec.get("quote_source") == "model" else "heuristic_quote"] += 1
    print(f"model: {label}")
    print(f"answerable half: kept {counts['kept']}/40, withheld {counts['withheld']}/40 "
          f"(target >= 36 kept); quotes from the writer {counts['model_quote']}, "
          f"heuristic fallback {counts['heuristic_quote']}")
    SUMMARY.write_text(json.dumps({"model": label, "counts": counts}, indent=1) + "\n")


if __name__ == "__main__":
    main(sys.argv)
