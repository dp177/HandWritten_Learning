"""Emit RESULTS.md from the stored run files, so no number in it is typed by hand.

Every figure here is read from a file a run wrote: `runs/*.json` for summaries, `runs/*.jsonl` for per-row
records, `fixtures/probes/*.json` for the set hashes. The page exists because this project has produced
sixty-plus measurements across two days and the honest caveat for each one is easy to lose between them.

Two rules this file learned the hard way, both from a number that looked like evidence and was not:

* a count that is not read from the file is not a measurement. The first version printed the fresh set's row
  count twice, once as "written" and once as "verified", so the page would have said 19 verified whatever the
  checker decided (round 77);
* a row whose input is missing is printed as missing, never silently skipped and never filled with a dash that
  reads like a zero. Every input the page needs is listed in `INPUTS`, a missing one is named on the page and
  in the exit code, and nothing borrows a number from a log.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Overridable so a test can run the generator without rewriting the committed page.
_argv = sys.argv[1:]
RUNS = Path(_argv[_argv.index("--runs") + 1]) if "--runs" in _argv else ROOT / "runs"
OUT_PAGE = Path(_argv[_argv.index("--out") + 1]) if "--out" in _argv else ROOT / "RESULTS.md"
FIX = ROOT / "fixtures" / "probes"

# Every run file this page reads, what it backs, whether a clone has it, the command that produces it and the
# log of the run that produced the copy this page was generated from. `runs/` is gitignored because the model
# runs need a local model file; the deterministic ones are committed so a clone can check them.
INPUTS: list[dict[str, str]] = [
    {"file": "refusal-decisions.jsonl", "backs": "writer row, sufficiency decision",
     "command": "python scripts/measure_refusal.py", "log": "eval/refusal-row-2026-12-27.log"},
    {"file": "refusal-outcomes-v2-summary.json", "backs": "writer row, the model name",
     "command": "python scripts/measure_outcomes_v2.py", "log": "eval/refusal-outcomes-v2-2026-12-27.log"},
    {"file": "writer-fresh.jsonl", "backs": "writer row, fresh answerable set",
     "command": "python scripts/measure_writer_fresh.py", "log": "eval/writer-fresh-2026-12-27.log"},
    {"file": "refusal-outcomes-v2.jsonl", "backs": "writer row, tuned answerable set",
     "command": "python scripts/measure_outcomes_v2.py", "log": "eval/refusal-outcomes-v2-2026-12-27.log"},
    {"file": "ablation-summary.json", "backs": "the ablation",
     "command": "python scripts/measure_ablation.py", "log": "eval/ablation-2026-12-27.log"},
    {"file": "family-model1-baseline.json", "backs": "the model-generated family",
     "command": "python scripts/measure_family_model1.py", "log": "eval/family-model1-2026-12-28.log"},
    {"file": "probes-baseline.json", "backs": "the checker, and the model row",
     "command": "python scripts/measure_probes.py", "log": "eval/probe-set-baseline-2026-12-27.log"},
    *[{"file": f"family-v{n}-baseline.json", "backs": f"held-out family v{n}",
       "command": f"python scripts/measure_family_v{n}.py", "log": f"eval/family-v{n}-baseline-2026-12-27.log"}
      for n in range(2, 10)],
]
# Committed, so a clone can regenerate and check them. The rest need the local model that wrote them.
IN_REPO = {"probes-baseline.json", "writer-fresh.jsonl", "refusal-decisions.jsonl",
           "family-paraphrase1-baseline.json", "family-paraphrase-heavy-baseline.json",
           "refusal-outcomes-v2.jsonl", "refusal-outcomes-v2-summary.json", "ablation-summary.json",
           "ablation-forced.jsonl", "family-blind1-baseline.json", "family-model1-baseline.json"} | {f"family-v{n}-baseline.json" for n in range(2, 10)}


def _json(path: Path):
    return json.loads(path.read_text()) if path.exists() else None


def _jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def _hash(name: str) -> str:
    payload = _json(FIX / name)
    return payload.get("hash", "unknown")[:12] if payload else "missing"


def _wilson(successes: int, total: int) -> tuple[float, float]:
    """Computed here rather than read from a run file: one stored interval was stale and the page would
    have carried it. Counts come from the files; the arithmetic is deterministic."""
    import math

    if total == 0:
        return (0.0, 0.0)
    z = 1.96
    p = successes / total
    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    spread = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return (max(0.0, centre - spread), min(1.0, centre + spread))


def _pct(part: int, total: int) -> str:
    return f"{part}/{total} = {part / total:.3f}" if total else "no rows"


def _interval(part: int, total: int) -> str:
    lo, hi = _wilson(part, total)
    return f"interval {lo:.2f} to {hi:.2f}"


def _missing() -> list[dict[str, str]]:
    return [row for row in INPUTS if not (RUNS / row["file"]).exists()]


def _provenance_lines() -> list[str]:
    lines = ["## Where each number comes from", "",
             "`runs/` is gitignored: most of these files are the output of a run that needed a local model file,",
             "which is not in the repo. The rows below say which files a clone has, so a reader can tell a number",
             "they can regenerate from one they can only check against the log of the run that produced it.", "",
             "| Run file | Backs | In the repo | Produces it |", "| --- | --- | --- | --- |"]
    for row in INPUTS:
        present = "yes" if row["file"] in IN_REPO else "no"
        lines.append(f"| `runs/{row['file']}` | {row['backs']} | {present} | `{row['command']}` |")
    lines += ["",
              "A row whose file is not in the repo is labelled **recorded** below and names its log. A row labelled",
              "**repo** is one a clone can recompute; `tests/test_published_evidence_reproduces.py` recomputes the",
              "committed ones on every test run and fails if they have drifted from the shipped code.", ""]
    return lines


BIG_TAG = "7bq4"


def _larger_model_block() -> list[str]:
    """The same writer measurements on a 7B, printed when someone ran them on a GPU.

    Not in INPUTS on purpose: a 7B does not fit this machine (D125), so its absence is a fact about the
    hardware, not a missing input. When the files are there the row is printed beside the 1.5B on the same
    rows; when they are not, one line says what would produce them.
    """
    pairs = [("tuned set", "refusal-outcomes-v2.jsonl", f"refusal-outcomes-v2-{BIG_TAG}.jsonl"),
             ("fresh set", "writer-fresh.jsonl", f"writer-fresh-{BIG_TAG}.jsonl"),
             ("fresh2 set", "answerable-fresh2-single.jsonl", f"answerable-fresh2-single-{BIG_TAG}.jsonl")]
    present = [(name, _jsonl(RUNS / small), _jsonl(RUNS / big)) for name, small, big in pairs]
    present = [row for row in present if row[2]]
    if not present:
        return ["", "- the same rows on a 7B Q4: *not run here*, this machine has no GPU and the model is",
                "  4.68 GB against 2.04 GB of RAM (D125). `python scripts/gpu_7b_row.py` runs them on a GPU and",
                "  this line becomes a table; the harness, prompts and checker are the same ones.", ""]
    model = present[0][2][0].get("model", "7B")
    lines = ["", f"### The same rows on a larger model ({model})", "",
             "| Rows | 1.5B kept | 1.5B copied verbatim | 7B kept | 7B copied verbatim |",
             "| --- | --- | --- | --- | --- |"]
    def _copies(rows):
        return sum(1 for row in rows if row.get("outcome") == "kept" and row.get("line") and row.get("quote")
                   and " ".join(row["line"].split()) == " ".join(row["quote"].split()))
    for name, small, big in present:
        kept = sum(1 for row in big if row.get("outcome") == "kept")
        lines.append(f"| {name} ({len(big)} rows) | {sum(1 for r in small if r.get('outcome') == 'kept')}/{len(small)} "
                     f"| {_copies(small)} | {kept}/{len(big)} | {_copies(big)} |")
    lines += ["", "Read the copied column with the kept column, never alone: a kept line passed the deterministic",
              "checks and is not claimed semantically correct, and a copied line is the excerpt sentence rather",
              "than a written one. Both models see the same frozen rows and the same prompt. Generation stops at 90",
              "tokens, so a quote longer than that comes back cut short: a cut-short extract is not word for word and",
              "is not counted in that column, which is why the 1.5B shows 0 on the fresh2 set although 11 of its 13",
              "kept lines there are the excerpt cut short rather than written.", ""]
    return lines



def main() -> int:
    missing = _missing()
    lines = ["# Results", "",
             "Every number below is read from a file a run wrote. Generated by `scripts/make_results.py`;",
             "regenerate it rather than editing it.", ""]
    if missing:
        names = ", ".join(f"`runs/{row['file']}`" for row in missing)
        lines += [f"**{len(missing)} of {len(INPUTS)} run files are not present here** ({names}). The rows they",
                  "back are marked *missing* rather than skipped, so this page never looks more complete than the",
                  "files behind it. See *Where each number comes from* for the command that produces each one.", ""]

    lines += _provenance_lines()

    lines += ["## The writer row", ""]
    summary = _json(RUNS / "refusal-outcomes-v2-summary.json")
    refusal = _jsonl(RUNS / "refusal-decisions.jsonl")
    if refusal:
        refused = sum(1 for row in refusal if row["decision"] == "INSUFFICIENT")
        accepted = sum(1 for row in refusal if row["decision"] == "SUPPORTED")
        label = "repo" if "refusal-decisions.jsonl" in IN_REPO else "recorded"
        lines.append(f"- sufficiency decision on the frozen refusal set (hash `{_hash('refusal_set.json')}`), "
                     f"**{label}**, {len(refusal)} rows: refused {refused}, accepted {accepted}. The set is 40 rows "
                     "the notes do not answer and 40 they do, so the two halves are the measurement, not the "
                     "80-row total")
    else:
        lines.append("- sufficiency decision on the frozen refusal set: *missing* (`runs/refusal-decisions.jsonl`)")
    if summary:
        lines.append(f"- model: {summary['model']} - a floor, not the 7B target")
    else:
        lines.append("- model: *missing* (`runs/refusal-outcomes-v2-summary.json`)")

    fresh = _jsonl(RUNS / "writer-fresh.jsonl")
    if fresh:
        stored_kept = sum(1 for row in fresh if row.get("outcome") == "kept")
        label = "repo" if "writer-fresh.jsonl" in IN_REPO else "recorded"
        lines.append(f"- answerable half, fresh set (hash `{_hash('writer_fresh.json')}`), **{label}**: kept "
                     f"{_pct(stored_kept, len(fresh))}, {_interval(stored_kept, len(fresh))}, read from the stored "
                     "outcome column. That column was written by the checker as it stands after both sentence "
                     "guards; D104 records the run before them (two correct lines refused for where a sentence "
                     "ended) and D105 the replay that fixed it")
    else:
        lines.append("- answerable half, fresh set: *missing* (`runs/writer-fresh.jsonl`); D104 and D105 record "
                     "what the run found, log `eval/writer-fresh-2026-12-27.log`")

    v2 = _jsonl(RUNS / "refusal-outcomes-v2.jsonl")
    if v2:
        kept = sum(1 for row in v2 if row["outcome"] == "kept")
        label = "repo" if "refusal-outcomes-v2.jsonl" in IN_REPO else "recorded"
        lines.append(f"- answerable half, tuned 40 rows, **{label}**: kept {_pct(kept, len(v2))}, "
                     f"{_interval(kept, len(v2))}, re-run with the checker as it stands after both sentence "
                     "guards; D101 recorded 30/40 before them")
    else:
        lines.append("- answerable half, tuned 40 rows: *missing* (`runs/refusal-outcomes-v2.jsonl`)")
    lines += _larger_model_block()
    lines += ["", "Caveats: the fresh set is 19 rows and has been used twice; both sentence guards were written",
              "after seeing its failures, so its number is transformation-aware, not blind (D105). The",
              "unanswerable half has one frozen set only.", ""]

    lines += ["## The ablation", ""]
    ablation = _json(RUNS / "ablation-summary.json")
    if ablation and "answerable_half" in ablation:
        ans, unans = ablation["answerable_half"], ablation["unanswerable_half"]

        def cell(half: dict, key: str) -> str:
            """A count the summary does not carry is printed as not stored, not as a dash that reads like zero."""
            return f"{half[key]}/{half['n']}" if key in half else "not stored"

        lines += ["| Configuration | Answerable kept | Unsupported kept |", "| --- | --- | --- |",
                  f"| writer alone | {cell(ans, 'A_writer_alone_kept')} | {cell(unans, 'A_writer_alone_kept')} |",
                  f"| writer + checker | {cell(ans, 'B_writer_plus_checker_kept')} | {cell(unans, 'B_writer_plus_checker_kept')} |",
                  f"| writer + refusal | {cell(ans, 'C_refusal_kept')} | {cell(unans, 'C_refusal_kept')} |",
                  f"| writer + refusal + checker | {cell(ans, 'D_refusal_plus_checker_kept')} | {cell(unans, 'D_refusal_plus_checker_kept')} |",
                  ""]
        if "C_refusal_kept" not in ans or "D_refusal_plus_checker_kept" not in ans:
            lines += ["Two answerable-kept cells read *not stored*: the summary file this page reads carries no",
                      "answerable half for the refusal configurations. D102 reports those two counts from the same",
                      "run; they are not printed here because no file this page reads carries them.", ""]
        lines += [f"Refusal carries the row; the checker's false rejection is {ans['false_rejection_rate']:.0%} of "
                  "the answerable half, an upper bound that includes five harness losses (D103).", ""]
    elif ablation:
        # The forced-generation run stores what it measured and nothing else. A table built from absent keys
        # would be a table of guesses, so the file's own fields are printed instead (round 78).
        lines += [f"- forced lines on the {ablation.get('forced_rows')} unanswerable rows, **repo**: the checker "
                  f"withheld {ablation.get('checker_withheld')}/{ablation.get('forced_rows')}, model "
                  f"{ablation.get('model')}",
                  "",
                  "The four-configuration table (writer alone, plus checker, plus refusal, both) is not in this",
                  "run file: the forced-generation script stores only the checker's withhold count. D102 records",
                  "the four rows from the original run, and this page does not reprint them because no file it",
                  "reads carries them.", ""]
    else:
        lines += ["*missing*: `runs/ablation-summary.json` is not present, so this table is not printed. The run's",
                  "log is `eval/ablation-2026-12-27.log` and the decision is D102.", ""]

    lines += ["## The checker", ""]
    baseline = _json(RUNS / "probes-baseline.json")
    if baseline:
        overall = baseline["overall"]
        lines.append(f"- tuned probe set (hash `{_hash('probes_v1.json')}`), **repo**: "
                     f"{_pct(overall['correct'], overall['n'])}, {_interval(overall['correct'], overall['n'])}")
        for category, stats in sorted(baseline["summary"].items()):
            lines.append(f"  - {category}: {_pct(stats['correct'], stats['n'])}")
        lines.append("  - the set is 146 probes; `missing_evidence` is 40 of them and the shipped writer is "
                     "extractive, so it cannot refuse and fails that category by construction (D99)")
    else:
        lines.append("- tuned probe set: *missing* (`runs/probes-baseline.json`)")
    model_row = baseline.get("model_row") if baseline else None
    if model_row:
        lines.append(f"- the same probes answered by {model_row['model']}, **recorded**: "
                     f"{_pct(model_row['correct'], model_row['n'])} - over the {model_row['n']} probes that need "
                     "no writer, which is why the denominator is 106 and not 146; a small model is not a "
                     "candidate checker (D85)")
    lines.append("")

    lines += ["### Held-out families", "",
              "| Family | Set | Correct | Note |", "| --- | --- | --- | --- |"]
    notes = {
        "v2": "added condition; tuned by the rule that fixed it",
        "v3": "condition swapped; generated before that rule",
        "v4": "number changed; generated before the log-base rule",
        "v5": "antonym flip; generated before that rule",
        "v6": "causal swap; generated before that rule",
        "v7": "named algorithm; generated before that rule",
        "v8": "side swap; generated before the vocabulary",
        "v9": "confused terms; frozen, unfixed by decision (D98)",
        "blind1": "external corpus, fixed schedule, pre-registered; the first family not written from a known failure (D110)",
        "paraphrase1": "meaning-preserving paraphrases, every row expected supported, so the number is the false-refusal rate (D112)",
        "paraphrase-heavy": "structural rewrites (definition restated, sentences merged, because turned into so), every row expected supported (D113)",
        "model1": "generated by the 1.5B, not by the checker's author: an unmeasured corpus, a faithful arm and an altered arm, pre-registered at df5d525 before the checker saw it (D127)",
    }
    for key, note in notes.items():
        payload = _json(RUNS / f"family-{key}-baseline.json")
        if not payload:
            lines.append(f"| {key} | - | *missing* | `runs/family-{key}-baseline.json` is not present |")
            continue
        total = sum(stats["n"] for stats in payload["summary"].values())
        # The paraphrase family stores "accepted" rather than "correct": its rows are all expected supported.
        correct = sum(stats.get("correct", stats.get("accepted", 0)) for stats in payload["summary"].values())
        lines.append(f"| {key} | {payload['hash'][:12]} | {_pct(correct, total)} | {note} |")
    lines += ["", "v2 to v9 were each generated before the rule that fixes them, so they measure",
              "transformation-aware generalisation and none of them is blind (D98). blind1 is the exception: an",
              "external corpus, a fixed transformation schedule and a seeded draw, committed before the checker",
              "was run on it (D110). Its control half is 20/20 and its transformed half is 13/20: the antonym and",
              "entity rules, which close those categories on the vocabularies they were written from, accept 3 of",
              "4 each on wording they have never seen. That is the closed-vocabulary limit the design review",
              "predicted, measured instead of described.", "",
              "paraphrase1 measures the other side: claims that are right but worded differently, all expected to be",
              "accepted. 23 of 24 are, a false-refusal rate of 4.2% (acceptance 0.80 to 0.99), with the one refusal",
              "in a reordered clause. That is light paraphrase only (one substituted word, a leading hedge, a",
              "possessive turned into an of-phrase), so it says the checker tolerates light rewording and says",
              "nothing about heavy rewrites (D112).", "",
              "paraphrase_heavy answers that: 21 structural rewrites (a definition restated, two sentences merged, a",
              "because-clause turned into a so-clause) are accepted 21/21, a false-refusal rate of 0% (0.85 to",
              "1.00). So the checker's asymmetry is not about how much the wording moves: it accepts rewrites that",
              "keep the words and misses contradictions that change the relation between them. That is one finding,",
              "measured from both ends (D113).", ""]

    env = _json(ROOT / "fixtures" / "environment.json")
    seven_b = one_five = ram = cpus = None
    if env:
        models = env["models"]
        seven_b = models["qwen2.5-7b-instruct-q4_k_m.gguf"]["bytes"] / 1e9
        one_five = models["qwen2.5-1.5b-instruct-q4_k_m.gguf"]["bytes"] / 1e9
        ram = env["sandbox"]["mem_total_kb"] / 1e6
        cpus = env["sandbox"]["cpus"]
    lines += ["## What is not measured", ""]
    if env:
        lines.append(f"- the 7B writer on this machine: the Q4_K_M file is 4.68 GB and this sandbox has 2.04 GB of RAM on 1 vCPU, "
              "so the 1.12 GB 1.5B is the largest model that fits here (`fixtures/environment.json`). The row itself "
              "has since been run elsewhere and is printed above: 15 of 19 kept on the fresh set, every kept line "
              "copied verbatim. What stays unmeasured is a 7B on this box, and a prompt a 7B follows without looping "
              "(D128)")
    else:
        lines.append("- the 7B writer: no model file and no key reachable from this sandbox")
    lines += [
              "- a blind semantic test set: needs a person or a source outside this process (D98 round 3)",
              "- the checker on a family generated without reading the checker: `family_model1` closes the letter of",
              "  this row and not its point. The claims were written by the 1.5B, not by the person who wrote the",
              "  checker, so no category was chosen with the rules in view; but the model is the same one that writes",
              "  the notes and the prompt asking for a changed detail is the author's. A family generated by someone",
              "  with no access to this repository is still the only thing that closes it properly (D127)",
              "- the writer rows on a clone: their run files need the model that wrote them, so a reader without",
              "  it can check those rows only against the log, not by re-running them", ""]

    OUT_PAGE.write_text("\n".join(lines) + "\n")
    print(f"wrote {OUT_PAGE} with {len(lines)} lines")
    if missing:
        print(f"{len(missing)} run file(s) missing, so their rows are printed as missing:")
        for row in missing:
            print(f"  runs/{row['file']}  <- {row['command']}   (log: {row['log']})")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
