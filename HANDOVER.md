# Handover: HandWritten_Learning

One page for a reader who has five minutes and will decide whether this is real engineering. The repository is
https://github.com/dp177/HandWritten_Learning. `README.md` is the fuller version and `RESULTS.md` carries every
number with the command that reproduces it.

## What it does

A student uploads a chapter of course notes and states what they need to know for an exam. The system finds the
passages that bear on that requirement, a small local model drafts a revision line from those passages alone, and
a deterministic checker withholds any line it cannot trace to a sentence in the source. The point is not to
write notes; it is to refuse to write notes the notes do not support.

## What it can claim, with the number and where it comes from

- **The checker catches single-word corruptions of a real sentence**: 106 of 106 across six categories on the
  claim probes, every category with a positive control, so a rule that fired on nothing would show
  (`runs/probes-baseline.json`, hash `7889e89aaa52`).
- **The refusal decision is two-way and correct on both halves** of a frozen 80-row set: 40 of 40 requirements
  the notes do not answer refused, 40 of 40 they do answer accepted (`runs/refusal-decisions.jsonl`, hash
  `41b8f13a909d`). A writer that always refused would score 40/0, which is why both halves are one measurement.
- **The checker is what keeps unsupported lines off the page, and the ablation shows it**: the writer alone
  keeps 40 of 40 unsupported lines; refusal alone takes that to 0 of 40; both together keep 31 of 40 answerable
  rows and 0 of 40 unsupported (`runs/ablation-summary.json`). The checker's own cost is a 22% false-rejection
  rate on the answerable half, an upper bound that includes five harness losses (D103).
- **The writer produces kept lines on rows it has never seen**, with the copied share beside every kept count
  because a kept line can be the source sentence rather than a written one. Single pass:
  - tuned 40 rows: kept 31/40 (interval 0.62 to 0.88) with 21 of the 31 copied verbatim;
  - fresh 19 rows: kept 19/19 (0.83 to 1.00) with 13 copied verbatim, on a set used twice, with both sentence
    guards written after seeing its failures, so that number is transformation-aware and not blind (D105);
  - a second fresh 20 rows: 13/20.
- **The shipped repair path closes the gap and is the row a user gets**: the rows the checker withheld are re-asked
  once with its reason, and the frozen set reads 40/40 kept with 4 verbatim copies instead of 16 before the repair
  prompt was rewritten, and the fresh set 20/20 with 0 copies instead of 7 (D119). The kept count is unchanged
  because the quote fallback always rescues the row; the copies column is what moved.

## What it explicitly cannot claim

- **A kept line passed deterministic checks; it is not claimed to be semantically correct.** The checker reads
  structure, not meaning. This is the first line of the README and it is not modesty.
- **The checker has a vocabulary limit, measured three ways.** A blind held-out family caught 33 of 40
  (0.825); light paraphrases were accepted 23 of 24 (0.958); structural rewrites 21 of 21 (1.000). The checker
  is frozen by design review, so the project discloses the limit instead of adding curated vocabulary to beat it
  (D110 to D113).
- **The writer row is a 1.5B on one vCPU: a floor, not the target. The 7B has been run, and what it shows is a prompt problem, not a model one.**
  A 7B Q4 file is 4.68 GB against 2.04 GB of RAM here, so it was measured on a rented CPU (4 vCPU, 32.9 GB) with
  the same harness, prompts and checker. Tuned 40 rows: 31 kept both, the 7B copying 28 against the 1.5B's 21.
  Fresh 19: the 7B kept 15 with all 15 copied, against the 1.5B's 19 with 13 copies. Fresh2 20: both kept 13, the
  7B copied none, and the 1.5B's 13 are not written lines either: 11 of them are its quote cut short at the
  90-token generation limit, which is why the copy column reads 0 for both models on that set (D131). So the kept
  count is level on two sets and lower on the third, and the failure mode is the
  prompt skeleton rather than the model:
  its replies loop on `LINE:`/`QUOTE:` until the token budget runs out, and the parser falls back to the quote.
  The next thing to try is a prompt that survives that looping, not more rows (D128).
- **The prompt-shape finding is measured but not shipped.** On sections 3.1 to 3.3 the shipped prose prompt kept
  0 of 17 rows while a labelled skeleton kept 5, withheld 6 and copied 2. One comparison, three sections, so it
  is recorded and not adopted (D123, D124).

## Three times the loop caught itself

1. **A page that would have printed the same number whatever the checker decided.** The results generator
   printed the fresh set's row count twice, once as "written" and once as "verified". It was rewritten to read
   every figure from a stored run file, and to print a missing input as missing rather than skipping it
   (round 77, `scripts/make_results.py`).
2. **A comparison whose two arms were scored by different rules.** The first prompt-shape comparison had one arm
   scored differently from the other and one arm's prompt malformed, which made the skeleton look better than it
   was. Both arms were fixed and rescored under one rule; the difference held, smaller (D120, D121).
3. **A shipped repair path that produced copies instead of rewrites.** The repair prompt in the orchestrator
   returned the source sentence verbatim: 16 kept lines on 16 rows and almost no writing. The prompt was
   replaced with a labelled two-line skeleton and re-measured, 12 of 16 rewrites instead of 2, before it shipped
   (D117, D119).

## The numbers to check first

| Claim | Number | File |
| --- | --- | --- |
| checker on corrupted claims | 106/106, six categories, positive control each | `runs/probes-baseline.json` |
| refusal decision, both halves | 40/40 refused, 40/40 accepted, 80 rows | `runs/refusal-decisions.jsonl` |
| ablation | unsupported kept: 40/40 writer alone, 3/40 with checker, 0/40 with refusal | `runs/ablation-summary.json` |
| writer, tuned 40 rows | kept 31/40, 21 copied verbatim | `runs/refusal-outcomes-v2.jsonl` |
| writer, fresh 19 rows | kept 19/19, 13 copied verbatim | `runs/writer-fresh.jsonl` |
| writer, fresh 20 rows, single pass | 13/20, then 18/20 with one repair | `runs/answerable-fresh2-single.jsonl` |
| writer, shipped repair path | frozen 40/40 kept, 4 copies by fallback (16 before D119); fresh 20/20, 0 copies | `runs/shipped-repair-chatml-summary.json` |
| blind held-out family | 33/40 caught | `runs/family-blind1-baseline.json` |

`RESULTS.md` lists the command beside each figure, and `scripts/make_results.py` refuses to print a number it
cannot read from a file.

## The one thing only he can supply

**Real notebook pages.** Every fixture in this repository is synthetic: written to look like a page of course
notes, with known answers, so a wrong verdict is checkable. The pipeline has never seen a page a student
actually owns. Two or three real chapters, with the requirements he would actually ask for, would turn the fresh
sets from "written by the same person who wrote the checker" into a real held-out test, and would be the first
evidence that this works on input nobody designed for it. No code change is needed to accept them: the fixture
format is in `fixtures/README.md` and `scripts/make_fixtures.py` shows the shape.

Everything else that is missing is time (more held-out families) or a prompt that a larger model follows, and
both of those are a machine's problem, not his.
