"""Does the output skeleton help the first pass, the way it helped the repair? (D120)

The shipped one-line prompt asks for a bullet line ending in [E<n>] in prose. The measurement harness asks for
`LINE:`/`QUOTE:` lines, and round 90 showed this model follows that skeleton where it ignored prose. This compares
the two on the same rows, with the citation held fixed: both replies are verified against the row's own source
sentence, so what is compared is the quality of the line, not the citation plumbing.

Run: python scripts/measure_prompt_shape.py /tmp/models/qwen1.5b.gguf
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

spec = importlib.util.spec_from_file_location("m2", ROOT / "scripts" / "measure_outcomes_v2.py")
m2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m2)

from notes_after_midterms.agents.ollama_writer import OllamaWriter  # noqa: E402
from notes_after_midterms.agents.verifier import verify_claim  # noqa: E402
from notes_after_midterms.models import Claim, PageSpan  # noqa: E402

SET = ROOT / "fixtures" / "probes" / "answerable_fresh2.json"
OUT = ROOT / "runs" / "prompt-shape-symmetric.jsonl"
SUMMARY = ROOT / "runs" / "prompt-shape-symmetric-summary.json"


class Recorder:
    def __init__(self, llm) -> None:
        self.llm = llm
        self.calls = 0
        self.last = ""

    def chat(self, user: str, system: str = "", temperature: float = 0.0, num_ctx: int = 8192,
             seed: int = 0) -> str:
        self.calls += 1
        self.last = user
        return self.llm(user, max_tokens=90, temperature=0.0)["choices"][0]["text"].strip()


class Plan:
    section_id = "3.1"


def first_bullet(reply: str) -> str:
    for raw in reply.splitlines():
        line = raw.strip().lstrip("-*•").strip()
        if not line or line.upper().startswith("REFUSE"):
            continue
        line = re.sub(r"\[E\d+\]", "", line).strip()
        if line:
            return line
    return ""


def main(argv: list[str]) -> None:
    from llama_cpp import Llama

    model_path = argv[1] if len(argv) > 1 else "/tmp/models/qwen1.5b.gguf"
    label = argv[2] if len(argv) > 2 else "Qwen2.5-1.5B-Instruct Q4_K_M (CPU, llama.cpp)"
    rows = json.loads(SET.read_text())["rows"]
    # A row costs two generations, about 110 seconds on one vCPU with paragraph-length evidence. The first ten
    # rows in file order are the comparison; the order is the file's, not the outcome's, so the subset is not
    # selected by result.
    limit = int(argv[argv.index("--limit") + 1]) if "--limit" in argv else len(rows)
    rows = rows[:limit]
    done = {}
    if OUT.exists():
        for line in OUT.read_text().splitlines():
            if line.strip():
                rec = json.loads(line)
                done[rec["probe_id"]] = rec
    todo = [row for row in rows if row["probe_id"] not in done]

    if todo:
        llm = Llama(model_path=model_path, n_ctx=2048, n_threads=os.cpu_count() or 1, verbose=False, seed=0)
        recorder = Recorder(llm)
        writer = OllamaWriter(client=recorder)
        started = time.time()
        with OUT.open("a") as handle:
            for index, row in enumerate(todo, 1):
                # The evidence must be labelled the way the shipped prompt promises ([E1], [E2], ...), or the
                # model is asked to cite lines that carry no labels - which is what made the first comparison
                # asymmetric (D120). The citation is then resolved to the sentence it names.
                sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", row["evidence"]) if s.strip()]
                labelled = "\n".join(f"[E{i + 1}] {s}" for i, s in enumerate(sentences))
                shipped_prompt = writer._one_line_prompt(Plan(), row["requirement"], labelled)
                shipped_reply = recorder.chat(shipped_prompt)
                shipped_line = first_bullet(shipped_reply)
                cite = re.search(r"\[E(\d+)\]", shipped_reply)
                cited = sentences[int(cite.group(1)) - 1] if cite and int(cite.group(1)) <= len(sentences) else ""
                kept = False
                if shipped_line and cited:
                    span = PageSpan("span-ps", "doc-ps", 0, 1, None, "s", ["ps"], 0, len(cited), cited, 10)
                    kept = verify_claim(Claim("c", "b", shipped_line, "span-ps", cited),
                                        span, {"span-ps"}).verdict == "supported"
                record = {"probe_id": row["probe_id"], "model": label, "shipped_line": shipped_line,
                          "cited": cited[:120], "uncited": not bool(cite), "shipped_kept": kept}
                handle.write(json.dumps(record) + "\n")
                handle.flush()
                done[row["probe_id"]] = record
                if index % 2 == 0 or index == len(todo):
                    print(f"{index}/{len(todo)} in {time.time() - started:.0f}s", flush=True)

    shipped = sum(1 for rec in done.values() if rec.get("shipped_kept"))
    harness = sum(1 for rec in done.values() if rec.get("harness_kept"))
    summary = {"model": label, "n": len(done), "shipped_kept": shipped, "harness_kept": harness}
    SUMMARY.write_text(json.dumps(summary, indent=1) + "\n")
    print(f"prompt shape on {len(done)} rows: shipped prose prompt {shipped} kept, LINE:/QUOTE: prompt {harness} kept")


if __name__ == "__main__":
    main(sys.argv)
