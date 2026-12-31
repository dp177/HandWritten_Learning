# Notes After Midterms

**The problem, in two sentences.** My lecture notes stop at mid-terms; the course carried on from a textbook I own.
This project reads the note pages I did write, measures the shape they are in - which topics got two pages and which
got five lines - and writes the second half from the textbook in that same shape, with a page reference and the
quoted sentence behind every line.

**The pipeline, in one paragraph.** Uploaded page photographs are split into page spans (layout first, then the text
that arrives alongside each page, because handwriting is not read yet). The spans are indexed and retrieved per
section by dense, hybrid or graph search. A writer proposes one line per syllabus requirement, citing the span it
came from. A deterministic rule engine then verifies each line against that span - quantities, bounds, negation,
dropped conditions, qualifiers, term coverage - and the line is kept, repaired once with the rejection reason, or
withheld. The output is a printable PDF: a contents page, one page per section with a page reference on every line,
and a block naming the outcomes that section does not touch. No model sits in the verification path.

**Three things to know before any number below.**

1. **A kept line passed deterministic checks. It is not claimed to be semantically correct.** Measured on external
   text the rules were never fitted to: the checker refuses 13 of 20 claims whose relation between words was changed,
   and accepts 23 of 24 light paraphrases and 21 of 21 structural rewrites. That combination is a vocabulary limit,
   not a safety guarantee (D110, D112, D113).
2. **The writer numbers are a 1.5B model on a 2 GB, one-vCPU machine, and the 7B that was run shows a prompt problem, not a model one.**
   A 7B Q4_K_M file is 4.68 GB, so it cannot run here (`fixtures/environment.json`, D110); it was run on a rented
   CPU, 4 vCPU and 32.9 GB, with the same harness, prompts and checker. Tuned 40 rows: 31 kept both, the 7B
   copying 28 against the 1.5B's 21. Fresh 19 rows: the 7B kept 15 with all 15 copied verbatim, against the 1.5B's
   19 with 13 copies. Fresh2 20 rows: both kept 13, and the 7B copied none.
   Its replies loop on `LINE:`/`QUOTE:` until the token budget runs out, and a stricter prompt that forbids the
   repetition and stops at a blank line changed nothing: 9 of 14 kept either way on a pre-registered set of unseen
   prose, with no copies in either arm (D129). So the prompt is not the lever; the model and the retrieval are what
   is left. `python scripts/gpu_7b_row.py` re-runs the rows on any 8 GB GPU (D128).
3. **The blind and paraphrase families were pre-registered.** The generator, the corpus and the resulting probe set
   were committed before the checker was ever run on them (`a75c3d0`, `c291fb9`, `b2da1e4`), and the generators do
   not import `src/` (D110, D112, D113).

### Numbers that hold

| What | Number | Reproduce with |
| --- | --- | --- |
| Checker, tuned probe set (146 probes, six categories) | 106/146 = 0.726 (0.65-0.79) | `python scripts/measure_probes.py` |
| Checker, blind family from four Wikipedia articles | 33/40 = 0.825 (0.68-0.91); controls 20/20 | `python scripts/measure_family_blind1.py` |
| Checker, light paraphrases from six unseen articles | 23/24 accepted | `python scripts/measure_family_paraphrase1.py` |
| Checker, structural rewrites (definition restated, sentences merged, because to so) | 21/21 accepted | `python scripts/measure_family_paraphrase_heavy.py` |
| Held-out families v2-v8, one transformation each | all closed (40/40, 23/23, 32/32, 18/18, 17/17, 13/13, 19/19) | `python scripts/measure_family_v2.py` ... `_v8.py` |
| Refusal on the frozen set, 40 answerable and 40 not | refused 40/40, accepted 40/40 (0.91-1.00 each) | `python scripts/measure_refusal.py` (needs the model file) |
| Writer, single pass (no repair) | 31/40 tuned, 13/20 fresh | `python scripts/measure_outcomes_v2.py`, `scripts/measure_repair_fresh2.py` (needs the model file) |
| Writer, with the repair the pipeline ships | 40/40 and 20/20 kept, of which 4 and 0 are verbatim copies | `python scripts/measure_shipped_repair.py --chatml` (needs the model file) |
| Ablation: which safeguard keeps unsupported lines out | refusal removes all 40; the checker alone leaves 3 | `python scripts/measure_ablation.py` (no model needed once the forced rows are stored) |
| Test suite | the whole suite passes, no skips; `pytest -q` prints the count, and it is not repeated here because it moves with every round (D133) | `pytest -q` |

### Numbers that do not hold, and are published anyway

| What | Number | Why it is here |
| --- | --- | --- |
| Contradictions that change the relation between words | 13 of 20 refused on the blind family; antonym 1/4, entity 1/4 | The rules recognise the vocabulary they were written from. This is the project's main limitation and it is measured, not hidden |
| The local writer's section task | 0 cited lines from the shipped prompt on 3.1-3.3; 5 from a LINE/QUOTE variant, 2 of them copies | A 1.5B model ignores a prose citation rule. The variant is in the code and is not the default (D123, D124) |
| Layout on real handwriting | never measured | Every page measured here is synthetic, drawn by this repository. This is the first thing real use will break |
| The 7B writer | measured on a rented CPU. Tuned 40: 31 kept both, 7B copied 28 against 21. Fresh 19: 7B 15 kept all 15 copied, against 19 kept with 13 copies. Fresh2 20: both 13 kept, 7B copied none | 4.68 GB against 2.04 GB of RAM here, so it ran elsewhere; the pair compares model size across two machines. The failure mode is the prompt skeleton, not the model (D128) |
| The checker on a family generated without reading the checker | blind1 is the closest thing, and its transformation categories were still chosen by someone who has read the rules | Stated so the "blind" claim is not read as stronger than it is |

Every number above is read from a file in `runs/` by `scripts/make_results.py` and printed on
[RESULTS.md](RESULTS.md); [SCORECARD.md](SCORECARD.md) carries the older layout, retrieval and emphasis rows with the
command for each. A number in this file that disagrees with those is a stale number here.

## What it is as a tool, and what it has actually seen

`/upload` takes photographs of note pages, each with its text alongside, and returns one printable PDF for the
sections you pick: a contents page with page numbers, then one page per section with subsection headings in order, a
page reference on every line, borrowed lines labelled with the section they came from, and a block naming the
syllabus outcomes that section does not touch. Nothing you upload is stored: the pages live only while the request
runs, and the PDF is the only thing that survives it. It cannot read handwriting yet, so the text has to arrive with
the page, and the page says so before you press the button.

**Every page measured in this repository is synthetic**, drawn by the repository itself in the style of handwritten
notes. It has never seen a page a person wrote. That is the largest single gap between what is measured here and what
the tool claims, and it is why the layout numbers below are labelled fitted rather than validated.

It is a checkpoint, not a finished product. What runs, what is measured and what is still missing are listed below,
including the numbers that are bad.

## The problem, stated honestly

A generic textbook summary is useless to me for three reasons. It does not
continue from where my notes stopped, it does not look like something I wrote, and
it gives every topic the same weight. My own notes do not: recursion got two pages
and a worked example, stacks got five lines.

So the useful output is not a summary. It is a continuation that keeps my
formatting conventions, spends space the way my earlier notes did, and lets me
check any line against the page it came from.

What this cannot know:

* what my teacher intended, or what will be examined;
* anything that happened in a lecture I did not record;
* whether a topic got more space because it was important or because I was slow
  that day.

The signal is a measurement of what I wrote down. It is labelled "inferred from
your notes", never "exam-important".

It measures **structural emphasis**: how much space a topic got, from page
share, nested subheadings, worked examples and free-standing commentary. It does
not measure semantic depth, and my own labels partly do. That gap is why the
component is described as a structural-emphasis estimator and not a depth
predictor, and why the composite is marked experimental while page count stays the
default baseline.

Every number in this file, with the command that prints it and what it rests on, is in
[SCORECARD.md](SCORECARD.md). That file is regenerated from a clean clone, so a number
here that disagrees with it is a stale number here.

## What runs right now

```
pip install -r requirements.txt      # or: pip install -e .

export PYTHONPATH=src
python -m notes_after_midterms ingest     # fixtures -> SQLite + vector index
python -m notes_after_midterms run --section 3.1
python -m notes_after_midterms eval       # the harness, writes runs/eval-<date>/
python -m notes_after_midterms serve      # HTTP service on 127.0.0.1:8000
# then open http://127.0.0.1:8000/demo  (writes a section and opens it for review)

make reproduce                            # install, tests, eval and all three probes
python -m pytest -q                       # the whole suite, no skips; it prints its own count

# The writer on a local model (needs ollama serve and a pulled model):
python -m eval.refusal_probe --model qwen2.5:7b-instruct
```

`run` produces a section of notes where every factual line carries a page
reference, plus the exact quoted sentence it came from and the character offsets
inside that page. `eval` produces a JSON, Markdown, HTML and CSV report.

Requires Python 3.10+, `numpy`, `Pillow`, `pypdf`, `reportlab`, `jinja2`,
`fastapi`, `uvicorn`, `pytest`. `sentence-transformers` is optional; without it
the embedder falls back and the run report names the encoder it actually used.

## Measured, 2026-12-14

Re-checked from a clean clone on 2026-12-26 at head `06a6ea5`: fresh directory,
fresh virtualenv, install from `requirements.txt` alone, then `pytest -q`, `make
reproduce` and `make gate`. The suite printed 231 passed with no skips on
2026-12-28 (`pytest -q`), and every number in the
table below is what that run printed: line detection 46/46, 33/33, 20/20, 26/26;
block typing 0.913, 0.818, 0.600, 0.731; faithfulness 17/17 extractive and 14/17
deliberately-bad first pass, 17/17 after repair; coverage 6/10 and 7/10 with 24
requirements and 9/10 outcomes fully covered; emphasis 8/12 exact on the shipped
page-count rule; the gate keeping 17/20 lines with 3 withheld; retrieval unchanged. Two had
drifted when the table was first re-checked: the faithfulness denominator is 17
claims, not 16, and the suite was 231 tests at that run, not 52. Both are corrected here rather
than dated to the old run, because a table a stranger cannot reproduce is worse
than no table.

All of this is on synthetic fixtures, not my notebook. Read the caveats.

| What | Number | Denominator | Caveat |
| --- | --- | --- | --- |
| Line detection | precision 1.00, recall 1.00 | 65 lines on 9 pages | Clean synthetic pages. Real pages will be worse. |
| Block-type agreement | 0.938 | 61/65 lines | The thresholds were fitted on these six pages, so this is an upper bound. |
| Line detection, pages drawn by a second renderer | precision 1.00, recall 1.00 | 33/33 lines on 4 pages | A different font, leading, marker set, indent unit, paper and page size. See below. |
| Block-type agreement, pages drawn by a second renderer | 0.879 | 29/33 lines on 4 pages | Was 0.345 at first measurement. This set has been used for two rounds of fixes, so it is no longer a clean hold-out, and the first-word rule below cost it two lines. |
| Line detection, third renderer | precision 1.00, recall 1.00 | 20/20 lines on 3 pages | Measured once, never tuned against. See below. |
| Block-type agreement, third renderer | 0.700 | 14/20 lines on 3 pages | The marker rules still do not generalise: `(a)` reads as a bullet, `=>` as an example. One line better after the first-word rule. |
| Line detection, fourth renderer | precision 1.00, recall 1.00 | 26/26 lines on 4 pages | Ruled paper, serif hand, tight leading. Read 0.87 with one false line per page (the page number) until that defect was fixed, so this number is no longer unbiased: the fix was made in response to this set. |
| Block-type agreement, fourth renderer | 0.692 | 18/26 lines on 4 pages | Was the only layout number no fix had been tuned against. This round did respond to it, so it is no longer untouched: the first-word rule below was written because of its failures. |
| Line detection, fifth renderer | precision 1.00, recall 1.00 | 23/23 lines on 3 pages | Monospace hand, plain paper with a margin rule, `o`, `(a)` and `e.g.` markers. Measured once, never tuned against. |
| Block-type agreement, fifth renderer | 0.739 | 17/23 lines on 3 pages | Measured clean at 0.435 (10/23), then 0.565 after the repeated-marker rule below, which cost no other set a line. The one fix it first suggested, checking size before the marker, was measured and rejected: 114/144 against 119/144 on the four older sets. |
| Block-type agreement, lines with a decidable label only | 0.844, 0.684, 0.792, 0.682 on the four independent sets | 32, 19, 25, 22 lines | One line per set is labelled `uncertain`, a label `classify` cannot produce, so it is a guaranteed failure. The headline rows above count those lines; this row does not. |
| Fixture defect corrected | 0.808 to 0.692 on the fourth renderer | 21/26 to 18/26 | Three of the four independent page generators drew the example marker twice ("eg eg three jobs"), which made the marker wide enough to pass the written-token test by accident. Fixed in the generators; every number re-measured. See `eval/fixture-doubled-marker-2026-12-27.log`. |
| Block-type confusion over the four independent sets | bullet 37/37, prose 8/11, heading 8/8, subheading 11/13, symbol 4/6, numbered 4/10, example 3/10 | 102 lines | The eval prints this table. A shape-based marker-token recogniser, with templates built from the other three page sets, moved numbered and example from 1/20 to 7/20 and cost three prose lines. |
| Marker-token recogniser within one hand | token 52/57 = 0.912, against 37/57 for the shipped rules on the same lines | 57 marked lines over 14 pages, four hands | Nearest template on a 12x12 ink grid, one page held out at a time. 9 tokens, 12 token-and-hand templates. The crop is cut at a 6 px gap while the width rules keep their fitted 5 px, so widening the crop costs no block-typing number. If wired in, the four-set agreement would go from 0.716 to about 0.863, which is an estimate and not measured. |
| Marker-token recogniser across hands, shape descriptor | 78/102 against 73/102 rules-only | 102 lines, four hands | A table built from three hands and scored on the fourth never fires: the nearest template is 28 to 41 grid cells away against a 26-cell threshold, where within one hand it is a few cells. A template library has to be per hand. The recogniser is not wired into the eval, so no published block-typing number depends on it. |
| Recogniser refusal rules, measured and rejected | 76/102 gated against 78/102 ungated | 102 lines | Neither the crop's aspect ratio nor its glyph count separates a token from a short word (medians 0.54 against 0.59, and 1 against 1). Gating the recogniser behind the width test loses the fifth set's two real gains. The three-line prose cost stands. |
| Text-column signal for markers | 13/90 marked lines sit at the page's leftmost body column | 90 marked lines, four hands | The hypothesis was that a marker's body starts at the text column. In these fixtures markers are drawn inline, so the leftmost column belongs to the unmarked lines: the signal is inverted, and this evidence source is unavailable on synthetic pages. |
| Bad-citation probe and control | 25/25 wrong citations withheld, 10/10 correct citations accepted | 25 and 10 cases over every section | The probe used to run on one section with two cases and no control. The control found a false rejection: a claim that was its own quote was judged contradicted, 1 of 10 times. Two relationship checks were fixed. |
| Evidence checker against label sets written from the notes | 28/32 = 0.875: supported 13/13, insufficient 7/10, contradicted 8/9 | 32 pairs over two sets | The first audit was a same-session check. These were labelled from the notes with the rule stated first. They found accepted contradictions, two of which are now caught (a one-token compound swap, and a multiplier word that carried no number). Contradictions stated in different words remain close to a coin flip. |
| ChatGPT design review of the two open decisions | both questions partly misframed; span selection and a 200-probe set recommended | saved verbatim | `critique/2026-12-27-chatgpt-design-decisions.md`; recorded as D76 and D77. The depth composite must beat simple baselines or be removed, and the syllabus becomes a coverage constraint rather than a replacement for personalization. |
| Frozen probe set, current pipeline | 106/146 correct = 0.726 (95% interval 0.65 to 0.79) | 146 probes over six categories, hash `7889e89aaa52` | Supported 40/40, dropped conditions 16/16, inverted ratios 8/8, entity swaps 30/30, negations 12/12, missing evidence 0/40. The last row is the writer's, not the checker's: the extractive writer cannot refuse, which is why the refusal row was measured separately (D99) and why the ablation (D102) put refusal ahead of more rules. Every other row was closed by a rule written from individual failing cases, each gated on the supported set and the bad-citation control; the review's warning that this is transformation-aware rather than blind is recorded in D98 and in `RESULTS.md`. |
| Span selector stand-in on the probe set | 101/153 correct at coverage 0.39, with 60% of answers unsupported | 153 probes | Retrieval plus a score threshold plus the shipped checker, no model. Refusing everything scores 113/153 = 0.739 at zero coverage, so correctness without coverage flatters a selector. The frontier is flat at zero coverage until the checker improves. |
| Model-backed contradiction check | not measured; export and import path tested | 108 claim probes exported | No model is reachable from this sandbox: no Ollama endpoint, no model file, no API key. `scripts/export_probe_set.py`, `scripts/import_model_verdicts.py` and `scripts/model_row_kaggle.py` make the row fillable by one notebook run (`notebooks/model-row.md`), and the round trip is tested with a synthetic all-SUPPORTED answer that scores 39/106. |
| `RESULTS.md` generated from the run files | every number on one page, intervals recomputed from counts | `scripts/make_results.py`; nothing typed by hand | Generating it immediately caught a stored interval that belonged to the model row's last category rather than to the pipeline (106/146 had been stored as [0.193, 0.68]). Fixed, and pinned by a test. |
| Fresh answerable set, after both sentence guards | kept 19/19 (interval 0.83 to 1.00), was 16/19 | same 19 rows, hash `d4557e9ac22b`; eval controls all unchanged | Two rules, written months apart, refused a correct line for where its sentence ended, and neither was visible on a set whose quotes are single sentences. Nineteen rows is a small sample and the set has now been used twice, so this is a transformation-aware number, not a blind one. Log: `eval/sentence-guard-shipped-2026-12-27.log`. |
| Fresh answerable set, first run | kept 16/19 = 0.842 (0.62 to 0.94) | 19 rows, hash `d4557e9ac22b`, built from the families' untouched control sentences; no writer, parser or prompt decision was made against them | The tuned 40-row set scored 30/40 with the same harness, so it was not inflating the number. Two rules were refusing lines that are exactly one sentence of a two-sentence quote; one is fixed here, the second is written and held back for eval verification (`patches/2026-12-27-sentence-guards.patch`). Log: `eval/writer-fresh-2026-12-27.log`. |
| Parser variants on the writer harness | shipped 30/40 kept, two alternatives 27/40 and 24/40, both rejected; re-parsed on 2026-12-27 with the sentence guards in, all three read 31/31/30 (D109) | same 40 stored replies, no model re-runs | The ten withheld rows are five model format failures and five parser shapes, none of them the checker being strict. Three defensible parsers rank in an order the reasoning did not predict, so the set can no longer choose between them and tuning stops. The ablation's 10/40 is an upper bound including five harness losses. Log: `eval/parser-variants-2026-12-27.log`. |
| Ablation: which safeguard keeps unsupported lines out | A writer alone 40/40 unsupported kept; B writer+checker 1/40; C writer+refusal 0/40; D both 0/40. Answerable kept: A 40, B 30, C 40, D 30. Re-run 2026-12-27: B 3/40 unsupported, answerable B 31/40, false rejection 22.5% (D108, D109) | 80 frozen rows, hash `41b8f13a909d`, 40 forced generations on the unanswerable half, Qwen2.5-1.5B Q4 CPU | Refusal carries the row: all 40 removed, nothing lost on the answerable half. The checker catches 39/40 forced unsupported lines but withholds 25% of answerable rows, twelve times the review's 2pp tolerance. The one false accept is a line inventing a structure the notes never mention. Log: `eval/ablation-2026-12-27.log`. |
| Writer outcomes after the harness fix | kept 30/40 (was 15/40), withheld 10/40, target 36/40, model unchanged | 80 rows, hash `41b8f13a909d`, Qwen2.5-1.5B Q4 CPU | The writer now cites its own sentence and the parser takes one line, which doubled the row without touching the model. Only 14 of 40 citations were verbatim in the evidence, so 26 fell back to a heuristic. A second parser change scored 27/40 and was rejected. Log: `eval/refusal-outcomes-v2-2026-12-27.log`. |
| Writer three-way outcomes, same frozen set | refused 40/40 on the unanswerable half; kept 15/40, withheld 25/40 on the answerable half (target 36/40) | 80 rows, hash `41b8f13a909d`, Qwen2.5-1.5B Q4 CPU | The cause is visible in the rows: 37 of 40 outputs are multi-sentence despite the instruction, and all 3 single-sentence outputs were kept. The quote is assigned by a heuristic rather than by the writer, which is a limit of this measurement and is fixed next. Log: `eval/refusal-outcomes-2026-12-27.log`. |
| Writer refusal row, frozen set | refusal 40/40 (0.91 to 1.00) and acceptance 40/40 (0.91 to 1.00) on Qwen2.5-1.5B Q4 CPU | 80 rows, hash `41b8f13a909d`: 40 requirements the notes do not answer, 40 they do, same retrieval on both halves | Both halves, because a writer that always refuses would score 40/0. The model is a floor and is named as one: the 7B has since been run and keeps fewer rows, all of them copies (D128). The task is a two-way judgement, not line generation, so this does not show the writer produces good notes. Log: `eval/refusal-row-2026-12-27.log`. |
| Design review applied: writer refusal over more lists | decision recorded in `critique/2026-12-27-writer-vs-lists.md`; the eight curated vocabularies are frozen, `missing_evidence` 0/40 is the next target | thresholds from the review: refusal >= 38/40, generation >= 36/40 on matched controls, rules must cut unsupported claims >= 20% relative for <= 2pp extra false rejection | The review's reason: the project showed it can build a rule once a category of error is known, not that the checker finds unknown categories. Its correction to the method: pre-generated is not held out if the transformation was seen while writing the rule. |
| Side-swap vocabulary, judged on a fresh family | `family_v8` 11/11 (was 1/11), `family_v9` confused terms 0/26 unchanged, tuned set still 106/106 | `family_v9` (height/depth, key/value, node/edge, 26 + 8 controls) generated before the change | The two sides of one structure are the same substitution the algorithm rule already counts. The ninth held-out family found the largest gap yet: all 26 confused-term swaps are accepted. Log: `eval/side-swap-2026-12-27.log`. |
| Algorithm-substitution check, judged on a fresh family | `family_v7` 5/5 (was 0/5), `family_v8` side swaps 1/11 unchanged, tuned set still 106/106 | `family_v8` (side swap, 11 + 8 controls) generated before the rule | Counts per group member rather than new names, because a sentence naming two traversals can substitute one by repeating the other. The held-out family shows the largest gap yet: 10 of 11 side swaps are accepted. Log: `eval/algorithm-swap-2026-12-27.log`. |
| Causal-connective check, judged on a fresh family | `family_v6` 9/9 (was 0/9), `family_v7` named swaps 0/5 unchanged, tuned set still 106/106 | `family_v7` (named algorithm swap, 5 + 8 controls) generated before the rule | A claim that says "because" where the quote says "despite" reverses the explanation with the same words in the same order. The held-out family shows the next gap: every named-algorithm swap is accepted. Log: `eval/connective-flip-2026-12-27.log`. |
| Antonym-flip check, judged on a fresh family | `family_v5` 10/10 (was 4/10), `family_v6` causal swaps 0/9 unchanged, tuned set still 106/106 | `family_v6` (causal swap, 9 + 8 controls) generated before the rule | The rule compares the balance of a pair of opposites between claim and quote, so a sentence containing both words and swapping one is still caught. The held-out family exposed the worst gap so far: every causal swap is accepted. Log: `eval/antonym-flip-2026-12-27.log`. |
| Logarithm-base check, judged on a fresh family | `family_v4` 24/24 (was 22/24), `family_v5` antonym flips 4/10 unchanged, tuned set still 106/106 | `family_v5` (antonym flip, 10 + 8 controls) generated before the rule | log2 and log3 are different functions; a claim that changes the base states a different quantity. The held-out family did not move, which is the honest result for a specific rule, and it exposed the next gap: 6 of 10 antonym flips are accepted. Log: `eval/log-base-2026-12-27.log`. |
| Overlap guard fixed, judged on a fresh family | `family_v2` 30/30 (was 26/30), `family_v3` 15/15, `family_v4` 22/24 unchanged, tuned set still 106/106 | `family_v4` (number changed, 24 + 8 controls) generated before the change | The guard measured Jaccard of the pair, so adding twelve words to an eight-word quote hid four real cases; it now measures how much of the quote the claim restates. The held-out family shows no regression rather than a gain, which is what a guard fix should show. Log: `eval/overlap-guard-2026-12-27.log`. |
| Added-condition rule, judged on a held-out family | `family_v2` 26/30 = 0.867 (was 13/30), `family_v3` 15/15 (was 12/15), controls 10/10 and 8/8, tuned set still 106/106 | `family_v3` generated before the rule existed, 15 probes + 8 controls | The rule: a condition marker the claim carries and the quote does not, with 0.6 overlap, is insufficient. The held-out family is the evidence: 12/15 to 15/15 on cases that never shaped the rule. Log: `eval/added-condition-rule-2026-12-27.log`. |
| Held-out probe family (`family_v2`, added condition) | 13/30 = 0.433 (interval 0.27 to 0.61), control 10/10 | 30 probes generated from source text with the transformation defined first; 10 untouched controls | The checker accepts 17 of 30 claims that attach a condition the quote never mentions. Same checker, same day, 106/106 on the tuned set and 13/30 on this one: the gap is the honest measure of how much of five rounds of rules was fitting. Log: `eval/family-v2-baseline-2026-12-27.log`. |
| Bound-direction check | inverted_ratio probes 8/8 (was 7/8), claim probes 106/106, all probes 106/146 = 0.726 | 146 probes, hash `7889e89aaa52`, supported 40/40, control 10/10, extractive 17/17 unchanged | The last accepted claim probe stated the same bound the other way ("at most floor(log2 n)" for "at least"). 106/106 is not a generalisation claim: five rounds of rules were written against these cases, so the set is exhausted as a measure. The independent estimate is the audits, 17/20. Log: `eval/bound-direction-2026-12-27.log`. |
| Dropped-condition check | dropped_condition probes 16/16 (was 10/16), claim probes 105/106 = 0.991, all probes 105/146 = 0.719 | 146 probes, hash `7889e89aaa52`, supported 40/40, control 10/10, extractive 17/17 with nothing withheld | A claim that is its quote with the qualifier cut out asserts more than the quote: deletion keeps word order, so the rule recovers what was cut and checks it for a bound. It answers INSUFFICIENT, not CONTRADICTED, because the claim is broader than its evidence. Log: `eval/dropped-condition-2026-12-27.log`. |
| Entity-swap check | wrong_entity probes 30/30 (was 25/30), claim probes 99/106 = 0.934, all probes 99/146 = 0.678 | 146 probes, hash `7889e89aaa52`, supported 40/40 and control 10/10 unchanged | A claim about the linked list where the quote is about the array restates the sentence with one word changed. The rule uses a closed set of twelve structures and an overlap guard, so its 30/30 is a statement about that vocabulary, not about entity swaps in general. Log: `eval/entity-swap-2026-12-27.log`. |
| Quantifier-flip check | negation probes 12/12 (was 6/12), claim probes 94/106 = 0.887 (was 88/106 = 0.830), all probes 94/146 = 0.644 | 146 probes, hash `7889e89aaa52`, supported 40/40 and control 10/10 unchanged | A claim that says "some" of what the quote says "no" about reverses the meaning without adding a negator, so the negation check could not see six probes it should have caught. Two guards came from two failures: a self-quote carrying both "every" and "without" was rejected by the first version. Log: `eval/quantifier-polarity-2026-12-27.log`. |
| Model row, small open model on CPU | 53/106 = 0.500 (interval 0.41 to 0.59) against the rules' 106/106 on the claim probes and 106/146 over all six categories | 106 claim probes, hash `7889e89aaa52`, Qwen2.5-1.5B Q4, temp 0, grammar-constrained | It answers SUPPORTED on 53 of the 66 altered probes: 0 of 30 entity swaps and 0 of 16 dropped conditions caught, 8/8 on inverted ratios against the rules' 7/8. A small model is not a candidate checker, and this row does not stand in for the 7B. Log: `eval/model-row-local-2026-12-27.log`. |
| Depth-band experiment on 25 held-out topics | majority class 0.560, composite 0.400, page count 0.400, block count 0.320 | 25 topics, cut points frozen on 12 | The design review's condition for keeping automatic topic-level depth was that it beat simple baselines. It does not: 0.16 behind the majority class on exact agreement and 0.10 Spearman, which is noise. Per the review, topic-level depth is now the student's choice: `--depth brief|standard|deep`, defaulting to standard. The measured band is still reported, as a diagnostic. |
| Connected-component marker rule | not adopted | 25/33, 7/20, 19/26 on the three independent sets | Worse than the current rule everywhere. Measured, published, and the code is behind a flag that stays off. See below. |
| Character error rate | not measured | — | Characters come from the fixture sidecar. The metric itself is self-tested at 0.15 injected noise and returns 0.10–0.12. |
| Emphasis band, exact agreement, per topic (provisional) | 0.333 | 4/12 labelled topics | What ships after the 2026-12-27 cut-point fix: sections are banded on notebook pages spanned, topics fall back to the composite because their page counts cannot express three bands. Lower than the 8/12 the collapsed rule reported, which was measured on a population where page counts spread. See below. |
| Emphasis band, exact agreement, per section | 0.333 | 4/12 labelled topics | The unit this used to measure, banded by the same shipped rule. No section-level predictor can exceed 8/12 on these labels. |
| Emphasis composite, reported as a diagnostic | 6/12 exact, spearman 0.581 | 12 labelled topics | Not used to band. Its continuous score orders the labels better than page count does (spearman 0.691 against 0.566), which is the only reason it is kept. |
| Retrieval, single-page recall@6 | 1.00 | 20/20 prompts | Every mode ties; the fixture is too easy here. |
| Retrieval, cross-section all-pages recall@6 | dense 0.625, hybrid 0.812, graph 0.875, on **16 prompts, of which 12 were authored after the first four-prompt result was known** | 16 prompts, 6 sections, one fixture | **Thin, and the first row to pull on.** (The emphasis band, 4/12 exact on twelve labelled topics, is the other thin one.) Sixteen prompts is the whole sample. The first run had four and the graph looked perfect on them (4/4 against hybrid's 3/4); the other twelve were authored afterwards, by the same person, who had seen that. The run log records that none was written from a mode's results and that the gold pages are the sections the textbook states the relationship in, but a set authored with the earlier picture in view is not a pre-registered one, so 0.875 is not a clean hold-out number. On sixteen the graph is one prompt better than hybrid (14/16 against 13/16) and misses nothing hybrid gets; any-page recall is 16/16 for all three modes, so the ordering is about which page ranks first, not whether the right page is reachable. One synthetic fixture, six sections, and bge-m3 reproducing the same table is a check on the index, not a second corpus. Read 0.875 as "one prompt ahead of hybrid on a sample of sixteen". |
| Faithfulness, extractive writer | 17/17 supported on first pass | 17 claims | Extractive lines are built from the quote, so this is expected. |
| Faithfulness, deliberately bad writer | 14/17 supported on first pass | 17 claims | 3 caught and repaired. The harness can fail things. |
| Wrong-citation probe | 2/2 withheld | 2 cases | A quote from one span with another span's id is refused, not repaired. |
| Evidence checker vs hand labels | 12/12 | 12 pairs | I wrote both the checker and the labels in one session. Consistency, not validation. |
| Syllabus coverage, original word proxy | 0.60 | 6/10 second-half outcomes | Every outcome word over four characters, exam verb included, must mostly appear. A note that answers "Describe the three traversals" without the words "describe" or "three" scores zero here. Weak, and kept for comparability. |
| Syllabus coverage, content proxy | 0.70 | 7/10 second-half outcomes | Same notes, exam verb dropped and plurals folded, so it asks whether the subject matter is there. Still a keyword proxy. |
| Syllabus coverage, atomic requirements | 0.96 | 23/24 requirements, 9/10 outcomes fully covered | Hand-written requirements per outcome, each satisfied only by a single cited line, frozen before scoring. The one miss is "a rotation named or described" in section 3.2. Written by the same person who built the pipeline, so a better denominator, not an independent judgement. |
| Lines a requirement cover needs, against the band budget | 4, 3, 3 needed against a budget of 5 | per section, 3.2 / 3.3 / 3.1 | A greedy cover fits inside the band budget in every section with room to spare, so the one uncovered requirement is a selection problem, not a length problem. Measured every run and recorded in the run trace; set cover is not used to choose lines, because as a selector it scored worse on every coverage measure (see DECISIONS D28). |
| Style rubric, on the inferred profile | 0.75 | 3 of 4 structural items | Scores the profile inferred from the earlier notes against a hand-written reference of those same notes, so it measures the inference. No human preference test has been run. |
| Style rubric, on the writer's output | 0.417 | 5 of 12 item-sections | The same four items, applied to what the writer produced for 3.1-3.3. Bullet length fails in all three sections (median 13.5-14.5 words against the earlier notes' 5-8) and heading depth fails in all three (2 levels against 3). The extractive writer copies sentences, so it cannot shorten without dropping words the verifier checks; the local model's prompt now takes its ceiling from the profile's band (7 words, the notes' own median) instead of a flat 22, and that is a measured improvement: first-pass support rises from 7/15 to 11/19 and the writer's own lines fall from a median of 13 words to 7, which is where the earlier notes sit. A single run had said otherwise; three ceilings measured in one session reversed it, and the log says so. Heading depth is a fixture property: the textbook's spans never go deeper than two heading levels, so three would mean inventing structure. `python -m eval.style_probe`. |

### The writer stage on a local model, 2026-12-26

The writer can run on an open model served by Ollama instead of the extractive
writer, so no page leaves the machine. Measured on a free Kaggle T4 (x2) with
`qwen2.5:7b-instruct` at 4-bit and `bge-m3` for embeddings: 102 model calls, 97 s
of model time, 115 s wall clock including ingest, all at the shipped ceiling. The numbers below were re-measured
under the page-count banding that ships and reproduced exactly what the previous
banding gave, because these three sections land in the same bands either way;
`eval/refusal-probe-2026-12-27-widened.log` is that run, and the two earlier logs
are kept because what they measured changed as the sample grew.

| What | Extractive (shipped) | qwen2.5:7b via Ollama | Denominator |
| --- | --- | --- | --- |
| Cites a line on evidence that cannot answer the requirement | 20 | 0 | 20 probes |
| ...of those citations the verifier catches afterwards | 0 | 0 | of the cited |
| Refuses on evidence that *does* answer the requirement (over-refusal) | 0 | 12 | 20 probes |
| Refuses when the answer is in the evidence but ranked last | — | 13 | 20 paired probes |
| Lines written on answerable evidence that then pass the verifier | 17 | 4 | 8 written |
| First-pass supported lines, sections 3.1-3.3 | 17 | 11 | 17 / 19 claims (0.579) |
| Lines repaired by falling back to the exact quote | 0 | 6 | — |
| Lines withheld because no repair passed the checks | 0 | 2 | 1 with either repair path; the single-line difference cannot be separated from draft variance, but the copies fall from 6 to 5, which is the reason to ship it |
| Median words per line the writer wrote itself | 0 (all copies) | 7 | — |
| Retrieval with bge-m3, single-page recall@6 | 1.00 | 1.00 | 20 prompts |

Read together, the three rows say different things and all three belong here. The
extractive writer never refuses and has no way to: on evidence that cannot answer
the requirement it still fills the budget, citing 10 of 10, and every one of those
lines passes the checker because it is a verbatim copy of the wrong evidence. The
local model refused all 20, which looks perfect until the control row: it also
refused 12 of 20 when the evidence did answer the question, and only 4 of the 8
lines it wrote there passed the evidence check. So on this paired benchmark the
model did not distinguish answerable from unanswerable requirements: it refuses
most of both. It can write a line the verifier accepts, about half the time, when
the evidence is there. That is weaker than "its refusal ignores the
evidence": a model applying an over-conservative threshold, or fighting an unclear
instruction, would produce the same table. What the numbers do not settle is which
of those it is. Where it did write, it dropped conditions and bounds:
8 of 15 lines failed the evidence check on the first pass, all as `insufficient`;
6 were repaired to their exact quote and 2 were withheld, because for those two the
repaired line failed the same checks and there was nothing left to emit. The
rendered notes stayed fully cited because the repair path, not the writer, is what
keeps them honest. The first run of this probe, made before the verifier gained its
relationship checks, repaired all 8 and withheld none; the first-pass count is the
same in both, so the stricter checks did not catch a new bad line here, they
stopped two bad repairs from being printed.

bge-m3 reproduces the shipped retrieval numbers exactly (single-page 20/20;
cross-section all-pages dense 0.625, hybrid 0.812, graph 0.875 over sixteen prompts, twelve of them authored after the first four-prompt result was known),
so a weaker index is not what produced any of the rows above.

Burying the answer changes almost nothing (refusal 0.60 to 0.65, supported 0.20 to
0.15 over 20 paired probes), so the refusals are not a ranking problem a better
retriever would fix.

### Which prompt refuses least, 2026-12-27

The one-line prompt was varied one thing at a time, on the same 60 probes, with the
differences pinned by tests so each variant changes only what it claims to.

| Prompt variant | Answerable, answer in top six | ...supported | Answer ranked last | ...supported | Absent evidence | Model calls |
| --- | --- | --- | --- | --- | --- | --- |
| base | refused 12/20 | 4/20 | refused 13/20 | 3/20 | cited 0/20 | 63 |
| answer criteria in the rules | refused 10/20 | 5/20 | refused 12/20 | 4/20 | cited 0/20 | 63 |
| evidence before the refusal rule | refused 14/20 | 3/20 | refused 17/20 | 1/20 | cited 0/20 | 63 |
| restate the requirement first | refused 9/20 | 6/20 | refused 10/20 | 5/20 | cited 0/20 | 123 |

Restating the requirement first is the only variant that improves both answerable
groups at once: 19 refusals instead of 25 over the 40 answerable probes, and 11 of
its written lines pass the verifier instead of 7, with the absent-evidence group
still at 0 of 20 cited. Re-measured on 2026-12-27 under the shipped
word ceiling, the same gap holds (19 refusals against 25, 11 supported against 7), so the
variant is not an artefact of the old ceiling. The pipeline still keeps the base prompt,
because on the section task restate writes fewer lines and supports fewer of them
(8 of 15 against 11 of 19); the probe's recommended variant is restate, at one extra model
call per probe. A two-step self-check, where the model is first asked
whether the evidence answers the requirement and writes only if it says yes, was measured on
2026-12-27 and is worse than both: it refuses 33 of the 40 answerable requirements against
base's 25 and restate's 19, while costing fewer calls (84 against 102 and 126). Cheap and
wrong is the worst combination, so it stays in the code as a measured negative. It costs a second model call per probe. Putting the evidence
before the refusal rule is a clean negative: the model refuses more, 14 and 17 of 20.
Twenty probes per group means a two- or three-probe difference is inside noise, so
the conclusion rests on the direction holding in both groups, not on either alone.
That preference does not survive on the task the pipeline runs. With the restate
step in the section prompt, sections 3.1-3.3 give 6 first-pass supported lines of 14
against the base prompt's 7 of 15, with the same 6 repairs, the same 2 withheld and
one refusal where base refused none. So the pipeline keeps the base prompt and the
variants stay an instrument for the probe. What the section task loses on is not
refusal at all: every first-pass failure in both columns is `insufficient`, a
dropped condition, quantity or bound, and the repair path hides that by falling back
to the exact quote. `eval/section-prompt-restate-2026-12-27.log` has the table.

Asking the model to fix its own rejected line barely works, and how you ask matters.
Given the rejected line, the evidence sentence and the verifier's reason, a free
rewrite rescued 1 of the 8 first-pass failures; an append-style repair, told to change
as little as possible and add only the clause the reason names, rescued 3. First-pass
support is unchanged either way, because a repair happens after it. The first attempt
at this reported 0 of 8, which was a measurement bug: the count was written into the
saved run row and not into the result the probe reads, so the probe reported a zero it
never measured. That is now a test (`eval/repair-modes-2026-12-27.log`).

A second repair attempt earns nothing: 3 of 8 either way, for 101 model calls against
85, so the repair thread stops there.

The number worth carrying forward is the copied share, and the render now carries it:
every section opens with a line such as `_lines: 6, of which 6 are the cited sentence
word for word_`. With the shipped repair path, 6 of the 13 kept local-model lines in
these three sections are the evidence sentence verbatim rather than prose the model
wrote; the append repair takes that to 5. The extractive writer is 17 of 17 copies by
design, and its sections say so.

Caveats, in order of how much they matter: twenty probes and fifteen claims are small;
one model, one temperature (0), one GPU; the one-line probe says a refusal is
allowed while the section task asks for a fixed number of lines, and the same model
behaved differently under the two, so refusal is prompt-sensitive; and none of this
ran on a real notebook page, only on the fixtures this repository draws.

```
python -m eval.refusal_probe --model qwen2.5:7b-instruct
# writes runs/refusal-probe-<date>/report.json and prints the summary
bash eval/kaggle_run.sh    # the same run on a fresh Kaggle GPU notebook
```

**The hosted demo stays extractive.** A hosted function cannot serve an Ollama
model, so the copy at hand-written-learning.vercel.app runs the extractive writer
and nothing here changes that. The local path is local-only, and what makes it
checkable rather than claimed is a recorded run in the repository:
`eval/refusal-probe-2026-12-26.log` holds one full run, the command, the model
pull, the printed output and these numbers. The session it came from is a private
Kaggle notebook at
https://www.kaggle.com/code/djp177/handwritten-learning-local-writer-refusal-probe
(Kaggle, free T4 x2); the log is the copy anyone can read.

### The local writer's section task, measured, 2026-12-28

With the 1.5B floor model, the shipped section prompt produces **no cited line at all** on the three second-half
sections: it asks for bullets ending in `[E<n>]` and the model writes bullets with no citation, so every line is
dropped as uncited before the checker sees it (0 kept, 17 uncited). A variant that asks for `LINE:`/`QUOTE:` pairs
keeps five lines, six are withheld and two of the five are verbatim copies of the evidence sentence. The variant is
in the code and is not the default: five lines across three sections is a direction, not a rate (D123, D124). The
shipped writer is the extractive one; the local-model path is opt-in.

### The writer row, and why it is quoted as a pair, 2026-12-28

Two numbers describe the local writer and neither is honest alone. Single pass, a line the checker refuses is
withheld: **31/40 kept on the tuned answerable set, 13/20 on the fresh one**. With the repair step the pipeline
ships, every refused line is re-asked once with the rejection reason and, failing that, replaced by the exact
evidence sentence: **40/40 and 20/20 kept, of which 4 and 0 are verbatim copies**. A copied line is not a written
line, so the kept count and the copied share belong in the same sentence; the repaired prompt that produces 12
written lines out of 16 was chosen on that measurement (D116, D118, D119).

### What the verifier establishes, and what it does not, 2026-12-27

Two pre-registered sets now measure the checker from both sides. Both were built from external corpora with a
fixed transformation schedule and a seeded draw, and both were committed to this repository before the checker
was run on them (D110, D112); the numbers below are in `RESULTS.md`, read from the run files.

| Question | Set | Result |
| --- | --- | --- |
| Does it refuse claims that are wrong, in wording nobody selected? | `family_blind1`, 40 probes | 33/40. Controls 20/20; number changed 4/4; negation 4/4; condition added 3/4; **antonym flipped 1/4; entity swapped 1/4** |
| Does it refuse claims that are right but worded differently? | `family_paraphrase1`, 24 probes | 23/24 accepted. The one refusal is a reordered clause |
| Does it refuse claims whose structure changed but whose meaning did not? | `family_paraphrase_heavy`, 21 probes | 21/21 accepted |

A third set tests structure rather than words (`family_paraphrase_heavy`, 21 probes, also pre-registered):
a definition restated, two sentences merged, a because-clause turned into a so-clause. **21/21 accepted.**

Read together they say something specific, and it is not flattering: the verifier accepts rewrites of every size
that keep the words, and misses contradictions that change the relation between them, because its rules
recognise the vocabulary they were written from rather than the relation between the words. It is neither
conservative nor permissive; it is vocabulary-bound, which is what the design review predicted and what these
three sets measure (D110, D112, D113).

So the claim this project may make is narrow: **a kept line passed the deterministic checks.** It may not claim
that a kept line is semantically correct, and a reader who needs that guarantee does not have it here. The
reviewer's own summary of the risk: a student can be handed a wrong definition, marked as verified (D111).

### What the verifier does not check, 2026-12-26

The evidence check compares a claim with its quote for quantities, complexity
bounds, negation, dropped conditions, qualifiers and term coverage. All of those
are tests that certain tokens are present. None of them tests the relation between
the tokens, so `eval/contrastive_probe.py` builds minimal pairs: real sentences
from the fixture textbook, each edited to change only the relationship, keeping
every other word.

| Edit | Pairs | Accepted by the verifier |
| --- | --- | --- |
| Two entities exchange places | 5 | 5 |
| A bound moves to another operation in the same span | 1 | 1 |
| "some" becomes "every", "may" becomes "always" | 8 | 8 |
| A negation is deleted | 4 | 3 |
| A number is replaced by another number from the span | 4 | 0 |
| **All** | **22** | **17 (0.77)** |

The positive control is the unmodified sentence, and it matters twice over. With
the sentence as the quote, 83 of 84 are accepted (0.988), so the checker is not
simply rejecting things. With the whole span as the quote, only 55 of 84 are
(0.655): any condition word anywhere in the span ("when", "if") then counts as a
condition the claim dropped, so the same sentence passes or fails depending on how
much text is called the quote. The local-model writer cites a span, which is why
8 of its 15 lines needed repair.

Read plainly, before the fix: the verifier caught a changed number every time and a
deleted negation once in four, and accepted every relationship reversal and every
quantifier change. It established that a citation exists and that the vocabulary
matched. It did not establish that the line meant what the source meant.

Four relationship checks were then added to the evidence check: a bound must sit
next to the same subject in the claim as in the quote, two subjects mentioned in
both must keep their relative order, a hedged source ("some", "may") may not become
a universal ("every", "always"), and a bound may not change direction ("at most" is
not "at least"). The direction check is what caught six of the eight quantifier
pairs, since most of those edits were "at most" to "at least" rather than a change
of quantifier.

| | Before | After |
| --- | --- | --- |
| Minimal pairs accepted | 17/22 (0.77) | 5/22 (0.23) |
| Entity swap | 5/5 | 0/5 |
| Quantifier change, including "at most" to "at least" | 8/8 | 1/8 |
| Deleted negation | 3/4 | 3/4 |
| Changed number | 0/4 | 0/4 |
| Positive control, sentence as quote | 83/84 | 83/84 |
| Positive control, span as quote | 55/84 | 53/84 |
| Pipeline faithfulness | 17/17, 14/17 | 17/17, 14/17 |

Three families added after those checks were written, and never used to design them,
show where the limit is. Definition converses ("a leaf is a node with no children" to
"a leaf is not a node with no children") are caught 6 of 7, because the negation rule
already covers them, so the rule set is not useless on unfamiliar edits. Swapping a
definition's subject and predicate ("a stack is a collection with last-in-first-out
order" to "a collection with last-in-first-out order is a stack") is accepted 10 of
10, but five of those ten are still true statements, so the family is half valid. The
five that are broken English ("O(n log n) in the best, average and worst case is a
total cost") all passed, which says the checker reads words and not sentences. Operation swaps ("enqueue removes at the rear and
dequeue adds from the front") were accepted 3 of 3, and cause-effect reversals 4 of
4, though a reversed explanation is often still true, so only the operation swaps
count as defects. The qualifier family: qualifier swaps ("best case" to "worst
case", which turns "in the worst case, when all keys collide" into "in the best
case") were accepted 3 of 3 before and 1 of 3 after a fifth check that rejects a
qualifier the quote does not carry. The one that survives is a narrower claim than
its quote ("best, average and best case" against "best, average and worst"), which
the checker treats as supported, and that reading is defensible.

### Does it accept an answer that does not answer? 2026-12-26

The contrastive pairs test whether a reversed claim passes. `eval/answerability_probe.py`
tests the question his ChatGPT ranked first: given a requirement, does the pipeline
accept a line that does not answer it, and reject one that does. Ten second-half
requirements, each run twice: once against the section's own evidence, once against
another section's, with the same extractive writer, so the unanswerable case cites a
real span that cannot answer the requirement.

| | Count | Denominator |
| --- | --- | --- |
| False acceptance: unanswerable requirement accepted as supported | 10 | 10 |
| False rejection: answerable requirement whose line was rejected | 0 | 10 |
| Relevance: accepted and covering half the requirement's content words | 5 | 10 |
| Repair success: repaired, supported, and still on the requirement | 0 | 0 |
| Requirement gate on, pipeline run: lines kept / checked | 17 / 20 | 20 |
| Requirement-aware: accepted and meeting no requirement | 1 | 10 |
| Requirement-aware: unanswerable pairing that did meet one (the probe was wrong) | 1 | 10 |
| With a requirement gate: false acceptance | 1 | 10 |
| With a requirement gate: false rejection | 1 | 10 |

The gate is now an option in the controller (`NOTES_REQUIRE_GATE=1`, off by default).
With it on, the pipeline keeps 17 of 20 lines instead of all 20: three accepted lines
satisfied no atomic requirement of their section. Syllabus coverage does not move
(0.50 and 0.70 either way), so the three lines were costing nothing to drop. What the
gate cannot do is decide whether the remaining lines answer their requirement well; it
can only say that their cited sentence matched a requirement's word groups.

The requirement-aware rows use the atomic requirements frozen in
`fixtures/syllabus/requirements.json` rather than the content-word proxy, and they
disagree with it: the proxy calls five of ten relevant, the requirement spec says nine
of ten satisfy at least one atomic requirement. The spec is the better artefact, being
frozen and atomic, so the proxy was too pessimistic. What the gate row says is the
useful part: accepting a line only when its cited sentence satisfies an atomic
requirement would take false acceptance from ten of ten to one of ten, at the cost of
one false rejection. That gate is simulated in the probe and not yet enforced.

Two things follow. The verifier is permissive in the direction that matters: it never
rejected a line, and it accepted every line that could not answer its requirement.
And "accepted" is not "answers the question": only five of the ten accepted lines
cover even half of the requirement's content words, so the pipeline can produce a
fully cited sheet in which half the lines are on the wrong subject. Relevance here is
a keyword proxy, not a judgement that a line teaches anything.

Twelve of the seventeen holes closed at no cost: the positive control and the
pipeline's own faithfulness numbers did not move. The five that remain are honest
limits. The three deleted negations are left alone because dropping a negation is
sometimes faithful ("the cost does not grow with n" supports "the cost is
constant"), and a blanket rule would reject those; the cost of that rule is not
measured yet. The bound swap that survives has no domain term in its sentence, and
the subject comparison needs one. And the checks compare the subject matter of this
textbook, so a claim about something outside that vocabulary is still checked by
the token tests alone.

### Which emphasis features earn their place, 2026-12-26

The composite scores 6/12 against a page count's 8/12, and his ChatGPT's objection was
that it adds three features, a normalisation, four weights and two cut points for no
gain. `eval/emphasis_compare.py` puts four rungs on the same population, the same
tercile rule and the same twelve labels, each rung adding one feature:

| Rung | Exact | Weighted | Mean abs. band error | Spearman |
| --- | --- | --- | --- | --- |
| Page equivalents | 5/12 | 0.708 | 0.583 | 0.439 |
| + subheading depth | 7/12 | 0.792 | 0.417 | 0.667 |
| + worked examples | 11/12 | 0.958 | 0.083 | 0.904 |
| + digressions (all four) | 9/12 | 0.875 | 0.250 | 0.830 |
| The composite, kept as a diagnostic | 6/12 | 0.750 | 0.500 | 0.581 |

Two things stand out, and only one of them is safe to act on. Worked examples carry
most of the signal: adding that one feature moves exact agreement from 7 to 11. Adding
digressions moves it back down to 9, so the fourth feature is noise on this population.
And the stored composite scores 6/12 while the same four features banded by the same
tercile rule score 9/12, which means the frozen reference's normalisation costs more
than the choice of features does.

An independent label check was run on the labels themselves: a different author, given
only the six note pages and a stated rubric and blind to every feature, banded the three
sections deep, brief, deep. The project's own labels say the same, so the labels agree
3/3 at section level. That validates the labels' direction and not the ladder, which is
scored at topic granularity over twelve topics; one pass by one labeller is not twelve
topic labels.

What this does not settle: the ladder was searched over twelve labels, so 11/12 is a
searched number, not a held-out one, and a five-label gap on twelve labels is not a
basis for changing the default. The comparison is recorded, the default stays as it is,
and what would settle it is more labelled topics, or his own notes.

### Structural emphasis: the ceiling moved, the model did not clear it

Emphasis used to be measured once per textbook section, because every block on a
note page inherited that page's section hint. Twelve labelled topics sit on three
sections and the labels disagree inside a section, so a section-level predictor
cannot exceed **8 of 12** on these labels however it is weighted. The 6/12 this
project reported before was that ceiling, not a tuning failure.

It is now measured per topic: a written heading opens a section node, a subheading
opens a child topic node that owns the blocks under it, and both levels carry the
same four features. That removes the structural ceiling, since topic-level
predictions can differ inside a section.

The scale itself is frozen at ingest. The per-level normalisation ranges and the
two cut points are computed once from the earlier notes, stored, and applied to
anything scored later, so adding an unrelated topic cannot move a band that was
already reported. Each topic also carries its continuous score and its percentile
in that frozen reference, because three bands are three cuts through a noisy
ordering and the ordering is what has signal in it.

What it does not do is beat the trivial baselines:

| How the band is produced | Exact | Weighted | Mean abs. band error |
| --- | --- | --- | --- |
| Four features, frozen cut points (the composite) | 6/12 | 0.750 | 0.500 |
| Four features, recomputed terciles per run | 6/12 | 0.750 | 0.500 |
| Four features, fixed cuts at 0.34/0.67 | 7/12 | 0.750 | 0.500 |
| Page count per topic, same tercile rule (what ships) | 8/12 | 0.833 | 0.333 |
| Block count per topic, same tercile rule | 5/12 | 0.708 | 0.583 |
| Page equivalents, same tercile rule | 5/12 | 0.708 | 0.583 |
| Uniform "standard" everywhere | 6/12 | 0.750 | 0.500 |
| One band per section (the old unit) | 6/12 | 0.750 | 0.500 |

Three things are true at once, and all three belong here:

1. Topic granularity is the right unit in principle: it is the only one that can
   score above the 8/12 ceiling, because a topic-level predictor may differ
   inside a section. It does not get there. What ships is the simplest topic-level
   rule, page count, at 8/12; the four-feature composite scores 6/12, the same as
   guessing "standard" everywhere, so it is reported and not used to band.
2. The four-feature score is not better than counting the pages a topic touched
   (8/12), and it is not better than a single fixed cut on the same features
   (7/12). All six misses are one band off. What the score does do is
   order the labels: spearman 0.691, mean score 0.00 for labels banded brief
   against 0.57 for deep. That ordering is the honest form of the result: a
   ranking, not a classification.
3. Twelve labels cannot separate 6/12 from 8/12. Every number in that table is
   within noise of every other one. Page count ships anyway, because it is the
   simplest rule that reaches the best score, and the composite is kept only for
   its ordering. The banded section says which rule produced it: `_depth: standard
   (from notebook page count)_`.

Where the two rules disagree, and a defect that was fixed on 2026-12-27: `python -m
eval.band_disagreement` compares them node by node. Of the 11 stored nodes, 4 would
get a different band under the other rule (2.2 Stacks & Queues, and the topics
divide & conquer, base + recursive case and linked lists), every one of them between
"standard" and a neighbouring band. The same script shows the shipped rule is
degenerate on this fixture: its two frozen page cut points are both 1.0, so it can
only say "standard" or "deep" and never "brief", and 9 of the 11 nodes come out
"standard". The 8/12 first credited to page count was the tercile rule recomputed
over the twelve labelled topics, where page counts spread, not the rule that ran.

The fix, and its cost: cut points are now frozen per level from distinct page counts,
at the midpoint between neighbouring counts, and a level whose counts cannot express
three bands is banded by the composite with the reason naming that fallback. Three note
pages were added on 2026-12-27 so sections span 2, 3 and 4 pages and cut at 2.5 and 3.5;
topics still touch one page each, because the topic segmenter works within a page, so
they fall back. Agreement with the twelve labels fell from 8/12 to 5/12 and then to
4/12 as the rule gained the ability to express all three bands, and the lower number is
the honest one: the 8/12 came from a population the running rule never saw, and page
count is not a stand-in for the labels. Coverage and faithfulness are unchanged. The
band's status is now an open decision with two costed options in DECISIONS.md D58:
about twenty more human-labelled topics would let 4/12 and 8/12 be separated, and
dropping the band would change all three sections' length budgets (4-5 lines today
against 6-8, 10-12 and 5-7 from requirements alone).

The labels also encode judgements the features cannot see. "Array insertion cost"
is labelled deep because of *three bullets including the realloc case*, which is
one bullet more than a topic labelled standard; no count of lines, pages or
examples separates those two.

What would settle it: topic-level labels written before the features were
computed, at least three labelled topics per section, and content features (does
the topic carry a derivation, a comparison, a cost table) in place of line
counts. Until then the signal is reported as a ranking that is directionally right and
numerically unproven, page count is what bands a section, the composite is reported
and not used to band, and nothing here is ever labelled exam-important.

### Layout on pages it did not draw

The 46/46 and 0.913 above are measured on the six pages the marker and size
thresholds were fitted to, so they say the rules fit those pages and nothing more.
`scripts/make_heldout_pages.py` draws a second set with a different renderer:
upright sans glyphs instead of an italic serif hand, leading of 1.42 body sizes
instead of a fixed rhythm, five marker styles instead of one dash, a 24 px indent
unit instead of 34, one unruled page, one page with a margin-note column, a larger
page and heavier speckle.

On that set the first measurement was line detection 29/33 and block typing
10/29. Three of the causes were defects, not handwriting:

* the bullet rule compared the marker's height with the line's stroke height, so a
  dot or an asterisk, which is as tall as half the x-height, was read as a written
  token and every bullet became a numbered step;
* the symbol rule asked for the absence of letters, so a formula like
  `T(n) = 2T(n/2) + Theta(n)` was read as prose, or as a numbered line when the
  bracket looked like a marker;
* size was measured as median ink rows, which follows the letters in a line as
  much as the font: a subheading with no ascenders ("cost") read smaller than the
  body, and a body line full of tall letters read as a heading. Size is now the
  height most glyphs in the line agree on, which is the x-height for ordinary
  prose and scales with the font;
* a margin note shares its rows with the body line beside it, so row banding could
  never see it and the note was silently lost. Columns are now split before
  banding when a tall empty strip leaves a narrow side column, and lines found
  there are typed as margin notes.

After all three: line detection 33/33, block typing 27/33, with the fitted pages
at 42/46. Two attempts that failed are recorded rather than hidden: counting the
ink groups inside the marker made both sets worse and was reverted, and measuring
the most common ink run per column (rather than per glyph group) made the fitted
pages worse because it measures stroke thickness, not glyph height.

### A third renderer, measured once

The second set has been through two rounds of fixes, so its number is a regression
number. `scripts/make_third_pages.py` draws three pages under assumptions neither
earlier generator used: condensed sans glyphs, leading of 1.6 body sizes, the
markers `o`, `(a)` and `=>`, a larger page, no ruled lines, and one underlined
heading.

Measured once, published as it came out: line detection 20/20, block typing 12/20.
The misses are the marker vocabulary, not the handwriting. `(a) ` is wide enough
that the example-versus-numbered rule reads every line on that page as an example,
`=>` is narrow enough that examples read as bullets, and a symbol line beginning
with a letter and a space reads as a bullet. That rule learned three marker shapes
and met three others.

A fourth set, drawn by `scripts/make_fourth_pages.py`, differs again: a serif
typewriter hand, ruled paper, leading of 1.25 body sizes, the markers `x`, `1)` and
`eg`, a 1000 x 1400 page and a page number in the corner. It was measured once, for
the marker work below, and the first thing it was measured on was left alone: line
detection read precision 0.87 and recall 1.00 (26 of 26 labelled lines found, plus
the page number on each page), block typing 19/26. It also exposed a real defect: the page number
in the corner was being reported as a line of notes on every page, so line
detection precision read 0.867 when the detector had in fact found every line of
writing. That is fixed now (`drop_page_edge_lines`: a line that is the first or
last on the page, under a quarter of the page wide, standing off its neighbour by
more than twice the page's median line gap and set smaller than the notes). The
second and third sets and the fitted pages are unchanged by it, and so is block
typing here. The block-typing number, 19/26, is the one layout number in this
README that no fix was ever tuned against, which makes it the honest estimate of
what this code does on a page it has not seen.

**The layout path is frozen here.** Five marker attempts, one component
measurement, one defect fix, and that is the end of it. No sixth rule and no new
signals, whatever a future page set shows. The next honest measurement is real
handwriting, which needs his pages and his clearance.

**Which numbers are frozen, and how long the fourth set stays clean.** Frozen as of
2026-12-14, at head 3cf8922 and after: line detection 46/46, 33/33, 20/20, 26/26;
block typing 42/46, 27/33, 12/20, 19/26; faithfulness 17/17 extractive first pass;
coverage 6/10 on the original word proxy, 7/10 on the content proxy and 24 atomic
requirements with 9/10 outcomes fully covered; emphasis
6/12 exact with spearman 0.691 against the label bands; retrieval cross-section 0.625
dense, 0.812 hybrid, 0.875 graph over sixteen prompts (twelve of them authored after the first four-prompt
result was known, which is why that row is the one to distrust first). The fourth set's block typing, 19/26, is the only
layout number nothing was ever tuned against, and it stays clean only while nothing
is changed because of it: the day a change is made in response to this set, that
number becomes a regression number like the other three, and the README has to say
so in the same commit that changes it. Coverage, retrieval and faithfulness are not
frozen: those are the numbers still being worked, and every change to them lands in
this table in the same commit that causes it.

The marker question was then attacked the way the third set's failures implied: a
marker's ink was labelled as connected components instead of being measured as a
bounding box, on the theory that a bullet is one short blob while a written token
is two or more blobs with one as tall as the letters. It does not work. The rule
scores 25/33 on the second set against 27/33, 7/20 on the third against 12/20, and
19/26 on the fourth, matching but not beating the rule it would replace. The reason
is in the data: `o` and `x` are letters, so a letter-shaped bullet is 0.57 to 0.62
of the line box tall, and a threshold low enough to call a full stop a bullet also
calls every `o` a written token. Counting blobs answers a question the sets do not
ask; the marker vocabulary is a letter or two, and no single geometric rule reads
it. The component measurement stays in the code as `components.py`, tested, and the
decision that uses it is behind a flag that is off.

That is five attempts at the marker question (shape tests, position tests, a joint
split-and-classify scorer with abstention, ink-group counting, and connected
components), and every one lowered at least one page set. The classifier is frozen.
The review screen shows where its block type is not trusted rather than pretending
otherwise, and the fourth set above is the number to quote for what it does on a
page it has not seen.

What still fails, and why it is not a quick fix:

* a same-sized, unmarked heading is geometrically indistinguishable from a short
  body line, and a formula written in words ("depth d => space O(d)") is not a
  formula by the letters test. Both are reported as misses rather than guessed at.
* three of the four page sets are spent. The fitted pages set the thresholds, the
  second set has been through two rounds of fixes, and the third set's failures
  named the defect the later attempts went after. The fourth is clean only because
  nothing has been changed in response to it, and it stops being clean the moment
  something is. Real handwriting is still unvalidated: the layout code has never
  seen a page a person wrote, and an unbiased number for that needs real pages,
  with his clearance.

## The demo, in one route

`GET /demo` ingests the fixtures if the database is empty, writes section 3.1 and
redirects to that run's review screen. It is the whole demo: synthetic pages in,
notes with a page reference per line, a person correcting them. Nothing accepts an
upload and the cloud path stays off.

`Dockerfile` runs the same thing on a host: the image ships the fixtures, so it
needs no data of its own, and `$PORT` is honoured.

A hosted copy runs at **https://hand-written-learning.vercel.app**, and its front
door opens the upload page. `/demo` there is the fixture review screen and `/sample` is
a printable sheet made on the spot. It is one serverless function (`api/index.py`)
serving the same code, so the paths are the same as local. Its state lives in `/tmp`,
which means a cold start rebuilds the fixtures and one run (about two seconds) and
nothing survives it: the hosted copy keeps nothing on the server. A review mark made
there is stored in your own browser, the screen says so, and a run the current instance
has not seen is rebuilt rather than shown as an error. Run it locally for marks that go
to a database. Uploads work there and are kept the same way everything else is: in the
request's own directory, gone before the response comes back. The cloud vision path
stays off. That deploy is a link someone can open, not a service with a database.

## The two-minute demo

He records this himself, so it has to be followable without me. Start the service
(`python -m notes_after_midterms serve`, or the container) and keep one browser tab
on `http://127.0.0.1:8000/`.

The table below is the narration of the delivered cut, word for word, recorded at
head `c74a8ca`. It is not updated when a result moves: newer numbers go in the
numbers table and the sections above, and the script changes only if the video is
re-cut. Note what the cut does not show, because the product has moved since it was
recorded: the upload page, the printable unit with its contents page, and the fact
that nothing uploaded is stored. Those are described in the sections above.

| Time | On screen | Say |
| --- | --- | --- |
| 0:00 | This README, scrolled to the top | "My notes stop at mid-terms. A summary of the rest of the textbook is useless to me: it does not continue my notes, it does not look like them, and it gives every topic the same weight. Mine do not." |
| 0:15 | Open `/demo`. It writes section 3.1 and lands on the review screen. | "One URL. It reads six note pages, works out how much space each topic got, and writes a section from the textbook in that shape." |
| 0:25 | The browser console, or a terminal running `python -m notes_after_midterms ingest` | "The emphasis signal is four counts per topic: page share, nested subheadings, worked examples, free-standing lines. Frozen at ingest, so a band cannot move later. It measures space, not importance, and it says so." |
| 0:35 | The review screen, scrolled slowly down the five lines | "Every line carries the exact sentence it was built from and the page that sentence is on. Not a citation that exists: the quote, with the page." |
| 1:05 | Click line 1, read the source quote, edit the text, press **Save edit** | "I disagree with this line. I rewrite it. The citation stays attached: same claim, same page, same quote. The screen keeps my words next to the writer's." |
| 1:25 | Click line 3, press **Mark wrong** | "And when a line is simply wrong, I mark it wrong rather than fixing it, so the failure stays visible in the record." |
| 1:35 | Back to this README's numbers table | "The honest part. Line detection is perfect on all four sets of synthetic pages; the fourth found all 26 lines once I fixed the page-number false positive it exposed. Block typing is 42 of 46 on the pages I tuned on, 27 of 33 on a second renderer, 12 of 20 on a third, and 19 of 26 on a fourth I had never seen before I measured it, and that last one is the only number nothing was ever tuned against. The emphasis signal ranks topics roughly right and its bands are no better than guessing, and no better than counting pages." |
| 1:50 | Hold on the last two lines of this section | "Two facts I will not hide. The layout code has never seen a page a person wrote. And the first three page sets are spent: their results shaped the code, and the fourth stops counting the moment I change something because of it. Real handwriting is the next thing it has to survive." |

Two things not to do in the recording: do not open the segmentation internals, and
do not claim that an edited line is still supported by its quote. Keeping the
citation attached is not the same as keeping the claim true, and the screen says so.

## Uploading pages

If you would rather read before you upload anything, `GET /sample` needs no files: it
runs the repository's own fixture pages through the same pipeline and returns the same
printable PDF, made at the moment you ask for it. It is not a stored file, so what you
read is what the tool produces now. It uses synthetic pages rather than a real
notebook, and the sheet says so.

`/upload` is the page a student uses: pick the photos, pick one text file per page
(required, and labelled required; a plain `.txt` with one line per line on the page is enough, and a count mismatch is refused with both numbers), pick one or more sections from a list of the
textbook's own sections, and get a single PDF back with a contents page and one page
per section. It says in the page itself why a page needs its text, and it says that
nothing uploaded is stored.

The page also shows the pairing it made: each photo lists the name of the text file it
was matched with, and a text file that matched no photo is named with the rule (same
name as the photo, apart from the extension). Pairing is by name and is never guessed,
so a file that did not pair is dropped, and the page says so rather than leaving the
person to wonder. A leftover text file with no photo is named and ignored rather than
refused, because the photo it might have belonged to already shows "no text". When the sheet comes back it is left as a link in the page as well as
downloaded, because a download started after the request is not tied to the tap that
began it and a browser is allowed to drop it.

Photos are scaled down in the browser to a 2000 pixel long edge before they are
sent, and an iPhone photo stored as HEIC is converted to JPEG there. That is not a
convenience: the host refuses a request body over 4.5 MB at the edge, before any of
this code runs. Six photos at a phone's 3024x4032 come to 11.8 MB of base64 at full
size and 1.9 MB after the downscale, so before this change the page could carry one
full-resolution photo and refused two. The sheet is the same file either way, and a
page takes 3.8 s of pipeline time at full resolution against 1.5 s at 2000 px. Those
sizes are measured on the repository's own pages rendered up to phone resolution with
sensor noise, a lighting falloff and a 1.5 degree tilt, not on photographs of paper.

`POST /upload` takes JSON: a section id and a list of pages, each with a base64
image and its text. It writes them only to a temporary directory created for that
request, runs the same pipeline, returns the printable sheet as a PDF
(`cache-control: no-store`), and deletes the directory before responding. Nothing is
written to the repo, nothing is stored, no database is touched, and the cloud vision
path stays off.

What is stored, and for how long: nothing, and no time at all. The pages live in the
request's temporary directory and are removed in the same request. The response is
the only thing that survives it.

What it refuses: a page with no text comes back as a 422 that says so, and the page
tells you before you press the button. A file that will not open as a JPEG or PNG is a
422 naming the file and the formats, not a 500. A page stored sideways with an
orientation tag is turned upright before the layout pass reads it, because that pass
looks at pixels and cannot see the tag. A request whose pages gave no usable words at
all is refused rather than answered: the sheet is written from the textbook whether or
not the pages add to it, so a blank photo carrying a real page's text used to come back
as the same 2,957-byte sheet as the real photo, with nothing on it saying that none of
the page had been used. Two pages may also arrive with one file name, which is what a
Files app or a cloud drive hands you: the server gives each its own working name so one
photo cannot replace another, and the page refuses to send two photos with one name at
all, because matching each text file to its photo by name is the only pairing rule it
has. A section the shipped textbook does not have is refused by name with the list of
sections it does have, rather than coming back as "the pages produced no citable lines",
which blames the pages for what the request asked; a section asked for twice is written
once, because one sheet holds one page per section. A page whose text does not match the
lines the photo shows is refused with both numbers, and every such page is named in the
same refusal rather than one page per try. The request may carry `"ocr": "cloud"`; that is
refused with a 409 on any deployment without a configured key and with the cloud path
off, which is every deployment today. This build
reads layout from a photo but not characters, because the cloud vision path is off by
the owner's instruction and there is no local handwriting recogniser. Text has to
arrive with the page, from a browser-side OCR or a phone's own text extraction, or
from a recogniser that is turned on deliberately.

## Printing a section

`GET /review/<run_id>/print.pdf` renders the same lines as an A4 sheet: subsection
headings from each line's own heading path, one bullet per line with its page
reference, a block naming the syllabus outcomes the section does not touch at all,
and a footer saying that a page number is where the sentence came from rather than
proof that it supports the line. A line borrowed from an earlier section keeps its
place and its heading is labelled with the section it came from, so a callback reads
as a callback rather than as a mistake. A single section is a thin sheet; a unit is the
thing a student would actually print, which is what the upload step has to produce.

## Reviewing a section

`python -m notes_after_midterms serve` then open `/review/<run_id>` for any run.
The screen lists the generated lines in order. Each one shows the exact sentence it
was built from and the page that sentence is on, and the person reviewing it can
keep it, edit it, or mark it wrong.

An edit stores a replacement beside the original line. The claim, the span id and
the quote are read from the stored claim and never from the request, so a
corrected line still points at the page it came from, and the difference between
what the writer said and what the person wrote stays on the record.

Saving an edit re-runs the verifier on the new words against the same quote, and
the badge follows that result: an edited line reads "supported, re-checked" only if
the quote supports what the person wrote, and "edited, not re-verified" if it does
not, whatever they pressed. The detail panel shows both checks, the one on the
generated line and the one on the edited line, and says when a line was kept on a
person's judgement rather than a machine check. The re-check is the same verifier
that produced the line, so it inherits its blind spots; it is a second check on the
text, not a stronger claim. The screen
cannot edit a quote, change a page, delete a line or add one: it records a
judgement about a line, not a new document.

## How it is put together

```
src/notes_after_midterms/
  ingest/ocr/layout.py   deskew, line boxes, markers, block type from pixels
  ingest/ocr/gemini.py   the cloud vision path, schema-constrained, gated off by default
  ingest/ocr/synthetic.py fixture characters, clearly labelled as such
  ingest/notes.py        page in, tagged blocks out, failures recorded
  ingest/book.py         PDF page by page, spans that never cross a page
  topics.py              topic segmentation, the four space features, the frozen scale
  emphasis.py            the transfer rule: when an earlier band may be reused
  style.py               block grammar, not a voice clone
  graph.py               typed adjacency, confirmed edges only, one hop
  retrieve.py            dense, hybrid, graph, one budget
  agents/planner.py      what a section needs, and when to abstain
  agents/writer.py       extractive by default, plus a deliberately bad baseline
  agents/verifier.py     hard citation gate, then an evidence check
  orchestrator.py        the bounded controller
  review.py              a run's lines, their citations, and a person's verdict
  api.py                 the service: demo, runs, review
  web/review.html        the review screen, one file, no build step
  render.py              typed blocks to markdown and HTML
  storage.py             SQLite, FTS5, one NumPy matrix
eval/                    the harness, metrics, report
fixtures/                everything the harness runs on
DECISIONS.md             every choice, its reason, and what was rejected
NOTES.md                 what each component does and how it came to be
```

## Fixtures

Everything under `fixtures/` is authored for this repository: a six-page
textbook unit on linear structures and trees, six synthetic handwritten-style note
pages rendered from a known transcription, a 20-outcome syllabus, and hand-written
label files. `scripts/make_fixtures.py` regenerates all of it.

`fixtures/heldout/pages/` and `fixtures/third/pages/` are a second and third set,
each drawn by its own renderer, used to measure layout robustness. They are
authored the same way and are not independent test sets: their results shaped the
implementation.

No page from my notebook is in this repository and none is sent anywhere. The
cloud vision path only runs with `NOTES_ALLOW_CLOUD=1` and a key, and it refuses
material not marked shareable.

## What this file does not claim

Every number above has a command behind it and a denominator beside it. These are
the claims a reader could reasonably hear in them that nothing here measured. They
are listed so that nobody has to guess which is which.

* **That the tool works on handwriting.** Every page measured is drawn by one of
  four renderers in this repository. The layout path will meet real handwriting
  first, and nothing here says how it will do.
* **That the style is close to mine.** The 0.75 rubric scores structural items of the
  inferred profile, not preference, and applied to the writer's own output the same
  items score 5 of 12, with bullets twice as long as the earlier notes'. No person has compared output to my notes blind, so there is no
  number for "looks like I wrote it".
* **That the local model is careful.** It is the opposite: on forty answerable
  requirements it refuses nineteen even under the prompt that suits it best, and it
  never writes a line on evidence that cannot answer. Three prompt designs have been
  measured and the best helps by six requirements; the rate is published as a property
  of a small local model on this task (DECISIONS.md D60), not as a defect waiting for a
  better sentence. The 7B that was run afterwards copies instead of writing, which is
  the same property from the other side (D128).
* **That 6/12 and 8/12 are different.** Twelve labels cannot separate them. Page
  count stays the default because it is simpler, not because the composite was
  shown worse.
* **That acceptance by the verifier means a line is true.** The verifier is a token
  matcher: it catches numbers, some negations, and the relationship families listed
  above, and it misses meaning it was never written to see. Its acceptance rate is a
  measure of the checker, not of the notes.
* **That coverage means exam readiness.** Both coverage numbers are keyword
  proxies. Nothing here knows what the exam asks.
* **That the hosted demo runs any of this.** The hosted copy is the extractive
  writer only. The local-model path is local-only and the recorded run is its
  evidence.

## What is not built yet

* Real notebook pages have never been through this. The layout code has seen three
  sets of pages this repo drew, by three different renderers, and nothing else.
* Character recognition on real handwriting: the cloud path is written but has
  not been run against a page, because that needs my approval and a key.
* An emphasis signal that beats a one-feature baseline. It is measured per topic
  now, but on twelve labels it does not separate from counting pages, and the
  labels encode content judgements the features cannot see.
* The blind style preference test, and the classmate audit of claim/citation
  pairs. Both need people.
* Review by more than one person: the screen exists and works, but nothing has
  been through it except my own clicking, so there is no inter-annotator number.
* A deploy with a database behind it. The hosted copy above is one serverless
  function with `/tmp` state, so review marks reset on a cold start; a version
  that remembers them needs a store this demo does not have.
* Any help with the text a page needs. The tool pairs one line of your text with one
  line it can see in the photo and refuses when the counts disagree, which is the
  honest thing to do but leaves the tidying to you. A phone's text extraction wraps a
  long line into two, so a real page may well be refused on the first try. Nothing here
  re-joins a wrapped line, because deciding which two lines belong together is a guess
  about your page, and no page written by a person has been through this yet, so how
  often it happens is unmeasured.
