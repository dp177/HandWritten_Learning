# Loop state

For whoever picks this up next. Updated at the end of every round. If this file
disagrees with DECISIONS.md or NOTES.md, those are the record and this is the
summary; fix this file.

## Commit gate (learned the hard way, twice)

Never chain a commit after a test run with `;` or after a pipeline: `pytest | tail` returns tail's
status, so a red suite commits anyway. This happened twice (round 59, round 62) and both times the fix
was a follow-up commit. Use:

    set -o pipefail; if PYTHONPATH=src:. /tmp/clean/.venv/bin/python -m pytest tests -q | tail -2; then
      git add -A && git commit ... && git push ...
    else
      echo "SUITE RED, NOT COMMITTING"
    fi

Also: a new rule's tests must assert the rule's own check (`result.checks["..."]`) when an older rule
may decide the verdict first; three tests this run asserted a verdict another rule owns and failed for
that reason alone.

## Latest round

Round 99, 2026-12-28: what fits measured (D125). Against 1.73 GB of available memory: the 1.5B Q4_K_M (1.12 GB)
fits, a **3B at Q2_K (1.38 GB) loads and generates**, a 3B at Q4_K_M (2.10 GB) does not, and a 7B at Q2_K (3.02 GB)
does not. So the floor is parameters-against-precision, not a single model. The 3B head-to-head is 3 of 20 rows and
not a result (1 kept against the 1.5B's 2 on the same rows); a row on the 3B costs more than one 112-second slice,
so it needs one row per run or more cores.

Standing: unchanged; suite 231 passed. The published writer rows stay on the 1.5B.

Next: finish the 3B head-to-head from the stored file one row at a time, or take the reviewer's open question. Also
worth noting: the loop has been running ~7 hours and every cheap measurement on this hardware is now done.


Round 98, 2026-12-28: the README verified from a fresh clone of GitHub into /tmp/verify, fresh venv, every command
in the two tables run in order. Everything reproduced exactly: probes 106/146, blind1 33/40, paraphrase1 23/24,
paraphrase_heavy 21/21, families v2-v8 all perfect, suite 231 passed, `make_results.py` regenerating an identical
RESULTS.md, and the three pre-registration commits present. One real mismatch found and fixed:
`measure_ablation.py` imported `llama_cpp` above the work, so a clone without the model failed even though the
table is computed from stored rows; the import is now inside the generation branch, and the README marks which
commands need the model file.

Standing: unchanged (see round 97); suite 231 passed.

Next: the loop's own remaining question, or whatever main redirects to.


Round 97, 2026-12-28: the legibility pass, per main's instruction that a reviewer gives the repo five minutes. The
README now opens with the problem in two sentences, the pipeline in one paragraph, and the three things that must be
visible above the fold: a kept line passed deterministic checks and is not claimed semantically correct; the writer
row is a 1.5B on a 2 GB one-vCPU box and the 7B is a hardware limit; the blind and paraphrase families were
pre-registered before the checker saw them. Two tables follow, "numbers that hold" and "numbers that do not hold",
each row with the command that reproduces it. The synthetic-pages warning and the tool description moved into their
own short section rather than being lost in the rewrite; the stale 219-test figure is now 231.

Standing: unchanged from round 96 (see below); suite 231 passed.

Next: whatever main redirects to, or the reviewer's remaining question, which is whether any non-list check is worth
building at all now that the vocabulary limit has three measured faces.


Round 96, 2026-12-28: the section comparison is complete (D124). The book's second half is three sections, so
round 95 already covered all of them: prose arm 0 kept / 17 uncited, skeleton 5 kept / 6 withheld / 4 uncited with
2 of the 5 kept lines copied. The skeleton does **not** become the default: five lines across three sections is a
direction, not a rate, and with the prose arm at zero kept there is no copied share to compare against. What did
change is the README, which now says the local writer's section prompt produces no cited line with this model and
that the variant produces five, two of them copies. Suite 231 passed.

Standing: repair prompt shipped (D119); skeleton variant in the one-line path (D122); writer tuned 31/40 single
pass, fresh2 13/20; shipped repair frozen 40/40 with 4 copies, fresh 20/20 with 0; refusal 40/40 both ways;
ablation A 40/40|40/40, B 31/40|3/40, C 40/40|0/40, D 31/40|0/40; checker 106/146; families v2-v8 closed,
v9 8/34, blind1 33/40, paraphrase1 23/24, paraphrase_heavy 21/21.

Next: the writer is at the end of what prompt shape can do on this hardware. The highest-value remaining work is
either the 7B on a machine that can hold it (fixtures/environment.json says what is needed), or the README/SCORECARD
pass that makes the whole set of numbers legible to a reviewer in one place.


Round 95, 2026-12-28: the section prompt measured on 3.1-3.3 (D123). Shipped prose arm: 0 kept, 17 uncited — this
model writes bullets with no `[E<n>]` citation at all, so every line is dropped before the checker sees it. Skeleton
arm: 5 kept, 6 withheld, 4 uncited, 2 of the 5 kept lines verbatim copies. Two parser fixes found by reading the
reply: `LINE 1:` and `[E1]` inside the quoted sentence. Not shipped: three sections, one sample each, and five kept
lines is not a rate.

Standing: repair prompt shipped (D119); skeleton variant in the one-line path (D122); writer tuned 31/40 single
pass, fresh2 13/20; shipped repair frozen 40/40 with 4 copies, fresh 20/20 with 0; refusal 40/40 both ways;
ablation A 40/40|40/40, B 31/40|3/40, C 40/40|0/40, D 31/40|0/40; checker 106/146; families v2-v8 closed,
v9 8/34, blind1 33/40, paraphrase1 23/24, paraphrase_heavy 21/21. Suite 230 passed.

Next: extend the section comparison to every section the eval writes, with the notes' word ceiling, and only then
decide the section default.


Round 94, 2026-12-28: the skeleton variant is in the code (D122), behind `prompt_variant="skeleton"`, with the
model's QUOTE resolved to the span that contains it and an unmatched quote recorded as uncited. Full eval
unchanged: extractive 17/17, naive 14/17 to 17/17, bad-citation 25/25 with control 10/10, retrieval rows unchanged;
suite 230 passing. Not the default: the variant covers the one-line probe path, and the section task's prompt is a
separate measurement.

Standing: repair prompt shipped (D119); writer tuned 31/40 single pass, fresh2 13/20; shipped repair frozen 40/40
with 4 copies, fresh 20/20 with 0; refusal 40/40 both ways; ablation A 40/40|40/40, B 31/40|3/40, C 40/40|0/40,
D 31/40|0/40; checker 106/146; families v2-v8 closed, v9 8/34, blind1 33/40, paraphrase1 23/24,
paraphrase_heavy 21/21.

Next: the section task's prompt, which is where the product actually writes notes. Measure the skeleton shape
there against the shipped prose section prompt on the same sections, and ship only if every control holds.


Round 93, 2026-12-28: the prompt-shape comparison made symmetric (D121). The confound was that the shipped arm was
handed an unlabelled evidence block, so the model was asked to cite `[E<n>]` labels that did not exist. With the
evidence labelled and the citation resolved on both arms: **shipped prose prompt 0/9 kept (4 of 9 uncited), harness
LINE:/QUOTE: prompt 7/10** on the same rows. Nothing shipped: the skeleton needs the QUOTE line wired into
`write_one`'s span resolution, which is a parser change that needs its own eval.

Standing: repair prompt shipped (D119); writer tuned 31/40 single pass, fresh2 13/20; shipped repair frozen 40/40
with 4 copies, fresh 20/20 with 0; refusal 40/40 both ways; ablation A 40/40|40/40, B 31/40|3/40, C 40/40|0/40,
D 31/40|0/40; checker 106/146; families v2-v8 closed, v9 8/34, blind1 33/40, paraphrase1 23/24,
paraphrase_heavy 21/21. Suite 226 passed.

Next: add the skeleton variant with QUOTE-line span resolution in the probe path, run the full eval, and ship it if
every control holds; then re-run both arms on twenty rows to replace the nine-row sample with a rate.


Round 92, 2026-12-28: the prompt-shape comparison ran on ten rows and is confounded (D120). Shipped prose
first-pass prompt 1/10 kept against the harness's 7/10 on the same rows, but the two arms are verified
differently: the harness lets the model choose its quote, the shipped line was checked against the row's own
source sentence because the script did not resolve the `[E<n>]` citation. Nothing ships; the next measurement
resolves the citation so the arms are symmetric.

Standing: repair prompt shipped (D119, 12 of 16 written lines); writer tuned 31/40 single pass, fresh2 13/20;
shipped repair frozen 40/40 with 4 copies, fresh 20/20 with 0; refusal 40/40 both ways; ablation A 40/40|40/40,
B 31/40|3/40, C 40/40|0/40, D 31/40|0/40; checker 106/146; families v2-v8 closed, v9 8/34, blind1 33/40,
paraphrase1 23/24, paraphrase_heavy 21/21. Suite 226 passed.

Next: re-run the comparison with the citation resolved on both arms, then decide the first-pass prompt on a
symmetric number.


Round 89, 2026-12-28: the shipped repair prompt measured on the sixteen withheld rows (D117). Result: **0 of 16
repaired by the model, 16 of 16 by the quote fallback, 0 withheld.** So the shipped path keeps every row (40/40
and 20/20) but keeps all sixteen as verbatim copies of the evidence sentence, while the two harness prompts
produced rewrites on 6 of 9 and 5 of 7 of the same rows. Caveat that limits the comparison: this sandbox has no
Ollama server, so the shipped prompt ran on a raw prompt rather than through the chat template, and the model's
candidates show it echoing the rejection reason instead of writing a line. Two prompts under one call format, not
product versus harness.

Standing: tuned 31/40 single pass, fresh2 13/20 single pass, shipped repair 0 model repairs / 16 quote fallbacks,
writer fresh 19/19, refusal 40/40 both ways, ablation A 40/40|40/40, B 31/40|3/40, C 40/40|0/40, D 31/40|0/40,
checker 106/146, families v2-v8 closed, v9 8/34, blind1 33/40, paraphrase1 23/24, paraphrase_heavy 21/21. Suite
223 passed.

Next: settle whether the shipped repair prompt should be replaced, either by running it through a real chat
template built from the GGUF metadata, or by putting the two numbers and the caveat to the reviewer.


Round 88, 2026-12-28: a correction, caught by opening the code instead of the scripts (D116). The
repair-with-the-checker's-reason path that D114 measured and D115 "made the default" has been the shipped default
since D53/D59 (`verify_blocks` + `Settings.repair_attempt="append"` + `OllamaWriter.repair_claim`, pinned by
`tests/test_repair_default.py`). Nothing needed wiring; no default changed. The cause: every writer row this repo
publishes comes from `measure_outcomes_v2.py`, which calls `verify_claim` directly with no `repair_fn`, so all of
them are single-pass numbers and the shipped repair has never been measured on these sets. D114/D115 stand only as
the size of the gain with a harness prompt (frozen 31->37/40, fresh 13->18/20).

Standing unchanged: tuned 31/40 single pass, fresh2 13/20 single pass, writer fresh 19/19, refusal 40/40 both
ways, ablation A 40/40|40/40, B 31/40|3/40, C 40/40|0/40, D 31/40|0/40, checker 106/146, families v2-v8 closed,
v9 8/34, blind1 33/40, paraphrase1 23/24, paraphrase_heavy 21/21. Suite 223 passed.

Next: measure the shipped repair prompt (`repair_claim`, style `append`) on the frozen nine and the fresh seven
withheld rows, so the repo can state what the pipeline achieves rather than what a harness prompt achieves.


Round 87, 2026-12-28: the repair gain reproduced on a fresh answerable set (D115). `answerable_fresh2`
(pre-registered, hash 5b7d61b45a22, twenty rows from the external corpora): first pass 13/20, repaired 5 of 7,
final 18/20. On the tuned set the same path went 31/40 to 37/40 with 6 of 9 repaired, so the rate is stable
across two sets and the fresh set simply starts harder. **Decision: repair becomes the default path**; the code
change is next round.

Standing: fresh2 13/20 first pass, 18/20 with repair; tuned 31/40, 37/40 with repair; writer fresh 19/19; refusal
40/40 both ways; ablation A 40/40|40/40, B 31/40|3/40, C 40/40|0/40, D 31/40|0/40; checker 106/146; families
v2-v8 closed, v9 8/34, blind1 33/40, paraphrase1 23/24, paraphrase_heavy 21/21. Suite 223 passed.

Next: wire repair into the shipped writer as the default, run the full eval to confirm nothing else moves, add
the fresh2 row to RESULTS.md with a test, then report.


Round 85, 2026-12-27: the writer row moves without a bigger model (D114). Re-asking the model once, with the
checker's refusal reason in the prompt, for the nine rows the checker withheld: **6 of 9 repaired, first pass
31/40, final 37/40**, above the review's 36/40 target, for nine extra generations. The six repairs are the rows
whose refusal reason was actionable (reversed pair, missing qualifiers, a universal where the quote hedges); the
three that stayed withheld are two table-of-contents format failures and one where the quote's qualifiers leave
nothing to write. Not default yet: it needs a fresh answerable set to confirm, per the project's own gate.

README also carries the three-sided verifier finding now (blind1 13/20 transformed contradictions refused,
paraphrase1 23/24, paraphrase_heavy 21/21) instead of the "light paraphrase only" caveat D113 superseded.

Standing: writer fresh 19/19; tuned 31/40 first pass, 37/40 with repair; pre-fix 15/40; refusal 40/40 both ways;
ablation A 40/40|40/40, B 31/40|3/40, C 40/40|0/40, D 31/40|0/40; checker 106/146; families v2-v8 closed,
v9 8/34, blind1 33/40, paraphrase1 23/24, paraphrase_heavy 21/21. Suite 222 passed.

Next: build a fresh answerable set the repair did not shape, and confirm 37/40 on it before making repair the
default.


Round 84, 2026-12-27: structural rewrites measured (D113). `family_paraphrase_heavy` (definition restated,
two sentences merged, because turned into so; pre-registered as b2da1e4) is accepted **21/21, false refusal 0%
(0.85-1.00)**. With D110 (13/20 transformed contradictions refused) and D112 (23/24 light paraphrases accepted)
the checker's property is now measured from three sides: its failures are about whether the relation between
words changed, not about how far the wording moved. Passive-to-active was dropped before measuring because the
regex produced broken sentences.

Standing: blind1 33/40; paraphrase1 23/24; paraphrase_heavy 21/21; checker 106/146; v2-v8 closed, v9 8/34;
refusal 40/40 both ways; fresh 19/19; tuned 31/40; pre-fix 15/40; ablation A 40/40|40/40, B 31/40|3/40,
C 40/40|0/40, D 31/40|0/40. Suite 222 passed, no skips.

Next: the three-sided finding wants one sentence in the README's verifier section (the asymmetry paragraph now
says "light paraphrase only", which D113 supersedes), then the depth question the reviewer left open: whether any
non-list check is worth building at all, given the reviewer already said no.


Round 82, 2026-12-27: the false-refusal half measured (D112). A pre-registered paraphrase family (six unseen
Wikipedia articles, five meaning-preserving transformations, quota per transformation, committed as c291fb9
before the measure script existed) scores **23/24 accepted, false-refusal 4.2% (0.80-0.99)**: synonym 8/8, hedge
8/8, possessive 3/3, digit-to-word 1/1, clause reordering 3/4. With D110 that makes the checker's asymmetry
explicit: it accepts unfamiliar phrasing and misses unfamiliar contradictions, which is a vocabulary limit, not a
conservatism. Caveat: light paraphrases only.

Standing: blind1 33/40; paraphrase1 23/24; checker 106/146; v2-v8 closed, v9 8/34 frozen; refusal 40/40 both
ways; fresh 19/19; tuned 31/40; pre-fix 15/40; ablation A 40/40|40/40, B 31/40|3/40, C 40/40|0/40, D 31/40|0/40.
Suite 219 passed.

Next: with both sides of the ledger measured, the honest remaining work is depth, not breadth: a heavy-rewrite
paraphrase set (voice change, clause merge) is the obvious next measurement, and the README has to carry the
"passed the deterministic checks, not verified semantically correct" distinction the reviewer insisted on.


Round 81, 2026-12-27: the design question went to the reviewer and came back decided (D111, verbatim in
`critique/2026-12-27-blind-family-limitation.md`). Keep the two list-driven rules, publish the measured
limitation, do not build a mechanically derived dictionary (still vocabulary-dependent, and it would contaminate
the blind corpus) and do not put a model in the verify path. The reviewer's own strongest objection: the verifier
misses 75% of the tested antonym/entity contradictions, so the project may claim "passed the deterministic
checks" but not "verified semantically correct". It also caught an error in my question: seven families are
closed (v2-v8), not eight.

Next, by its instruction: freeze the checker and this benchmark; measure **valid paraphrases from unseen
sources** (false refusals), which is the missing half of the ledger before any replacement is designed.

Standing: blind1 33/40 (control 20/20, number 4/4, negation 4/4, condition 3/4, antonym 1/4, entity 1/4);
checker 106/146; families v2-v8 closed, v9 8/34 frozen; refusal 40/40 both ways; fresh 19/19; tuned 31/40;
pre-fix 15/40; ablation A 40/40|40/40, B 31/40|3/40, C 40/40|0/40, D 31/40|0/40. Suite 216 passed.


Round 80, 2026-12-27: the 7B hole priced in hardware, and the first blind family measured (D110). The machine is
1 vCPU and 2.04 GB of RAM; the 7B Q4_K_M is 4.68 GB, so the 1.12 GB 1.5B is the largest model that fits and the
floor is hardware, not a choice. `fixtures/environment.json` carries the sizes and the commands, and RESULTS.md
prints them instead of "no endpoint". The blind family (four Wikipedia articles, fixed schedule, seed 20261227,
generator and set committed as a75c3d0 before any measurement) scores **33/40 = 0.825 (0.68-0.91)**: control
20/20, number 4/4, negation 4/4, condition 3/4, antonym 1/4, entity 1/4. The failure is the closed-vocabulary
limit the review predicted, now measured.

Standing: checker 106/146 tuned; families v2-v8 perfect, v9 8/34 frozen, blind1 33/40; refusal 40/40 both ways;
fresh 19/19; tuned 31/40; pre-fix 15/40; ablation A 40/40|40/40, B 31/40|3/40, C 40/40|0/40, D 31/40|0/40.
Suite 216 passed, no skips.

Next: the antonym/entity vocabulary limit has a number, so the decision is explicit: keep it as a measured
limitation (the review froze new vocabulary) or replace the two list-driven rules with an entailment check. The
second goes to the reviewer before any code.


Round 79, 2026-12-27: the ablation table is computed from the stored runs instead of restated from D102 (D109),
the pre-fix 40-row run reproduced exactly (kept 15/40, withheld 25/40, refused 40/40), and the two parser
variants were re-parsed from stored replies. Every run file RESULTS.md reads is now in the repo, `make_results.py`
exits 0 on a clean clone, and the suite is 213 passed with **no skips**: every stored number is checked by a test
that runs on a clone.

Standing: ablation A 40/40 / 40/40, B 31/40 / 3/40, C 40/40 / 0/40, D 31/40 / 0/40 (false rejection 22.5%);
refusal 40/40 both ways; fresh 19/19; tuned 31/40; pre-fix 15/40; parsers 31/31/30; checker 106/146 with 40/40
supported; families v2-v8 perfect, v9 8/34 frozen.

Next: the biggest hole in "What is not measured". The blind test set needs a source outside this process; the
7B needs a GPU. Price both honestly, then take whichever can be closed here.


Round 78, 2026-12-27: the writer runs reproduced from scratch on a fresh sandbox (D108). Fresh answerable set
19/19 (0.83-1.00) and refusal 40/40 both ways (0.91-1.00) reproduced exactly; two numbers moved, both where the
sentence guards predict: the tuned answerable half is 31/40 = 0.775 (0.62-0.88) against D101's pre-guard 30/40,
and the checker catches 37/40 forced unsupported lines against D102's 39/40. Nothing that was accepted became
refused. `RESULTS.md` regenerated with every row read from a file in the repo and exits 0 on a clean clone.
Suite 205 passed, 8 skipped. Pushed 6e3ac65.

Standing: fresh 19/19, tuned 31/40, refusal 40/40 both ways, forced ablation checker-withheld 37/40, checker
106/146 with 40/40 supported, families v2-v8 perfect and v9 8/34 frozen.

Next: the four remaining skipped run files (parser variants v2b/v2c, the pre-fix 40-row outcomes and its
summary), then the biggest hole in "What is not measured": the blind test set or the 7B.


Round 77, 2026-12-27: `RESULTS.md` read as a stranger would read it (D107). Four defects, all in the page
rather than in the pipeline: the fresh-set row printed its row count as its verified count; the generator
degraded silently when a run file was absent (and exited 0); the ablation printed `-` where the summary has no
key; and the suite was red on a clean clone (13 failed) because thirteen tests read run files that `runs/`
keeps out of the repo. All four fixed. The 1.5B model is reachable from a fresh sandbox (prebuilt CPU wheel +
Q4_K_M GGUF), so the fresh answerable set was re-executed from scratch: 19/19 = 1.000 (0.83-1.00), matching
D105, and `runs/writer-fresh.jsonl` plus the deterministic probe and family run files are now committed.
Suite: 200 passed, 13 skipped on a clean clone; the skips name the command that produces each missing file.
README/SCORECARD test counts corrected (97 and 140 were both stale).

Standing: writer fresh answerable half 19/19 (reproduced, file in repo); tuned 30/40, unanswerable 40/40
refused, ablation A 40/40 B 1/40 C 0/40 D 0/40, checker 106/146 with 40/40 supported, families v2-v8 perfect
and v9 8/34 frozen. Those writer and ablation rows are recorded, not repo-backed: their run files are missing.

Next: reproduce the 80-row refusal run, the tuned 40-row outcomes and the ablation with the same model (about
160 generations, ~12s each, resumable), then regenerate RESULTS.md so every row on it is repo-backed.


Round 76, 2026-12-27: `RESULTS.md` is generated from the run files by `scripts/make_results.py` (D106). The
first run found a stored bug: the tuned set's interval read [0.193, 0.68] for 106/146 because the model-row
printing reassigned `lo`/`hi`; it now stores [0.649, 0.792] and a test pins it. RESULTS.md is the page to
trust; README holds the per-change table and LOOP-STATE the working state, and both should agree with it.

Standing: writer answerable half 19/19 (fresh, used twice) and 30/40 (tuned); unanswerable half 40/40 refused;
ablation A 40/40, B 1/40, C 0/40, D 0/40; checker tuned 106/146 with 40/40 supported; families v2-v8 perfect,
v9 8/34 frozen.

Next: reconcile README and LOOP-STATE against RESULTS.md, then a third fresh answerable set (blind) or the 7B
if a GPU becomes reachable.

## Latest round

Round 75, 2026-12-27: the held-back sentence guard passed every control and shipped (D105). Fresh answerable
set 16/19 -> 19/19 (interval 0.83-1.00); tuned 106/146, families v2 40/40, v5 18/18, v9 8/34 unchanged;
extractive 17/17 with nothing withheld, naive 14/17 then 17/17, bad-citation 25/25 with control 10/10, audits
17/20, 11/12, 12/12; suite 202 passing, no xfail. Log: `eval/sentence-guard-shipped-2026-12-27.log`.

Standing: writer answerable half 19/19 (fresh, used twice), 30/40 (tuned); unanswerable half 40/40 refused;
ablation A 40/40, B 1/40, C 0/40, D 0/40; checker tuned 106/146 with 40/40 supported.

Next: a third fresh answerable set to confirm 19/19 blind, or the 7B if a GPU becomes reachable. Everything
else in the review's four rounds is now measured.

## Latest round

Round 74, 2026-12-27: fresh answerable set for the writer harness (D104). `fixtures/probes/writer_fresh.json`
(hash `d4557e9ac22b`, 19 rows from the families' untouched control sentences, answerable by construction):
kept 16/19 = 0.842 (0.62-0.94) against the tuned set's 30/40. Found and fixed a rule bug: a line that is
exactly one sentence of a two-sentence quote was refused as a dropped condition. A second guard for the same
bug in the conditions rule is written in `patches/2026-12-27-sentence-guards.patch` and pinned by an xfail
test; it takes the set to 19/19 but the eval could not finish in the window, so it ships only after that
control passes. Log: `eval/writer-fresh-2026-12-27.log`.

Next: apply the held-back guard, run the full eval (extractive 17/17, control 10/10), ship or reject on that
number, then report the answerable half at 19/19 or 16/19 accordingly.

## Latest round

Round 73, 2026-12-27: classified the ten withheld rows and stopped tuning the parser (D103). Five are model
format failures (table of contents, QUOTE with no LINE), five are parser shapes (both markers on one line);
none is the checker being strict. Marker-aware parser scored 24/40, round-71b 27/40, shipped round-71 30/40:
three defensible variants, an order the reasoning did not predict, so the 40-row set can no longer choose.
Ablation's 10/40 false rejection is an upper bound including five harness losses. Log:
`eval/parser-variants-2026-12-27.log`.

Next: a fresh answerable set generated the same way and never used to choose a parser, if the writer row is
still where the work is.

## Latest round

Round 72, 2026-12-27: the ablation (D102). Same 80 frozen rows, 40 forced generations on the unanswerable
half. A writer alone 40/40 unsupported kept; B writer+checker 1/40; C writer+refusal 0/40; D both 0/40.
Answerable kept: A 40, B 30, C 40, D 30. Refusal removes everything at no cost; the checker catches 39/40
but withholds 25% of answerable rows against a 2pp tolerance. The one false accept invents a structure the
notes never mention and passes because the quote shares its vocabulary. Log: `eval/ablation-2026-12-27.log`.

Next: refusal is the primary safeguard; no more rule work until a writer exists whose false-rejection cost
is measured and acceptable. The remaining lever is the model (7B), or a subject-coverage check that waits
behind that measurement.

## Latest round

Round 71, 2026-12-27: harness fixed and the row re-measured (D101). Writer emits `LINE:`/`QUOTE:`, parser
takes one line, model's own quote used when verbatim in the evidence: kept 15/40 -> 30/40, withheld 25 ->
10 (target 36/40), model unchanged. 10 remaining failures are the model's (5 contradicted, 5 insufficient);
only 14 of 40 citations were verbatim, 26 heuristic fallbacks. A second parser change scored 27/40 and was
rejected (`scripts/reparse_outcomes.py` replays stored replies for free). Log:
`eval/refusal-outcomes-v2-2026-12-27.log`.

Next: no more harness changes without a measured reason. Either the review's ablation (writer alone, writer
+ refusal, writer + checker, both) on the same frozen rows, or a statement that the row needs the 7B.

## Latest round

Round 70, 2026-12-27: three-way outcomes on the frozen refusal set (D100). Unanswerable half refused
40/40; answerable half kept 15/40, withheld 25/40 (target 36/40), Qwen2.5-1.5B Q4 CPU. Cause from the
rows: 37 of 40 outputs are multi-sentence despite the instruction and 17 carry a preamble; all 3
single-sentence outputs were kept. Two harness limits: the quote is assigned by a word-overlap heuristic
rather than by the writer, and the parser does not take just the first sentence. Log:
`eval/refusal-outcomes-2026-12-27.log`.

Next: writer emits its own quote and one line, parser takes the first sentence and drops the preamble,
then re-measure the same frozen rows (hash `41b8f13a909d`) so the numbers stay comparable.

## Latest round

Round 69, 2026-12-27: the refusal row is frozen and measured (D99). `fixtures/probes/refusal_set.json`
(hash `41b8f13a909d`): 40 requirements the notes do not answer, 40 they do, same top-3 retrieval on both
halves. `scripts/measure_refusal.py` with Qwen2.5-1.5B Q4 on CPU: refusal 40/40 (0.91-1.00), acceptance
40/40 (0.91-1.00), against the review's targets of 38/40 and 36/40. Labelled a floor; the 7B is
unmeasured. Log: `eval/refusal-row-2026-12-27.log`.

Next: three-way outcomes on the 80 frozen rows (writer proposes, checker verifies, count kept / repaired /
refused), which is the review's generation threshold and the first measurement where the answerable half
costs something.

## Latest round

Round 68, 2026-12-27: two things. Side pairs joined the substitution vocabulary (D97): `family_v8` 1/11
-> 11/11, `family_v9` (confused terms, generated before the change) 0/26 unchanged. Then the design
review answered the writer-versus-lists question (D98, `critique/2026-12-27-writer-vs-lists.md`): move to
the writer's refusal row, freeze the eight vocabularies, keep 0/26 visible, report refusal/generation/
blind-test numbers separately. Thresholds: refusal >= 38/40, generation >= 36/40 on matched controls,
rules worth keeping only for >= 20% relative reduction in unsupported claims at <= 2pp extra false
rejection, on two course units.

Next four rounds are the writer's refusal path. Missing_evidence 0/40 is the target; if the 7B cannot be
reached from here, report the row unmeasured rather than substituting another model.

## Latest round

Round 68, 2026-12-27: side pairs joined the substitution vocabulary (D97). `family_v8` 1/11 -> 11/11;
`family_v9` (confused terms, generated before the change) 0/26 unchanged; v2 30/30, v3 15/15, v4 24/24,
v5 10/10, v6 9/9, v7 5/5, tuned 106/106; extractive 17/17 with nothing withheld; bad-citation 25/25
with control 10/10; audits unchanged. Log: `eval/side-swap-2026-12-27.log`.

Open question with the design review (per main's instruction): keep adding vocabularies or move to the
writer's refusal row (missing_evidence 0/40). Critique to be saved under `critique/`, decision recorded,
then applied.

## Latest round

Round 67, 2026-12-27: algorithm-substitution rule by counting group members (D96). `family_v7` 0/5 ->
5/5; `family_v8` (side swap, generated before the rule) 1/11 unchanged; v2 30/30, v3 15/15, v4 24/24,
v5 10/10, v6 9/9, tuned 106/106; extractive 17/17 with nothing withheld; bad-citation 25/25 with
control 10/10; audits unchanged. Log: `eval/algorithm-swap-2026-12-27.log`.

Standing numbers: tuned 106/106; held-out v2 30/30, v3 15/15, v4 24/24, v5 10/10, v6 9/9, v7 5/5,
v8 1/11; audits 17/20. Next: side-swap rule judged on `family_v8`, with a ninth family generated
first, then argue for the writer's refusal row over more curated lists.

## Latest round

Round 66, 2026-12-27: causal-connective rule (D95). `family_v6` 0/9 -> 9/9; `family_v7` (named swap,
generated before the rule) 0/5 unchanged; v2 30/30, v3 15/15, v4 24/24, v5 10/10, tuned 106/106;
extractive 17/17 with nothing withheld; bad-citation 25/25 with control 10/10; audits unchanged. Log:
`eval/connective-flip-2026-12-27.log`.

Standing numbers: tuned 106/106; held-out v2 30/30, v3 15/15, v4 24/24, v5 10/10, v6 9/9, v7 0/5;
audits 17/20. Next: named-algorithm rule judged on `family_v7` (the entity vocabulary needs an
algorithm list), with an eighth family generated first. The 40 missing_evidence probes still need a
writer that can refuse, and that is the row that matters more than another curated list.

## Latest round

Round 65, 2026-12-27: antonym-flip rule by balance comparison (D94). `family_v5` 4/10 -> 10/10;
`family_v6` (causal swap, generated before the rule) 0/9 unchanged; v2 30/30, v3 15/15, v4 24/24,
tuned 106/106; extractive 17/17 with nothing withheld; bad-citation 25/25 with control 10/10; audits
unchanged. Log: `eval/antonym-flip-2026-12-27.log`.

Standing numbers: tuned 106/106; held-out v2 30/30, v3 15/15, v4 24/24, v5 10/10, v6 0/9; audits 17/20.
Next: causal-connective rule judged on `family_v6`, with a seventh family generated first. The 40
missing_evidence probes still need a writer that can refuse.

## Latest round

Round 64, 2026-12-27: logarithm-base rule (D93). `family_v4` 22/24 -> 24/24; `family_v5` (antonym flip,
generated before the rule) 4/10 unchanged; `family_v2` 30/30, `family_v3` 15/15, tuned set 106/106;
extractive 17/17 with nothing withheld; bad-citation 25/25 with control 10/10; audits unchanged. Log:
`eval/log-base-2026-12-27.log`.

Standing numbers: tuned 106/106; held-out v2 30/30, v3 15/15, v4 24/24, v5 4/10; audits 17/20.
Next: antonym-flip rule judged on `family_v5`, with a sixth family generated first. The 40
missing_evidence probes still need a writer that can refuse.

## Latest round

Round 63, 2026-12-27: added-condition overlap guard now measures recall against the quote (0.8) instead
of Jaccard of the pair (D92). `family_v2` 26/30 -> 30/30; `family_v3` 15/15 unchanged; `family_v4`
(number changed, generated before the change) 22/24 unchanged; tuned set 106/106; extractive 17/17 with
nothing withheld; bad-citation 25/25 with control 10/10; audits 12/12, 11/12, 17/20. Log:
`eval/overlap-guard-2026-12-27.log`.

Standing numbers: tuned 106/106 claim probes; held-out v2 30/30, v3 15/15, v4 22/24; audits 17/20.
Next: the two `family_v4` failures (changed quantity accepted); generate a fifth family first. The 40
missing_evidence probes still need a writer that can refuse.

## Latest round

Round 62, 2026-12-27: added-condition rule (D91). `family_v2` 13/30 -> 26/30; `family_v3` (generated
before the rule, held out) 12/15 -> 15/15; controls 10/10 and 8/8; tuned set 106/106; extractive 17/17
with nothing withheld; bad-citation 25/25 with control 10/10; audits 12/12, 11/12, 17/20 all unchanged.
Log: `eval/added-condition-rule-2026-12-27.log`.

Next: read the four remaining `family_v2` failures (conditions the marker list misses). Generate the
next family before writing the next rule. The 40 missing_evidence probes remain the writer's row and
need the generative writer / 7B.

## Latest round

Round 61, 2026-12-27: two things. The bound-direction rule finished the tuned set (D89: claim probes
106/106, all probes 106/146 = 0.726, every control unchanged). Then a held-out family the checker was
never written against (D90): `family_v2`, 30 added-condition probes plus 10 controls, 13/30 = 0.433
against a 10/10 control. Logs: `eval/bound-direction-2026-12-27.log`,
`eval/family-v2-baseline-2026-12-27.log`.

Next: add a general rule for "the claim is narrower than its quote through a condition", measured
against `family_v2`, with a third family (condition swapped, not added) generated and held back so the
next measurement is again untuned. Report every checker number against both sets from now on.

## Latest round

Round 61, 2026-12-27: bound-direction rule (D89). inverted_ratio 8/8; claim probes 106/106; all probes
106/146 = 0.726; every control unchanged (supported 40/40, control 10/10, extractive 17/17 with
nothing withheld, audits 12/12, 11/12, 17/20). Recorded that the probe set is exhausted as a measure of
the checker and the audits are the estimate. Log: `eval/bound-direction-2026-12-27.log`.

Next, in priority order: (1) the 40 missing_evidence probes need a writer that can refuse, which is the
refusal-rate row the project exists to report, and the 7B is still unmeasured; (2) a new probe family
generated without reading the checker would give the checker something untuned to face; (3) the entity
set is a closed list of twelve.

## Latest round

Round 60, 2026-12-27: dropped-condition rule (D88): a claim whose words are a subsequence of its
quote's, with the cut carrying a qualifier or number, is INSUFFICIENT. dropped_condition 10/16 ->
16/16; claim probes 105/106 = 0.991; all probes 105/146 = 0.719. Supported 40/40, extractive 17/17
with nothing withheld, control 10/10, audits unchanged. Log: `eval/dropped-condition-2026-12-27.log`.
Remaining: one inverted_ratio case out of eight; the 40 missing_evidence probes are the writer's row
and need the 7B; the entity set is a closed list of twelve and wants extending.

## Latest round

Round 59, 2026-12-27: entity-swap rule (D87), closed set of twelve structures plus a 0.6 overlap
guard. wrong_entity 25/30 -> 30/30; claim probes 99/106 = 0.934; all probes 99/146 = 0.678. Supported
40/40, control 10/10, audits 12/12, 11/12, 17/20, faithfulness all unchanged. Log:
`eval/entity-swap-2026-12-27.log`. Remaining soft spot: dropped_condition 10/16. Next candidates:
dropped_condition, then extending the entity set (a swap outside the twelve is invisible), and the 7B
model row is still unmeasured.

## Latest round

Round 58, 2026-12-27: quantifier-flip rule in `verifier.py` (D86). Negation probes 6/12 -> 12/12,
claim probes 88/106 -> 94/106 (0.887), all probes 88/146 -> 94/146 (0.644); supported 40/40, control
10/10, wrong-citation 25/25, audits 12/12, 11/12, 17/20 unchanged. Two versions rejected first: one
lost a self-quote on the supported set, one compared across sentences. Log:
`eval/quantifier-polarity-2026-12-27.log`. Next candidates: wrong_entity 25/30 and dropped_condition
10/16 are the remaining soft spots; the 7B model row is still unmeasured.

## Latest round

Round 57, 2026-12-27: filled the model row locally. llama-cpp-python CPU wheel + Qwen2.5-1.5B-
Instruct Q4_K_M; `scripts/model_row_local.py` is resumable and writes the importer's format. 106
claim probes, 132 s. Model 53/106 = 0.500 (0.41-0.59) against the rules' 88/106 = 0.830; 0/30 entity
swaps, 0/16 dropped conditions, 8/8 inverted ratios vs the rules' 7/8. Not adopted as a checker (D85).
Row printed by `scripts/measure_probes.py` under its own heading. Log:
`eval/model-row-local-2026-12-27.log`. Also fixed a test that wrote a fake verdict fixture and deleted
it, which destroyed the real row (importer now takes an out path; the test scores into tmp_path). Next: the 7B on a GPU is still unmeasured; everything else in
the queue is unblocked, so pick the largest remaining weakness (negation 6/12 and dropped_condition
10/16 are the rules' own soft spots) with a positive control and one unseen transformation family.

## Latest round

Round 56, 2026-12-27: made D84 real. `run_section(..., depth=)`, `--depth` on the CLI,
`DEFAULT_DEPTH_BAND = "standard"`; the measured band is returned as `measured_depth_band` and no
longer sets the length. Section 3.1: default 6 lines, deep 9, brief 4, measured band standard in all
three. Eval prints both numbers (measurement 4/12 = 0.333, shipped default 6/12 = 0.5). Fixed the
CLI's `--json` crash on DraftBlock. 152 tests passing. Next: the model-backed contradiction check
needs one GPU notebook run (export/import/runner/notebook all built and tested); nothing else in the
queue is blocked on the user.

## Latest round

Round 55, 2026-12-27: ran the depth-band experiment the review asked for. Criteria written first,
25 new topics labelled and held out, cut points fitted on the original 12 and frozen. Majority class
0.560 exact, composite 0.400, page count 0.400, block count 0.320; composite Spearman 0.10. Per the
review's own condition, automatic topic-level depth is removed and depth becomes a user choice. D84.
Log: `eval/emphasis-experiment-2026-12-27.log`. Next: make that behaviour change with the three call
sites mapped (`band_for_topic`, the store's frozen bands, the renderer).

## Latest round

Round 54, 2026-12-27: the last two probe categories were mostly garbled claims, so the generators
were constrained rather than the checker (ratio probes need a clean "A divided by B"; negation
probes replace the negator with a positive quantifier). Set is 146 probes, hash `7889e89aaa52`, and
the pipeline scores 88/146 = 0.603 with supported 40/40 and inverted ratios 7/8. No checker rule
shipped: the only candidate left cost supported probes. Added `scripts/model_row_kaggle.py` and
`notebooks/model-row.md`, the five cells that fill the model row on a free GPU with no key. Tests
150. D83. Log: `eval/probe-generators-tightened-2026-12-27.log`. Next: either the notebook run, or
work that does not need the model.

## Latest round

Round 53, 2026-12-27: five dropped-condition probes were sentence fragments, so the generator now
refuses claims shorter than five words or ending in a function word; the set is 148 probes (hash
`a6515530ebc0`) and the shipped pipeline scores 87/148 = 0.588 on it. The model row, which cannot
run here, now has a tested export/import path: `scripts/export_probe_set.py` writes 108 claim
probes with no labels and `scripts/import_model_verdicts.py` reads one-word verdicts back into a
fixture with per-category counts and an interval. Tests 150. D82. Log:
`eval/probe-set-corrected-2026-12-27.log`. Next: one notebook run fills the model row; rule-only
work continues on inverted ratios (6/10) and negations (6/12).

## Latest round

Round 52, 2026-12-27: no model is reachable from this sandbox (no Ollama endpoint, no model file,
no API key), so the model-backed contradiction check is recorded as unmeasured rather than
estimated. One more rule-only gain shipped: a sentence is about its first entity, so a claim whose
first domain term differs from the quote's has changed the subject. Entity swaps 18/30 to 25/30,
probe set 82/153 to 89/153, audits unchanged at 12/12, 11/12, 17/20, supported 40/40. A negation
window rule was measured and rejected: it gained five lines and lost five, three on the control.
D81. Log: `eval/checker-first-term-2026-12-27.log`. Next: a model path is the blocker for the rest
of the review's order, so either find one or work the categories that do not need it.

## Latest round

Round 51, 2026-12-27: two narrow checks closed most of the checker's worst two categories. Entity
swaps 6/30 to 18/30 and negations 0/12 to 6/12, taking the frozen probe set from 64/153 to 82/153
(interval 0.46 to 0.61); audits 12/12, 11/12, 17/20; faithfulness, the wrong-citation probe and
its control unchanged; tests 148. A fixture bug was found and fixed on the way: four wrong-entity
probes were unaltered copies of their quotes. D80. Log:
`eval/checker-entity-negation-2026-12-27.log`. Next: the remaining half of each category needs the
meaning of a sentence, which is where a model-backed check earns its cost, measured on this same
probe set.

## Latest round

Round 50, 2026-12-27: measured a span-selector stand-in (retrieval, quantile threshold, shipped
checker) on the 153-probe set. At the only cut that answers anything: 60 answered, 24 correct, 36
unsupported, coverage 0.39, so 60% of answers are unsupported. Refusing everything scores 113/153 =
0.739 at zero coverage, which is higher than the extractive baseline, so the metric now carries
coverage everywhere. D79: the frontier is flat at zero coverage until the checker improves, so the
checker by residual category comes next and the selector is re-measured after. Log:
`eval/span-selector-2026-12-27.log`.

## Latest round

Round 49, 2026-12-27: built the frozen probe set the review asked for, `fixtures/probes/probes_v1.json`,
153 probes over six categories with a content hash and two drift tests. Baseline on it: 64/153 =
0.418 (interval 0.34 to 0.50); supported 40/40, dropped_condition 12/21, inverted_ratio 6/10,
wrong_entity 6/30, negation 0/12, missing_evidence 0/40 (true by construction, the extractive
writer cannot refuse). D78. Log: `eval/probe-set-baseline-2026-12-27.log`. Next per the review's
order: span selection with an explicit NONE, measured on this set.

## Latest round

2026-12-27, review round: Daksh had his ChatGPT review the two decisions open since D58 and D60
(reply saved in `critique/2026-12-27-chatgpt-design-decisions.md`, recorded as D76 and D77). Depth
band: label ~20 more topics with explicit criteria, baselines and unseen topics, and treat the
syllabus as a coverage constraint rather than a replacement. Refusal rate: 20 probes are a
diagnostic (12/20 = 60%, 95% interval 39 to 78%), so build a balanced 200-probe set with four
outcomes, and build a span selector with an explicit NONE instead of asking a model in the checker
first. Work order adopted: frozen probe set, span selection, three-way writer comparison, checker by
residual category, topic labels.

## Latest round

Round 48, 2026-12-27: grew the checker's label sets to 32 pairs written from the notes.
The third set read 14/20 before any fix and 15/20 after reading multiplier words as numbers
("twice log2 n" carried none, so it could not disagree with a quote's 1.44). Across both
sets: supported 13/13, insufficient 7/10, contradicted 5/9, all 25/32 = 0.781. Everything
else unchanged; tests 143. D75. Log: `eval/third-checker-audit-2026-12-27.log`. Next: a
model-backed contradiction check measured on these same 32 pairs, which is the first place a
model would earn its cost.

## Latest round

Round 47, 2026-12-27: checked the naive writer's three repairs (all correct catches) and
then wrote a second, less-dependent label set for the evidence checker: 12 pairs labelled
from the notes with the rule stated first. It read 8/12 before any fix, with contradicted
0/3. A one-token compound swap is now caught (first-in-first-out against last-in-first-out),
taking it to 10/12 and contradicted 1/3. Everything else unchanged; tests 143. D74. Log:
`eval/second-checker-audit-2026-12-27.log`. Next: contradictions expressed with different
words need semantic knowledge the checker does not have, so the honest next step is either
a model-backed check with its own labelled set or a decision to keep the checker narrow.

## Latest round

Round 46, 2026-12-27: back to the verifier after closing the layout work. The
wrong-citation probe now covers every section (25 cases) and has a control (10 cases). It
found that 3 of 22 self-citations were rejected as contradicted, from two narrow bugs in
the D47 relationship checks. Fixed both: control 9/10 to 10/10, probe 25/25 unchanged,
faithfulness and the hand audit unchanged, tests 142. D73. Log:
`eval/verifier-selfcitation-2026-12-27.log`. Next candidates: the checker-vs-human audit is
still a same-session consistency check, and the naive writer's 3 repairs are unexplained
line by line.

## Latest round

Round 45, 2026-12-27: measured the last untried evidence source, the page's text column.
13 of 90 marked lines sit at the page's leftmost body column, so the signal is inverted:
these fixtures draw markers inline, and the leftmost column belongs to unmarked lines.
Nothing shipped, no number moved (fitted 61/65, second 29/33, third 14/20, fourth 18/26,
fifth 17/23, confusion 78/102). D72. Log: `eval/text-column-signal-2026-12-27.log`.
Conclusion recorded: position, width, ink shape, repetition and token shape are all
measured; synthetic pages cannot teach more about the written-marker class. Next: stop
tuning layout on synthetic pages and pick work the fixtures can still measure, unless real
notebook pages arrive.

## Latest round

Round 44, 2026-12-27: tried to remove the recogniser's three-line prose cost by refusing
crops too wide or too busy to be a token. Neither signal separates (median aspect 0.54
correct against 0.59 wrong; median glyph runs 1 against 1), and gating the recogniser
behind the width test gives 76/102 against 78/102. Nothing shipped; all numbers stand as
round 43 published them. D71. Log: `eval/recogniser-refusal-2026-12-27.log`. Next: use the
page's text column, which a real marker's body sits on and a prose line's first word does
not.

## Latest round

Round 43, 2026-12-27: replaced the marker-token descriptor with a shape descriptor (aspect
ratio, density, projection profiles inside the ink's bounding box) and wired it into the
eval, building a fresh table per scored set from the other three. Second renderer 27/33 to
29/33, third 13/20 to 14/20, fourth 18/26, fifth 15/23 to 17/23, confusion 73/102 to
78/102, fitted pages unchanged at 61/65. Cost: prose 11/11 to 8/11. D70. Log:
`eval/shape-descriptor-2026-12-27.log`. Next: make the recogniser refuse a crop wider than
a token can be, which is the prose cost.

## Latest round

Round 42, 2026-12-27: wired the marker-token recogniser into classify and measured it
across hands. It never fires across hands (nearest template 28 to 41 grid cells against a
26-cell threshold), so the numbers are identical: 27/33, 13/20, 18/26, 15/23, 73/102 with
and without. Within one hand it is 52/57. D69: the template table is per hand, and the
recogniser stays out of the eval so every published number is rules-only. Log:
`eval/recogniser-cross-hand-2026-12-27.log`. Next: a shape descriptor that survives a
change of font or stroke width (aspect ratio plus projection profile), measured on the
same leave-one-set-out split.

## Latest round

Round 41, 2026-12-27: split the marker gap into two constants. `MARKER_GAP = 5` still
decides where a marker ends for the width rules, so every block-typing number is
unchanged (fitted 61/65, second 27/33, third 13/20, fourth 18/26, fifth 15/23).
`MARKER_TOKEN_GAP = 6` decides where the crop a recogniser reads ends, and the recogniser
goes from 47/57 = 0.825 to 52/57 = 0.912. D68. Log:
`eval/wider-marker-crop-2026-12-27.log`. Next: wire the recogniser into classify with
templates held out by page, and re-run the full eval.

## Latest round

Round 40, 2026-12-27: measured a marker-token recogniser before wiring it in. 57 marked
lines over 14 pages from four hands, 12x12 ink grid, one page held out at a time,
nearest template: token accuracy 47/57 = 0.825 against 37/57 = 0.649 for the shipped
rules on the same lines. 9 tokens, 12 token-and-hand templates. All ten errors are the
crop cut short at the first gap (`1)` read as `x`, `e.g.` read as a dot). D67. Log:
`eval/marker-token-recogniser-2026-12-27.log`. Next: widen the crop to the word space
after the token, re-measure, then wire it into classify and re-run the full eval.

## Latest round

Round 39, 2026-12-27: counted the remaining layout error by class instead of adding
another heuristic. Over the 102 lines of the four independent sets: bullet 36/37,
prose 10/11, heading 8/8, subheading 11/13, symbol 4/6, numbered 0/10, example 1/10,
uncertain 0/4, margin 3/3, overall 73/102 = 0.716. The eval prints this matrix now.
Decision D66: the two written-marker classes are 1/20 together and every remaining
error is a written marker the code cannot see; the fix is a marker-token recogniser,
not a threshold. Log: `eval/block-type-confusion-2026-12-27.log`. Next: build the
recogniser, starting with a labelled set of margin crops.

## Latest round

Round 38, 2026-12-27: found and fixed a fixture defect. Three of the four independent
page generators drew the example marker twice ("eg eg three jobs"), which made the
marker wide enough to pass the written-token test by accident. Corrected the
generators and re-measured with the classifier unchanged: fitted 61/65, second 27/33,
third 13/20, fourth 18/26 (was published as 21/26), fifth 15/23, all five 134/167.
Line detection unchanged everywhere. D65. Log:
`eval/fixture-doubled-marker-2026-12-27.log`. Next: the example class, now against
correctly drawn pages; the first-token rule is what stops the marker being a marker.

## Latest round

Round 37, 2026-12-27: counted the 28 remaining block-typing failures across the four
independent sets, then fixed the largest clean class. A line with two or more operators
is now a symbol. Fitted 60/65 to 61/65, second 27/33, third 13/20, fourth 21/26, fifth
13/23 to 15/23, no set losing a line. The README now publishes decidable-only
denominators as well, because one line per set is labelled `uncertain`, a label
`classify` cannot produce. D64. Log: `eval/formula-operators-2026-12-27.log`. Next
largest classes: six example lines typed bullet or prose, three bullets typed numbered
or prose.

## Latest round

Round 36, 2026-12-27: the bullet test now requires the page to repeat the marker's ink
shape (4x4 grid, tolerance 5 of 16 cells, minimum class of 2). Fitted 60/65 unchanged,
second 25/33 to 27/33, third 13/20 and fourth 21/26 unchanged, fifth 10/23 to 13/23.
Sum over five sets 129/167 to 134/167. Tolerance was chosen from a published sweep, so
the fifth number is post-hoc. D63. Log: `eval/repeated-marker-2026-12-27.log`. Next:
recognise the margin token itself, which is what a repeated "e.g." page still needs.

## Latest round

Round 35, 2026-12-27: a fifth renderer (`scripts/make_fifth_pages.py`, 3 pages, 23
lines) gives the first clean layout number in three rounds: line detection 23/23,
block typing 10/23 = 0.435. The fix it suggested, size before marker, was measured
and rejected (114/144 against 119/144 on the four older sets). D62. Log:
`eval/fifth-renderer-2026-12-27.log`. Next: the marker token has to be recognised
rather than inferred from ink width.



Round 34, 2026-12-27: a plain word at the margin is no longer read as a written
marker (D61). Block typing is 60/65 fitted, 25/33 second renderer, 13/20 third,
21/26 fourth. The unseen-renderer number moved 19/26 to 21/26 and the fitted number
held. Tests 135. Log: `eval/first-word-marker-2026-12-27.log`. Next clean test is a
fifth renderer; the fourth set is now contaminated by this fix.

## Where the loop is

Round 11 (seventh family, empty-store guard), 2026-12-26. Round 10 added make reproduce. Round 8 was the emphasis ladder. Round 7 enforced the gate. Round 6 was the gate simulation. Round 5 was the answerability measurement. Round 4 was the hold-out; round 3
the relationship checks. Round 0 was setup; round 1
was clean-clone reproducibility; round 2 measured what the verifier does not check.

Round 2 result: 22 minimal pairs that keep every token and change only the
relationship, 17 accepted by the verifier (0.77), including every entity swap and
every quantifier change, while it caught every changed number (0/4 accepted). The
positive control is 83/84 with the sentence as the quote and 55/84 with the span as
the quote, which explains 8 of the local writer's 15 repairs.

Round 3 result: four relationship checks (bound subject, subject order, hedge to
universal, bound direction) take the minimal-pair acceptance rate from 17/22 to 5/22
while the positive control stays 83/84 and the pipeline's faithfulness stays 17/17 and
14/17. Twelve of seventeen holes closed at no measured cost.

Round 4 result: two transformation families added after the checks were written
were accepted 3 of 3, so the round-3 fix was fitted. A fifth check (a qualifier the
claim carries that the quote does not) takes that to 1 of 3, with the fitted set
still 5/22 and the control still 83/84. The surviving pair is a narrower claim than
its quote, which is accepted deliberately.

Round 5 result: a third unseen family, operation swaps, is accepted 3 of 3, so the
pattern holds: every new family is accepted until a rule is written for it. The
answerability benchmark shows false acceptance 10/10, false rejection 0/10, relevance
5/10 and nothing to repair, so the pipeline never refuses and half of what it accepts
is off the requirement.

Round 6 result: a fourth family, definition converses, is caught 6 of 7 by the existing
negation rule. The requirement-aware check using the frozen atomic requirements says 9
of 10 accepted answerable lines satisfy one, against 5 of 10 on the content-word proxy,
so the proxy was too pessimistic. Gating on it would take false acceptance from 10/10
to 1/10 for one false rejection; simulated, not enforced.

Round 7 result: the gate is now an option (NOTES_REQUIRE_GATE=1) and keeps 17 of 20
lines, with coverage unchanged at 0.50 and 0.70. A fifth family, swapping a
definition's subject and predicate, is accepted 10 of 10, but half of those converses
are true, so the family is half valid; the five malformed ones all passed.

Round 8 result: the four-rung ladder on the same twelve labels gives page equivalents
5/12, plus subheadings 7/12, plus examples 11/12, all four 9/12, and the shipped
composite 6/12. Worked examples carry the signal, digressions give back two labels, and
the frozen normalisation costs three. Nothing changes: the ladder was searched over the
labels that score it.

Round 9 result: an antonym swap family is accepted 8 of 9 ("an array stores its elements
in one non-contiguous block of memory" passes). A different author, blind to the
features, banded the three sections deep, brief, deep against the project's own deep,
brief, deep: 3/3, which validates the labels' direction but not the twelve-topic ladder.

Round 11 result: category swaps accepted 3 of 3. The probes now refuse to report on an
empty store; before, they printed zero false accepts, which reads as a perfect verifier.

Next: re-run the local-model probe under the current (stricter) verifier, since its
recorded numbers predate five checks; then twelve topic labels from independent labellers;
then real material.

Round 1 result: a fresh clone, a fresh virtualenv and `requirements.txt` alone give
97 passing tests and an eval run whose numbers match the README table except two,
which had drifted and are now corrected: the faithfulness denominator is 17 claims
(was 16) and the suite is 97 tests (was 52). Nothing else moved: line detection
46/46, block agreement 0.913, held-out 0.818 / 0.600 / 0.731, emphasis 6/12 with
spearman 0.691, retrieval 20/20 single-page and 0.50 / 0.75 / 1.00 cross-section,
coverage 0.50 / 0.70, style 0.75.

## What exists

- The writer can run on a local model through Ollama: `src/notes_after_midterms/agents/ollama_writer.py`
  (writer plus a bge-m3 embedder, standard library only).
- The measurement: `eval/refusal_probe.py` and `eval/kaggle_run.sh`.
- One commit, `0538f54`, author "dp", five files. **Not pushed.** The GitHub
  credential is what is missing; see "Open" below.
- A recorded run on a free Kaggle T4 x2, `qwen2.5:7b-instruct` 4-bit, `bge-m3`.
  The notebook is renamed and saved as Version 1:
  https://www.kaggle.com/code/djp177/handwritten-learning-local-writer-refusal-probe
  (private to his account; `eval/refusal-probe-2026-12-26.log` is the readable copy
  and is linked from the README).

## The numbers from round 0

| What | Extractive (shipped) | qwen2.5:7b via Ollama | Denominator |
| --- | --- | --- | --- |
| Cites a line on evidence that cannot answer the requirement | 10 | 0 | 10 probes |
| Caught by the verifier afterwards | 0 | 0 | of the cited |
| Refuses when the evidence does answer it (over-refusal) | 0 | 7 | 10 probes |
| First-pass supported, sections 3.1-3.3 | 17 | 7 | 17 / 15 claims |
| Repaired to the exact quote | 0 | 8 | — |
| Withheld | 0 | 0 | — |
| Retrieval with bge-m3, single-page recall@6 | 1.00 | 1.00 | 20 prompts |

The control row is the point: refusal without the over-refusal number is not a
result, because a writer that always refuses scores the same.

## The bar every round is judged against

His words: full-fledged, not a demo. A stranger can clone and run it; tests pass
from a clean clone; the README numbers are what the code actually produces; there
is a live link; the local-model path is a first-class option. Depth over breadth:
position him as an AI engineer, and end every round with a number, not a claim.

## Round order

1. Clean-clone check: clone fresh, install from `requirements.txt` only, run the
   tests and the harness, diff the printed numbers against the README table.
2. Retrieval ablation: dense against hybrid against graph, the graph's two-slot cap
   held constant, so each mode's contribution is isolated.
3. Refusal and over-refusal widened past ten probes, with the failure analysis
   written beside the numbers.
4. Then whatever his ChatGPT's critique puts first.

## Open, and who it needs

- **Push.** Signed in as dp177 on the cloud browser (config-a) and pushing with a
  token; head is `8c7ee2d`. If a push ever needs an authenticator code, that has to
  come from him.
- **Real material.** Everything measured so far is on the synthetic pages this
  repository draws. He has been asked for real notebook pages and the textbook PDF.
  Until they arrive, every layout and OCR number is an upper bound on clean pages,
  and the README must keep saying so.
- **Retrieval ablation has four cross-section prompts.** An ablation on four
  prompts is a hint. Making it a result needs the real textbook.
- **Live link.** Decided: the hosted demo stays extractive-only and the README says
  so in plain words; a hosted function cannot serve Ollama. The local path is shown
  by the recorded run instead. Do not reopen this by deploying something that
  claims otherwise.
- **Kaggle notebook visibility.** Renamed and versioned, but it is private, so the
  link 404s for anyone else. The committed log is what makes the numbers traceable.
  Ask him before making the notebook public.

## Where round 11 left off (2026-12-26, head 8c7ee2d)

Done this round, in order:

1. Seventh transformation family: category swaps ("stacks are LIFO" offered for a
   queue requirement). Accepted 3/3, and 3 of 3 are still true of the sibling
   category, which is recorded rather than hidden. `eval/contrastive_probe.py`.
2. Empty-store guards on every probe: no spans now prints "no spans in the store"
   and exits 2 instead of reporting zero false accepts.
3. `eval/kaggle_run.sh` no longer needs the patch bundle; it runs the clone.
4. Re-ran the whole local-model probe on a fresh Kaggle T4 x2 under the current
   verifier (23 calls, 163 s model time, 275 s wall clock). Numbers: absent
   evidence extractive 10/10 cited vs local 0/10 cited and 10/10 refused; control
   refused 7/10 with 0 of 3 written lines supported; real task 7/15 first pass, 6
   repaired, 2 withheld (was 8 repaired, 0 withheld under the old checker); bge-m3
   retrieval identical to the published table. Log:
   `eval/refusal-probe-2026-12-26-rerun.log`. Notebook Version 2 saved.
5. Clean-clone re-check at head `06a6ea5`: 97 tests, `make reproduce` and
   `make gate` both ran, every README table number printed unchanged. README now
   carries that check and a new "What this file does not claim" section.

Next, in the order the loop above sets:

1. Widen the refusal probe past ten probes (round order item 3). The rerun showed
   the failure is in the repair path, not the first pass, so widen the control
   group first: ten requirements where the evidence does answer, scored on whether
   the written line is supported. That is the row that says the model cannot tell
   answerable from unanswerable, and ten cases is thin for it.
2. Retrieval ablation past four cross-section prompts if more prompts can be
   authored from the fixture textbook without fitting to them.
3. Anything his ChatGPT's next critique puts first.

Open, and who it needs: real notebook pages and the textbook PDF (him); the licence
choice (him, MIT suggested, nothing added); whether the Kaggle notebook may be made
public (him).

## Round 12 (2026-12-27, head 2c05b79)

Widened the local-model measurement from ten second-half outcomes to the whole
syllabus, and gave the answerable side the same denominator as the refusal side:
20 refusal probes, 20 answerable probes with the answer in the top six, 20 with the
answer ranked last. Both control groups are built from requirement text and span
text only, so neither is fitted to the model's failures.

Numbers, from `eval/refusal-probe-2026-12-27-widened.log` (Kaggle T4 x2, 63 model
calls, 49 s model time):

- absent evidence: extractive cites 20/20, local cites 0/20 and refuses 20/20
- answerable evidence, answer in top six: local refuses 12/20 (0.60), writes 8,
  4 of those 8 pass the verifier (0.20)
- answerable evidence, answer ranked last: refuses 13/20 (0.65), writes 7, 3 pass
- writer task unchanged line for line: 7/15 first pass, 6 repaired, 2 withheld

What the wider sample changed: the old "none of the 3 written lines passed" was
small-sample noise. Over 20 probes the model writes a verifier-accepted line about
half the time when the evidence answers the requirement, while still refusing 60
per cent of those requirements. Burying the answer costs almost nothing, so ranking
is not the driver and a better retriever would not fix the refusals.

`eval/refusal_probe.py` gained `--dry-run`, which builds both control groups and
prints their denominators with no model call (and exits 2 on an empty store).

Next: the refusal is a prompt problem, not a ranking problem, so the next round
should change one thing about the prompt (what counts as answering, or where the
refusal instruction sits) and re-measure both groups on the same 20/20/20 probes.

## Round 13 (2026-12-27, head after the variants commit)

Four one-line prompt variants, one thing changed at a time, same 60 probes each.
Full record: `eval/prompt-variants-2026-12-27.log`.

                        answer in top six      answer ranked last     absent evidence
  base                  refused 12/20, sup 4   refused 13/20, sup 3   cited 0/20
  answer_criteria       refused 10/20, sup 5   refused 12/20, sup 4   cited 0/20
  refusal_last          refused 14/20, sup 3   refused 17/20, sup 1   cited 0/20
  restate               refused  9/20, sup 6   refused 10/20, sup 5   cited 0/20

restate wins: 19 refusals instead of 25 over the 40 answerable probes, 11 supported
lines instead of 7, no new bad citations, at the cost of a second model call per
probe. refusal_last is a clean negative. The writer task is unchanged in all four
runs because it uses the section prompt, which no variant touched.

Next: put the restate step into the section prompt (`write()`) and measure the writer
task, 3.1-3.3, against the current 7/15 first pass with 6 repaired and 2 withheld.
That is the first time any of this reaches the task the pipeline actually runs. Keep
the probe variants as the cheaper instrument for anything after that.

## Round 14 (2026-12-27, head 775002f)

Put the probe's winning restate step into the section prompt and measured the writer
task with both prompts in one run. Record: `eval/section-prompt-restate-2026-12-27.log`.

  writer            claims  first pass  repaired  withheld  refusals
  extractive        17      17          0         0         0
  ollama base       15       7          6         2         0
  ollama restate    14       6          6         2         1

The prompt preference does not transfer: a wash at best, slightly worse on the line
that matters. Default stays base; variants stay an instrument.

What the section task loses on is `insufficient` in every first-pass failure, in both
columns: the model drops a condition, quantity or bound, and the repair path hides it
by falling back to the exact quote. Next experiment: a second model attempt that
carries the verifier's failure reason, so the kept line is model-written rather than
copied from the evidence. Measure first-pass supported, repaired, withheld and
refusals against 7/15, 6, 2, 0.

## Round 15 (2026-12-27, head 21d1952)

Model repair attempt: the verifier's failure reason goes back to the writer, which
offers one corrected line, and the exact quote is the fallback. Record:
`eval/model-repair-2026-12-27.log`.

  column                mode   claims  first pass  repaired  by model  withheld
  extractive            quote  17      17          0         0         0
  ollama                quote  15       7          6         0         2
  ollama_model_repair   model  15       7          7         0         1

The model repaired 0 of 8 failures. Every rewrite was rejected by the same checks and
fell back to the quote; the attempt costs one call per failure (74 against 69) and
buys nothing. The withheld count moving 2 to 1 is draft noise, not an effect.

Consequence for the product: faithfulness here is copying. 6 of 15 local-model lines
are the evidence sentence itself, and the notes should say so instead of leaving the
reader to find out.

Next: a narrower repair, because the verifier's reason names the specific condition
or quantity the line dropped. Append that clause to the line instead of rewriting it.
Measure the same three sections against 7/15, 6 repaired, 2 withheld, and count how
many kept lines are copies either way.

## Round 16 (2026-12-27, head 8064210)

Named the dropped condition in the verifier's reason, added an append-style repair,
and fixed a measurement bug that made round 15's repair count read zero. Record:
`eval/repair-modes-2026-12-27.log`.

  column                mode   claims  first pass  repaired  by model  copied  withheld
  extractive            quote  17      17          0         0         17      0
  ollama                quote  15       7          6         0          6      2
  ollama_model_repair   model  15       7          7         1          6      1
  ollama_append_repair  append 15       7          7         3          5      1

Append is the first repair that does anything (3 of 8 against 1). First pass is
unchanged everywhere by construction. Copied share: 6 of 13 kept local-model lines are
the evidence sentence itself; append takes it to 5. Round 15's "0 of 8" was the bug,
not a result, and both README and SCORECARD now say so.

Next: the append repair is the only lever that has moved anything on the section task.
Two things to try in order: (1) let it try twice, second attempt told the new reason,
since one retry left five failures untouched; (2) if that stalls, stop repairing and
report the copied share in the rendered output, so the notes say which lines are
copies. Measure against 7/15, 6 repaired, 2 withheld, 6 of 13 copied.

## Round 17 (2026-12-27, head c3334d1)

Second append attempt: no gain (3 of 8 either way, 101 model calls against 85), so the
repair thread is closed. Record: `eval/repair-retry-and-copied-share-2026-12-27.log`.

  column                mode     claims  first pass  repaired  by model  copied  withheld
  extractive            quote    17      17          0         0         17      0
  ollama                quote    15       7          6         0          6      2
  ollama_model_repair   model    15       7          7         2          5      1
  ollama_append_repair  append   15       7          7         3          5      1
  ollama_append_twice   append2  15       7          7         3          5      1

Product change: `render_markdown` now opens every section with
`_lines: N, of which M are the cited sentence word for word_`, computed from the kept
lines. Locally, the extractive writer's 3.1 reads 6 of 6.

Next: the repair question is settled, so go back to the measurement the README leans
on hardest and has the least of: the emphasis ladder rests on twelve labels and the
retrieval ablation on four cross-section prompts. Either widen one of them or run the
blind style comparison the README lists as not built, whichever can be done without
people. Prefer the retrieval ablation: more cross-section prompts can be authored from
the fixture textbook without asking anyone.

## Round 18 (2026-12-27, head after the widened retrieval fixtures)

Cross-section retrieval on 16 prompts instead of 4, the twelve new ones authored from
the textbook's section structure after the four-prompt result was already known. Record:
`eval/retrieval-ablation-widened-2026-12-27.log`.

  mode    single-page   cross all-pages   cross any-page
  dense   20/20         10/16 (0.625)     16/16
  hybrid  20/20         13/16 (0.812)     16/16
  graph   20/20         14/16 (0.875)     16/16

On four prompts the graph looked perfect; on sixteen its advantage over hybrid is one
prompt (R23, spanning 3.3 and 3.1) and it misses nothing hybrid gets. Dense trails by
three. Any-page is saturated everywhere, so the graph only ever supplies a second page.

Next: the emphasis ladder is now the weakest measured claim in the README: 6/12 exact
on twelve labels, page count 8/12, and the file says the labels cannot separate them.
Either author more labels (needs a person's judgement, so it is a question for him) or
stop calling it a result and demote the composite to a reported diagnostic. Read the
emphasis section first and pick the one the evidence supports; do not fit anything to
the twelve labels already there.

## Round 19 (2026-12-27, head after the emphasis change)

The emphasis composite no longer decides bands. Page count does, matching what the
README had claimed for weeks while the code banded on the composite. Record:
`eval/emphasis-demoted-2026-12-27.log`.

  shipped rule (page count)  8/12 exact, MAE 0.333, spearman 0.566
  composite, diagnostic      6/12 exact, MAE 0.500, spearman 0.581
  composite ordering         spearman 0.691
  section level, same rule   4/12
  coverage                   6/10 word proxy, 7/10 content, 24 requirements, 9/10 outcomes

Moved because bands set line budgets: word-proxy coverage 5/10 to 6/10, section-level
emphasis 6/12 to 4/12. Both recorded in README and SCORECARD. The render now says
`_depth: standard (from notebook page count)_`.

Next: the local-model numbers (7/15 first pass, 6 repaired, 2 withheld, 6 of 13
copied) predate this banding change, and the README now says so. Re-run the probe on
Kaggle under the shipped rule and update the table; that is the first thing to do.

## Round 20 (2026-12-27, head 8d5eba7)

Re-measured the local model under the shipped page-count banding. Record:
`eval/local-model-under-page-count-banding-2026-12-27.log`.

  column                mode     claims  first pass  repaired  by model  copied  withheld
  extractive            quote    17      17          0         0         17      0
  ollama                quote    15       7          6         0          6      2
  ollama_model_repair   model    15       7          7         2          5      1
  ollama_append_repair  append   15       7          7         3          5      1
  ollama_append_twice   append2  15       7          7         3          5      1

Everything reproduced round 17 exactly: the banding change does not move 3.1-3.3,
because their page counts give the same bands the composite did. Wall clock tripled
(372 s against 117 s) for identical calls and output, which is free-GPU contention.
The README caveat about banding is removed on the strength of this run.

Next: the two rules disagree on the labelled topics and agree on 3.1-3.3, so the band
question is not settled for the whole fixture. Either measure which sections the two
rules band differently (cheap, local: compare composite bands to page-count bands per
section) and report that disagreement as the number, or move on to the one README
claim nothing has measured: the style rubric at 0.75 of four structural items with no
human preference test. Prefer the band disagreement first, since it is local and it
directly qualifies the claim the README now makes about what ships.

## Round 21 (2026-12-27, head after eval/band_disagreement.py)

`python -m eval.band_disagreement` compares the shipped rule with the composite node
by node. Record: `eval/band-disagreement-2026-12-27.log`.

  sections 3 nodes, 1 disagrees (2.2: standard vs brief)
  topics   8 nodes, 3 disagree (2.3 divide & conquer and 2.3 base + recursive:
           standard vs brief; 2.1 linked lists: standard vs deep)

4 of 11 nodes would get a different line budget under the other rule, every one a
neighbouring band.

Defect found and NOT fixed: the frozen page cut points are both 1.0 (p33 = p67), so
the shipped rule can only say standard or deep and never brief; 9 of 11 nodes come out
standard. The 8/12 in the README comes from terciles over the twelve labelled topics,
not from the frozen store rule.

Next: fix the degeneracy on a stated reason, not to shrink the disagreement count.
Options to write down and choose between: (a) freeze cut points from distinct values
only, so p33 < p67 whenever the population allows it; (b) require a minimum spread and
fall back to the composite cuts when the population cannot support three bands;
(c) band sections on pages-per-section and keep topics unbanned. Whichever is chosen,
re-run `python -m notes_after_midterms eval`, re-check `eval.band_disagreement.py`, and
update README, SCORECARD and a log with the before and after numbers.

## Round 22 (2026-12-27, head after the cut-point fix)

Chose per-level cut points: frozen from distinct page counts at the midpoint between
neighbouring counts, with the composite as the banding rule for any level whose counts
cannot express three bands, named in the band reason. Record:
`eval/banding-cuts-fixed-2026-12-27.log`.

  before  cuts collapsed at 1.0; 9 standard / 2 deep; labels 8/12
  after   sections cut at 1.5 / 2.5; topics fall back to the composite;
          2 brief / 6 standard / 3 deep; labels 5/12 (0.417), spearman 0.504;
          disagreements 1 of 3 sections and 0 of 8 topics (was 1 and 3)
  unchanged  coverage 6/10 and 7/10, faithfulness 17/17

The 8/12 was measured on a population the running rule never saw, so 5/12 is the honest
number and the README says so.

Next: the length signal is now pages-per-section on a six-page fixture, which is a very
thin basis for a budget. Either author more note pages (synthetic, in fixtures) so the
page-count cuts have a population worth freezing, or drop the band from the user-visible
claim and let the length come from the syllabus requirements alone. Prefer authoring
pages: it strengthens the layout numbers too, and it is the only way the band can mean
anything.

## Round 23 (2026-12-27, head after the extra pages)

Added three synthetic note pages (n07 2.1, n08 2.2, n09 2.3) so the band rule has a
population worth freezing cuts from. Record: `eval/more-note-pages-2026-12-27.log`.

  note pages 6 -> 9; section pages 2.2: 2, 2.3: 3, 2.1: 4; cuts 2.5 / 3.5
  bands 2.2 brief, 2.3 standard, 2.1 deep; distribution 3 brief, 7 standard, 3 deep
  topics still all one page, so the composite still bands them
  label agreement 5/12 -> 4/12 (0.333), spearman 0.335; disagreements 1 of 3 sections, 0 of 10 topics
  layout line detection 65/65, block typing 59/65 = 0.908 (was 42/46 = 0.913)
  coverage unchanged at 6/10 and 7/10

The more expressive the page rule became, the worse it agreed with the labels. That is
the finding: page count is not a stand-in for the twelve labels.

Next: make `scripts/make_fixtures.py` write only what changed (it rewrote the textbook
PDF, its manifest and the retrieval prompt file, and the prompts had to be restored from
git), and add a test that regenerating fixtures leaves unchanged artifacts byte-identical.
That is the reproducibility wart this round found, and it is cheap to close.

## Round 24 (2026-12-27, head after the generator fix)

`scripts/make_fixtures.py` now writes only what changed, builds the PDF with
`invariant=1`, takes `HWL_FIXTURES_DIR`, and treats `scripts/fixture_content.py` as the
single source of truth for the retrieval prompts (the twelve added ones now live there).
Record: `eval/fixture-generator-idempotent-2026-12-27.log`.

  no-op run rewrites     8 files -> 0
  retrieval prompts      24 (twelve lost) -> 36, preserved
  block typing           59/65 = 0.908 -> 60/65 = 0.923 (the committed n06.png was stale
                         from an older generator and was regenerated once)
  everything else        unchanged: line detection 65/65, emphasis 4/12, coverage 6/10
                         and 7/10, retrieval 16 cross prompts

New tests: a second run over a copied fixtures tree changes no file; the committed
prompt ids equal the content module's. Suite 125 tests.

Next: the emphasis thread has run out of things that can be settled without a person.
The band agrees with the twelve labels 4/12 times, the composite orders them better than
it bands them, and more pages made the agreement worse rather than better. Either ask
main for more labelled topics (needs a human reading the pages) or stop claiming a band
and let the length come from the syllabus requirements alone. Write the second option up
as a proposal with what the notes would lose, and report it as a decision for him rather
than implementing it unilaterally.

## Round 25 (2026-12-27, head after D58)

Wrote the emphasis decision up instead of making it. DECISIONS.md D58, numbers in
`eval/emphasis-decision-2026-12-27.log`.

  option B (size from requirements): all three sections change, 4-5 lines today against
    6-8 (3.1), 10-12 (3.2), 5-7 (3.3); 3.2 roughly doubles
  option A (more labels): about 32 labels needed to separate 4/12 from 8/12 at 80 per
    cent power; twelve exist, so roughly twenty more, each needing a person

Nothing in the pipeline changed. The band stays, labelled provisional with 4/12 beside
it. The decision is with the user.

Next: stop opening new threads in the emphasis direction and go back to the biggest
unmeasured claim in the README: the style rubric at 0.75 of four structural items, with
no human preference test. Either measure what can be measured without people (how often
the writer's lines match the earlier notes' structural conventions, which is mechanical)
or write it up as a limitation with a number attached. Prefer measuring: the rubric has
four items and three of them are countable from the fixtures.

## Round 26 (2026-12-27, head after the style probe)

`eval/style_probe.py` applies the style rubric's four items to what the writer produced,
instead of to the inferred profile. Record: `eval/style-rubric-measured-2026-12-27.log`.

  item              3.1  3.2  3.3  total
  heading_depth      0    0    0    0/3
  block_mix          1    1    1    2/3
  bullet_len_band    0    0    0    0/3
  example_presence   1    1    1    3/3
  total              2    2    1    5/12 = 0.417

Two systematic failures: bullets run 13.5-14.5 words where the earlier notes sit at 7
(band 5-8), and the writer reaches two heading levels where the notes reach three. Both
hold in every section, so neither is noise. The README's 0.75 is now labelled as
measuring the inference, with 5/12 beside it as the number about the output.

Next: fix the two failures the probe found, starting with the cheaper one. Heading depth
is a structural choice in the planner and the writer; make the writer emit the second
subheading level when the section has more than one requirement group, and re-run the
probe. Then attack bullet length with an explicit word ceiling in the writer prompt
(the notes' band is 5-8, the current instruction says "at most 22 words"). Report both
numbers and keep the losing variant.

## Round 27 (2026-12-27, head after the ceiling change)

Bullet length: the section prompt's ceiling now comes from the style profile
(`bullet_len_band[1]` = 8) instead of a flat 22. The extractive writer is unchanged by
design, because shortening a cited sentence drops words the verifier checks; its median
stays 13.5-14.5 words. The local-model side is unmeasured until a GPU run.

Heading depth: not a writer defect. The writer is as deep as its evidence: over 3.1-3.3,
twenty spans have a two-element heading path and three have one, so three levels would
mean inventing a heading. The earlier notes reach three because four of sixteen of their
heading blocks are nested at indent 1. Recorded in README as a fixture property.

Suite 130 tests. Style probe still 5/12 because no shipped writer changed.

Next: measure the local-model bullet change on Kaggle, since it is the one part of this
round that has a prompt change and no number. Run eval/kaggle_run.sh and report the
local writer's bullet median and the style probe's item scores for the model column, plus
whether first-pass support moved now that lines are capped at 8 words.

## Round 28 (2026-12-27, head 4f069dd)

Measured the 8-word ceiling. Record: `eval/word-ceiling-measured-2026-12-27.log`.

  ollama base       16 claims, 6 first pass (0.375), 7 repaired, 3 withheld, 7 copied
  repair columns    20 claims, 11 first pass (0.550), 8 repaired, 3 by model, 5 copied

Against the 22-word ceiling (7/15, 6, 2, 6) the base column got slightly worse, so the
8-word ceiling is not obviously right. The repair columns look much better but produced
20 claims where base produced 16 from the same prompt at temperature 0, so that gap is
draft variance and the run cannot rank the ceilings.

Defect found in the metric added this round: `bullet_words_median` is computed over kept
lines, which include copies, so it reads 41 words for the base column and measures the
copies rather than the writer's prose.

Next: fix the metric to median over non-copy lines, then re-run with three ceilings (8,
the band median 7, and the old 22) in one run and rank them on first-pass support and the
non-copy word median. Report the ranking and keep all three rows.

## Round 29 (2026-12-27, head a100d6c)

Three word ceilings in one session, writer task only. Record:
`eval/word-ceiling-ranked-2026-12-27.log`.

  ceiling  claims  first pass  repaired  withheld  copied  written median
  7        19      11 (0.579)  6         2         6       7     <- ships
  8        20      11 (0.550)  6         3         6       7
  22       15       7 (0.467)  6         2         6       13

Short ceilings win on both counts: support rises from 0.467 to 0.55-0.58 and the writer's
own lines fall from 13 words to 7, the notes' median. 7 and 8 are not separable, so the
band's centre (7) ships. Round 28's "slightly worse" is corrected: that was one run with
16 claims against 20 here, and the draft variance was big enough to flip the sign.

Metric fixed: written-word median (0 for the extractive writer, 7 for the local one) beside
the over-all-lines median (12-41), so copies can never be mistaken for prose again.

Next: the local-model writer is now better than the README has been claiming, so re-run
the full probe (refusal rows included) at the shipped 7-word ceiling and refresh every
local-model number in README and SCORECARD from one run, so no row is left from a
different ceiling. Then check whether the repair columns still help at this ceiling, since
first pass improved and there may be less left to repair.

## Round 30 (2026-12-27, head 183480c)

One full run at the shipped ceiling refreshed every local-model row. Record:
`eval/local-model-shipped-ceiling-2026-12-27.log`.

  first-pass supported  7/15 (0.467) -> 11/19 (0.579)
  writer's own median   13 words -> 7
  copied share          6 of 15 -> 6 of 19
  refusal probe         0/20 cited, 20/20 refused; control 12/20 and 13/20 refused, unchanged
  repair paths          base withholds 2; either repair path withholds 1, 2 repairs written
                        by the model; second attempt adds eight calls for nothing

Recommendation recorded: default the append repair on, leave the second attempt available
but off. README and SCORECARD refreshed from this run only.

Next: the local writer now writes 11 of 19 lines itself at the notes' own line length, which
is the best it has been. Two things to try, one per round: (1) the refusal probe still
refuses 12 of 20 answerable requirements, and the prompt variants that helped were measured
before the ceiling change, so re-measure the best variant (restate) at the shipped ceiling;
(2) the repair default change needs a test that the shipped configuration withholds one
fewer line. Prefer (1): it is the larger number.

## Round 31 (2026-12-27, head 328b6b7)

Base against restate under the shipped ceiling. Record:
`eval/prompt-variants-at-shipped-ceiling-2026-12-27.log`.

  variant   absent      top six refused   answer-last refused   writer task
  base      0/20 cited  12/20 (0.60)      13/20 (0.65)          11/19 (0.579)
  restate   0/20 cited   9/20 (0.45)      10/20 (0.50)           8/15 (0.533)

The restate advantage survives the ceiling change (19 refusals against 25 over 40 answerable
probes, 11 supported against 7) and the section task still prefers base. Pipeline keeps base;
the probe's recommended variant is restate at one extra call per probe. The CLI default stays
base so older logs keep their meaning.

Also shipped: the append repair is now the default (D59), with tests pinning the default and
the wiring, and the log corrected to say which part of its gain is solid (the copies, 6 to 5)
and which is a single unexplained line.

Next: the refusal probe refuses 19 of 40 answerable requirements even at its best, which is
the largest number left. Two candidates: a two-step prompt that asks the model first whether
the evidence answers the requirement and then to write only if it said yes (a cheap
self-check), or giving the probe the same requirement restatement plus an explicit "answer if
any line states the fact, even partly". Try the self-check first and report both groups.

## Round 32 (2026-12-27, head 7a02105)

Two-step self-check measured against base and restate in one session. Record:
`eval/selfcheck-variant-2026-12-27.log`.

  variant     absent      top six refused   answer-last refused   supported/40   calls
  base        0/20 cited  12/20 (0.60)      13/20 (0.65)          7              102
  restate     0/20 cited   9/20 (0.45)      10/20 (0.50)          11             126
  selfcheck   0/20 cited  15/20 (0.75)      18/20 (0.90)          6               84

The self-check is worse than both and cheaper, which is the worst combination: asking the
model a separate yes/no question makes it more cautious, not more accurate. Rejected and kept
in the code as a measured negative.

Next: the refusal rate has resisted two prompt designs, and the pattern across rounds is that
asking the model to be careful makes it refuse more. The next honest move is not another
prompt. Two options: (a) accept the rate, publish it as a property of a 7B model on this task,
and stop spending rounds on it; (b) change the shape of the task instead, giving the model
the requirement and asking it to pick which evidence line answers it (selection, not
generation), which turns a refusal into a wrong pick that the verifier can catch. Write up (b)
as a proposal with what it would cost, and recommend (a) unless the user wants the effort.

## Round 33 (2026-12-27, head after D60)

Wrote the refusal-rate decision up instead of trying a third prompt. DECISIONS.md D60 records
the three measured designs, the selection-task proposal and why it is not taken, and the
choice: publish the rate as a property of a 7B model on this task.

README's "what this file does not claim" bullet was wrong in the other direction (it said the
probes were too small to say why); it now says the model refuses nineteen of forty answerable
requirements even under its best prompt and never cites absent evidence, which is what the
numbers show.

Next: the local-model thread is closed pending a decision from the user. Go back to the
shipped product: the extractive path is what the hosted demo runs, and its weakest measured
number is block typing on the fourth page set (19/26 = 0.731, never tuned against). Read that
section, find the one defect that would move it most, and fix only that, reporting the number
before and after and leaving the fitted sets alone.
