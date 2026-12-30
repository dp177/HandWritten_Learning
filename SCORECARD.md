# Scorecard

Every number the README claims, the command that prints it, and where it comes from.
Produced from a clean clone into a fresh virtualenv, `pip install -r requirements.txt`
and nothing else, on 2026-12-26. If a number here disagrees with the README, this file
is right and the README needs fixing.

```bash
git clone https://github.com/dp177/HandWritten_Learning
cd HandWritten_Learning
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
export PYTHONPATH=src
```

| What | Value | Command |
| --- | --- | --- |
| Checker, blind family from an external corpus (pre-registered) | 33/40 = 0.825 (0.68-0.91); controls 20/20, antonym 1/4, entity 1/4 | `python scripts/measure_family_blind1.py` |
| Checker, paraphrase family from an unseen corpus (pre-registered) | 23/24 accepted, false-refusal 4.2% (0.80-0.99) | `python scripts/measure_family_paraphrase1.py` |
| Tests | 219 passed, no skips, on a clean clone | `pytest -q` |
| Line detection | precision 1.00, recall 1.00, 46 lines, 6 pages | `python -m notes_after_midterms eval` |
| Block-type agreement, fitted pages | 0.938 (61/65) | same |
| Block-type agreement, second renderer | 0.879 (29/33) | same |
| Block-type agreement, third renderer | 0.700 (14/20) | same |
| Block-type agreement, fourth renderer | 0.692 (18/26) | same |
| Block-type agreement, fifth renderer | 0.739 (17/23), 0.435 when first measured | same |
| Block-type confusion, four independent sets | 78/102 = 0.765; numbered 4/10, example 3/10, bullet 37/37 | `python -m notes_after_midterms eval` |
| Marker-token recogniser, held out by page | 52/57 = 0.912 tokens within a hand; across hands it never fires (73/102 either way) | `python scripts/measure_marker_tokens.py` |
| Faithfulness, extractive | 17/17 supported first pass | same |
| Faithfulness, deliberately bad writer | 14/17, 3 repaired, 0 withheld | same |
| Bad-citation probe | 2/2 withheld | same |
| Checker against 12 hand labels | 12/12 | same |
| Syllabus coverage, word proxy | 0.50 (5/10) | same |
| Syllabus coverage, content proxy | 0.70 (7/10) | same |
| Retrieval, single-page recall@6 | 1.00 (20/20) | same |
| Retrieval, cross-section all-pages | dense 0.625 (10/16), hybrid 0.812 (13/16), graph 0.875 (14/16), on 16 prompts of which 12 were authored after the first four-prompt result was known (a caveat, not a pre-registered set); graph is one prompt ahead of hybrid and any-page recall is 16/16 for all three modes | `python -m notes_after_midterms eval`, `eval/retrieval-ablation-widened-2026-12-27.log` |
| Style rubric, on the inferred profile | 0.75 of 4 structural items | same |
| Style rubric, on the writer's output | 0.417 (5/12 item-sections); bullets 13.5-14.5 words against the notes' 5-8, heading depth 2 against 3 | `python -m eval.style_probe`, `eval/style-fixes-2026-12-27.log` |
| Local-model bullet ceiling, ranked | 7 words: 11/19 first pass (0.579), written median 7; 8 words: 11/20 (0.550), median 7; 22 words: 7/15 (0.467), median 13 | `eval/word-ceiling-ranked-2026-12-27.log`; ships at 7, the notes' own median |
| Emphasis, shipped rule (sections on page count, topics on the composite) | 4/12 exact, spearman 0.335 | `python -m notes_after_midterms eval`, `eval/banding-cuts-fixed-2026-12-27.log` |
| Emphasis composite, diagnostic only | 6/12 exact, MAE 0.500, spearman 0.581 | same |
| Emphasis, page count | 8/12 exact (tercile on page ids) | same |
| Requirement gate on | 17/20 lines kept, 3 withheld `no_requirement`, coverage unchanged 0.50 / 0.70 | `NOTES_REQUIRE_GATE=1 python -m notes_after_midterms eval` |
| Minimal pairs accepted, fitted set | 5/22 | `python -m eval.contrastive_probe` |
| Minimal pairs accepted, hold-out family | 1/3 | same |
| Operation swaps accepted | 7/7 | same |
| Definition converses accepted | 1/7 | same |
| Definition swaps accepted | 10/10 (half still true) | same |
| Antonym swaps accepted | 8/9 | same |
| Positive control, sentence as quote | 83/84 (0.988) | same |
| Answerability, false acceptance | 10/10 | `python -m eval.answerability_probe` |
| Answerability, false rejection | 0/10 | same |
| Answerability, relevance | 5/10 | same |
| Answerability, with the gate | false acceptance 1/10, false rejection 1/10 | same |
| Emphasis ladder | page count 5/12, +subheadings 7/12, +examples 11/12, all four 9/12 | `python -m eval.emphasis_compare` |
| Independent label check | 3/3 at section level | `eval/independent_labels_2026-12-26.json` |
| Local model, absent evidence | cited 0/20, refused 20/20 | `bash eval/kaggle_run.sh`; re-measured under the shipped banding in `eval/local-model-under-page-count-banding-2026-12-27.log` |
| Local model, evidence answers | refused 12/20 (base prompt) or 9/20 (restate), 4 or 6 of 40 supported | `eval/prompt-variants-at-shipped-ceiling-2026-12-27.log`; published as a property per DECISIONS.md D60 |
| Local model, answer ranked last in the evidence | refused 13/20, 3 of 7 written lines passed | same, paired group |
| Prompt variant: answer criteria stated | refused 10/20 and 12/20 over the two answerable groups, 5 and 4 supported | `--prompt-variant answer_criteria`, see `eval/prompt-variants-2026-12-27.log` |
| Prompt variant: evidence before the refusal rule | refused 14/20 and 17/20, 3 and 1 supported (worse) | `--prompt-variant refusal_last` |
| Prompt variant: two-step self-check | refuses 15/20 and 18/20 answerable, 6 of 40 supported, 84 calls: worse than base and restate | `--prompt-variant selfcheck`, `eval/selfcheck-variant-2026-12-27.log` |
| Prompt variant: restate the requirement first | refused 9/20 and 10/20, 6 and 5 supported at the shipped ceiling; the section task goes the other way at 8/15 against 11/19 | `--prompt-variant restate`, `eval/prompt-variants-at-shipped-ceiling-2026-12-27.log` |
| Model repair attempt, free rewrite | 1 of 8 first-pass failures repaired by the model, first pass unchanged at 7/15 | `NOTES_REPAIR_ATTEMPT=model`, `eval/repair-modes-2026-12-27.log` (the earlier 0 of 8 was a measurement bug) |
| Model repair attempt, append only | 3 of 8 repaired by the model, first pass unchanged at 7/15 | `NOTES_REPAIR_ATTEMPT=append` |
| Copied share, local writer on 3.1-3.3 | 6 of 13 kept lines are the evidence sentence verbatim; 5 with the append repair | `eval/repair-modes-2026-12-27.log` |
| Second append repair attempt | 3 of 8 repaired by the model, same as one attempt, for 101 model calls against 85 | `NOTES_REPAIR_ATTEMPT=append2`, `eval/repair-retry-and-copied-share-2026-12-27.log` |
| Rendered section states its copied share | `_lines: 6, of which 6 are the cited sentence word for word_` on a locally generated 3.1 | `python -m notes_after_midterms run --section 3.1`, then `head -4 runs/<run>/notes.md` |
| Restate step on the section task | 6 of 14 first pass supported, 6 repaired, 2 withheld, 1 refusal, against base's 7 of 15, 6, 2, 0 | `eval/section-prompt-restate-2026-12-27.log`; the probe preference does not transfer, so the pipeline keeps base |
| Local model, real task | 11/19 first pass (0.579) at the shipped 7-word ceiling, 6 repaired, 2 withheld (1 with a repair path), 6 of 19 copied, writer's own median 7 words | `eval/local-model-shipped-ceiling-2026-12-27.log` | `bash eval/kaggle_run.sh` on a free T4, re-measured under the shipped banding |
| Recorded local-model run | `eval/refusal-probe-2026-12-26.log` | that run's captured output |

## What this scorecard does not say

Every number above is measured on synthetic pages this repository draws. No real
handwriting has been read, no real textbook has been parsed, and the OCR path takes
its characters from a sidecar file. The layout numbers are fitted (0.913) or untuned
but tiny (0.600, 0.731 on 20 and 26 lines). The emphasis numbers rest on twelve
labels. The retrieval numbers rest on four cross-section prompts. The answerability
numbers rest on ten requirements.

None of that makes the numbers wrong. It makes them narrow, and the narrowness is the
honest part of the claim: this is a pipeline that has been measured carefully on small
synthetic material, with every failure it found written down next to the number.
