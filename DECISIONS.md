# Decision log

One entry per choice that shaped the build. Each entry names the choice, the
reason, and what was rejected, so any part of this repo can be explained without
reading the code.

---

## D1 · Build the fixtures, not a copy of my notebook

**Date:** 2026-12-13 · **Status:** accepted

**Choice:** every fixture in this repo is authored for the repo: a six-page
textbook unit on linear structures and trees, six synthetic handwritten-style
note pages rendered from a ground-truth transcription, a 20-outcome syllabus,
and hand-written label files.

**Why:** the notebook pages are mine, private, and the free model tier may train
on inputs. A repo that cannot be cloned and run by someone else is not a
portfolio project either. Synthetic pages also give me something a real scan
cannot: the exact transcription, so character error rate is measurable.

**Rejected:** committing redacted scans (still private, and the redaction would
destroy the layout signal the project is about); a hosted demo on real pages
(needs uploads, breaks the privacy rule).

---

## D2 · Local first, cloud gated

**Date:** 2026-12-13 · **Status:** accepted

**Choice:** parsing, embeddings, retrieval, graph, evaluation and storage run
locally. The cloud vision and writer paths exist and are fully implemented, but
they only run when `NOTES_ALLOW_CLOUD=1` and a key is present, and they refuse
material not marked shareable.

**Why:** the honest default has to be the private one. The design's free-tier
terms allow using prompts and outputs to improve products, so the default cannot
be "send the notes and sort it out later".

**Rejected:** making the cloud path the default with a warning (a warning does
not stop an accidental upload); a local-only build with no cloud code (then the
chosen OCR path is a claim, not code).

---

## D3 · Two recognisers behind one interface, and the failure is recorded

**Date:** 2026-12-13 · **Status:** accepted

**Choice:** `ingest/ocr` defines a `Recognizer` interface with two
implementations. `GeminiVisionRecognizer` is the chosen path for shareable
material. `SyntheticSidecarRecognizer` supplies characters for the synthetic
fixtures. Layout (line boxes, indentation, block type) is computed from the
pixels in both cases. Every block records which recogniser produced its
characters, and a recogniser that cannot run records a failure event in the run
trace instead of falling back silently.

**Why:** without a key the cloud path must fail loudly and be visible in the
report. Blocks that mix sources without saying so would make every downstream
number untrustworthy.

**Rejected:** a stub recogniser that returns the ground truth and calls itself
OCR (the extraction numbers would be meaningless); making the synthetic path
invisible so the demo looks better.

---

## D4 · The embedder is pluggable and its identity is printed

**Date:** 2026-12-13 · **Status:** accepted

**Choice:** `embed.py` uses `all-MiniLM-L6-v2` when sentence-transformers is
installed and a deterministic hashed unigram/bigram encoder (same 384
dimensions) otherwise. The encoder name is written next to the index and into
every run report.

**Why:** the retrieval comparison is only meaningful if the same encoder is used
across modes, and a reported recall number must name the encoder that produced
it. A missing torch install should not stop the harness from running.

**Rejected:** silently degrading to a different encoder (unreported number); a
hard dependency on torch for the whole pipeline.

---

## D5 · SQLite and NumPy, no graph database

**Date:** 2026-12-13 · **Status:** accepted

**Choice:** SQLite for records, FTS5 for the keyword arm, one `.npy` matrix for
vectors, and a typed adjacency table for the graph.

**Why:** one textbook is a few thousand spans. Neo4j or a vector service adds an
operational dependency and a failure mode without changing any result I can
measure. The design's rule is that the graph earns its slot by measured lift,
and that is easier to test with 200 lines of Python.

**Rejected:** Neo4j; a managed vector store; LLM-written community summaries as
citable evidence.

---

## D6 · Two page numbers, both stored

**Date:** 2026-12-13 · **Status:** accepted

**Choice:** every span stores `page_index` (0-based physical page) and
`viewer_page` (1-based page the viewer shows), plus the printed label when one
can be read from the page.

**Why:** a citation that opens the wrong page is worse than no citation. Offsets
inside the file and page numbers in a viewer differ, and printed page numbers in
a textbook differ from both.

**Rejected:** storing only the viewer page (breaks programmatic extraction);
storing only the index (breaks the click-through that the whole project is for).

---

## D7 · Two writers: an extractive default and a deliberately bad baseline

**Date:** 2026-12-13 · **Status:** accepted

**Choice:** the default writer is extractive, building each line from an exact
quote in a span. A second `naive` writer exists whose whole job is to produce
plausible lines that drop conditions and change quantities, so the faithfulness
harness has something to catch.

**Why:** a harness that has never failed anything proves nothing. The extractive
writer should score near-perfect and the naive one should not, and both numbers
belong in the report. The extractive path is also the honest fallback for
material that cannot go to an API.

**Rejected:** only shipping the model writer (cannot run without a key, and the
harness would be untested); only shipping the extractive writer (hides the
interesting failure mode).

---

## D8 · Geometry owns structure, the recogniser owns uncertainty

**Date:** 2026-12-13 · **Status:** accepted

**Choice:** line boxes, indentation, marker detection and heading size all come
from the pixels in `layout.py`. A recogniser only fills in characters and reports
when it cannot read a mark. When a recogniser says a block is unreadable, that
verdict wins and the block type becomes `uncertain`.

**Why:** the two sources are good at different things. Geometry cannot tell a
formula from a sentence, and a model cannot be trusted to report its own layout
mistakes consistently. Splitting them means the harness can measure each one
separately, which it does.

**Rejected:** letting the model return the whole page including structure (then
there is nothing to measure and nothing to fall back to); deciding uncertainty
from geometry (a squiggle after the last word is not distinguishable from a wide
word gap).

---

## D9 · The harness ships with a writer designed to fail

**Date:** 2026-12-13 · **Status:** accepted

**Choice:** `NaiveWriter` deliberately drops conditions, changes complexity
bounds and adds "always". The harness also probes the withhold path directly by
citing one span's quote under another span's id. Repairs are counted and reported
separately from first-pass support.

**Why:** a harness that has never failed anything proves nothing, and a repair
that silently replaces a bad line with its quote would make a bad writer look
faithful. The first draft of the report said the naive writer was 16/16 supported,
which was true and misleading, because every failure had been repaired away.

**Rejected:** reporting only the post-repair number (hides the failure); making
the naive writer fail on every line (a straw man proves nothing about the
checker's precision).

---

## D10 · Every retrieval mode sees the same candidate sections

**Date:** 2026-12-13 · **Status:** accepted

**Choice:** dense, hybrid and graph modes all run over the section plus the
sections a confirmed link reaches. Graph mode additionally reserves at most two
of the six slots for neighbour evidence.

**Why:** scoping graph mode to the section alone makes it impossible for the graph
to do its job. Widening the scope for graph mode alone makes the comparison
unfair. With the same scope, the measured difference is purely about whether
graph expansion forces a neighbour into the top-k.

**Rejected:** section-only scope for the baselines (the graph then wins by being
allowed to see more, which is not a result); whole-book scope for generation
(a section's notes should not be built from a chapter it has nothing to do with).

**Measured outcome:** on the fixture, graph expansion adds pages on 16 of 24
prompts and lifts cross-section all-pages recall@6 from 3/4 to 4/4. With only four
cross-section prompts this is a hint, not a result.

---

## D11 · Thresholds fitted on the fixture are reported as an upper bound

**Date:** 2026-12-13 · **Status:** accepted

**Choice:** the marker and size thresholds in `layout.py` were chosen by measuring
the six fixture pages, and the README and every report say so next to the 0.891
block-type agreement figure.

**Why:** the number is measured on the same pages the thresholds came from, so it
is optimistic. Saying so costs one sentence and keeps the number honest. Measuring
it properly needs a second set of pages drawn by different code or by a different
person.

**Rejected:** quietly presenting 0.891 as a general accuracy figure; withholding
the number until it is perfect, which leaves nothing to show.

---

## D12 · The depth model is allowed to lose to a baseline

**Date:** 2026-12-13 · **Status:** accepted

**Choice:** the four-feature depth score is compared against uniform-standard and
page-count-only baselines, and the first run reports 6/12 for the model against
8/12 for page count alone.

**Why:** the design says to report this rather than tune it away. Tuning the
weights until the model beat the baseline on the same twelve labels would produce
a number that means nothing. The diagnosis is recorded instead: several labels
share one section, so the fixture cannot support topic-level depth at all.

**Rejected:** dropping the baseline comparison; adjusting the weights after seeing
the labels.

---

## D13 · Depth is measured per topic, and banded by the notes' own distribution

**Date:** 2026-12-13 · **Status:** accepted

**Choice:** a written heading opens a section node; a subheading opens a child
topic node that owns the blocks under it until the next heading or subheading.
Both levels carry the same four features (page equivalents, subheading depth,
worked examples, free-standing commentary), each feature is normalised inside its
own level, and bands come from the terciles of the earlier nodes themselves
rather than from fixed cut points.

**Why:** twelve labelled topics sit on three sections, and the labels disagree
inside a section, so a section-level predictor cannot exceed 8 of 12 on those
labels whatever its weights are. That is a ceiling in the measurement, not a
tuning failure: reweighting inside it would have produced a number that could not
move. Terciles replace the fixed 0.34/0.67 cuts because the design's own rule is
relative, "spend space the way my earlier notes did"; a constant cut point
encodes an assumption about how much writing counts as deep that one course
cannot support.

**Rejected:** keeping section granularity and tuning the weights (cannot pass the
ceiling); fitting the thresholds to the twelve labels (a number chosen by its own
score is not a measurement); segmenting on the recogniser's block types alone
(the types are wrong on 5 of 46 lines, so a single mis-promoted heading would
open a phantom section and swallow the rest of the page).

**Consequence to watch:** structure now comes from position in the page flow
rather than from one block type. A formula line the recogniser types as a
subheading therefore becomes a topic node of its own; it is visible in the run
report, and it is the reason layout robustness is the next item rather than a
later one.

**How it is scored:** the same twelve labels are scored at both granularities
with the same banding rule, next to baselines that share the rule and differ only
in their inputs, plus a sensitivity table over the rule itself. A rule picked
because it scored well would not be a measurement, so the rule is reported with
its variants rather than chosen by its number.

---

## D14 · Freeze the emphasis scale, publish the score beside the band

**Date:** 2026-12-13 · **Status:** accepted

**Choice:** the normalisation ranges per level and the two tercile cut points are
computed once from the earlier notes at ingest, stored in their own table, and
applied to anything scored afterwards. Every node also carries its continuous
composite and its percentile in that frozen reference, next to its band. The
component is described as a structural-emphasis estimator, not a depth predictor.

**Why:** recomputing the cut points per run makes a topic's band depend on which
unrelated topics happened to be in the same run: add a long topic elsewhere and an
existing band can move without its content changing. That is a defect in a number
that gets published, and it showed up in review before it showed up in use.
Publishing the continuous score matters because three bands are three cuts through
a noisy ordering; with twelve labels the ordering is the part with signal, and a
band agreement rate hides it.

**Rejected:** keeping per-run terciles and documenting the instability (a
documented defect is still a defect); switching to fixed cut points at 0.34/0.67
(that is the assumption the distribution rule exists to avoid); reporting bands
alone because the README already has a caveat.

**Also rejected, on the name:** continuing to call this "depth" in the docs while
the features count space and the labels partly measure meaning. The gap is now
stated once, plainly, in the README, and the module docstring says the same thing.

---

## D15 · Measure layout on pages this repository did not draw

**Date:** 2026-12-13 · **Status:** accepted

**Choice:** a second page set, drawn by `scripts/make_heldout_pages.py`, which
shares no drawing code and no constants with the fixture generator: upright sans
glyphs instead of an italic serif hand, leading of 1.42 body sizes instead of a
fixed 52 px rhythm, five marker styles instead of one dash, a 24 px indent unit
instead of 34, one unruled page and one page with a margin-note column, a
1100 x 1500 page, heavier speckle and a wider rotation range. Line detection and
block typing are measured on it and reported next to the fixture numbers.

**Why:** the 46/46 and 0.891 in the README are measured on the pages the marker
and size thresholds were fitted to, which the README already calls an upper
bound. An upper bound is not a robustness claim, and the only way to know whether
the layout code generalises is to run it on pages drawn under different
assumptions. Re-drawing pages with the same generator under new constants would
have measured the constants, not the code.

**Rejected:** waiting for real notebook pages (they are the right eventual test,
but they need his clearance and they are not available tonight); varying only the
rotation and noise on the existing renderer (that tests one axis and calls it
robustness); tuning the thresholds on the new pages and reporting the tuned
number (that converts a held-out set into a training set).

**First measurement:** line detection precision 1.00, recall 0.879 (29/33);
block-type agreement 0.345 (10/29), against 46/46 and 0.891 on the fixture pages.
Both of the two biggest causes are defects in the classifier rather than genuine
handwriting difficulty: the bullet rule compared marker height to the line's
stroke height instead of its band height, so any marker as tall as half the
x-height (a dot, an asterisk) was read as a written token; and a formula with
letters in it was never a symbol line, because the symbol test asked for the
absence of letters instead of a low share of them.

---

## D16 · Measure size by the glyph height a line's characters agree on

**Date:** 2026-12-13 · **Status:** accepted

**Choice:** a line's size is the most common height of its glyph groups, not the
median count of ink rows in a column. The band is split into glyphs wherever a
column carries no ink, each glyph's own top-to-bottom height is measured, and the
most frequent of those heights (within one pixel) is the line's size. The winning
height, how many glyphs voted for it and how tight the vote was are all recorded,
and a line whose vote is too thin is marked unmeasured and falls back to the old
stroke height.

**Why:** median ink rows counts rows of ink, which follows the letters in the line
as much as the font. A body line full of tall letters read as a heading, and a
subheading whose words have no ascenders ("cost") read as smaller than the body
text around it. Most letters in a line are x-height, so the most common glyph
height is the x-height, which scales with the font and barely moves when a few
tall letters appear. Measured on both page sets: the fitted pages go from 41/46 to
42/46 and the second renderer's pages from 21/29 to 27/33.

**Rejected:** cap height from ascenders only (unusable on a line with none);
baseline-to-cap distance over a line group (smooths away the size difference a
heading is supposed to show); switching to fixed absolute thresholds per point
size (handwriting has no point size, and the page scale varies).

**Also changed with it:** a formula is now recognised before the size bands, by
the share of letters among its non-space characters, because brackets and capitals
make a formula's glyph heights tall enough to read as a heading.

---

## D17 · Split a margin column before row banding

**Date:** 2026-12-13 · **Status:** accepted

**Choice:** before row banding, look for a tall empty strip that leaves a narrow
column at one side of the written area, and segment that column separately. A line
detected in it is typed `margin`. The strip has to be at least 30 px wide, empty
apart from speckle, and leave a side column between 5% and 35% of the written
width, so a word space or a paragraph break cannot be mistaken for a column
boundary.

**Why:** a margin note and the body line beside it sit on the same rows, so row
banding can only ever see one of them. On the page with a margin column, recall was
7 of 11 lines and the notes were silently lost. Measured after the change: 33 of 33
lines on the second page set, and the three margin notes are typed correctly.

**Rejected:** treating the margin as a second document (it is the same page and the
same writer); a fixed right-margin fraction of the page width (the margin moves
with the writing, not with the paper); ignoring margin notes as decoration (they
carry content: "asked in tut", "check p.41").

---

## D18 · The review screen is one page of plain JavaScript, not a React app

**Date:** 2026-12-13 · **Status:** accepted

**Choice:** the review screen is a single HTML file with inline JavaScript, served
by the existing FastAPI service at `/review/<run_id>`, with two JSON endpoints
behind it: one to read a run's lines and one to record a verdict or an edit. No
build step, no framework, no bundler.

**Why:** the screen has one job and about a hundred lines of interaction: show a
line, show the sentence it came from and its page, let the person edit it or mark
it wrong, keep the citation attached. A React app would add a toolchain, a build
artefact and a second way for the demo to fail on a machine that has Python and
nothing else, and it would buy nothing the page does not already do. The earlier
plan named React before the screen's job was this small.

**Rejected:** a React app with Vite (build step and node_modules for one page);
server-rendered HTML with form posts (a full page reload per line, which loses the
selected line and makes correcting five lines feel like five page loads).

**What the screen deliberately does not do:** it cannot edit a quote, change a
page, delete a line, add a line, or accept an upload. A review records a verdict
and, at most, a replacement for the generated line; the claim id, the span id and
the quote are read from the stored claim and never from the request, so an edit
cannot detach a line from its source.

---

## D19 · A third page set, measured once and not tuned against

**Date:** 2026-12-13 · **Status:** accepted

**Choice:** `scripts/make_third_pages.py` draws three more pages from a third
renderer: condensed sans glyphs, leading of 1.6 body sizes, the markers "o", "(a)"
and "=>", a 1200 x 1600 page, no ruled lines, no margin rule, and one underlined
heading so the underline detector has something to find. The set is measured once
and its number published as it comes out.

**Why:** the second set has been used for two rounds of fixes, so its number is a
regression number, not a hold-out. A layout number that has only ever been measured
on pages the rules were adjusted against says nothing about the next page.

**Result, first and only measurement:** line detection 20/20, block typing 12/20
(0.600), against 42/46 on the fitted pages and 27/33 on the second set.

**What the misses are, before any fix:** the marker vocabulary. Every line on the
second page is typed as an example because "(a) " is a wide marker and the
example-versus-numbered rule is a width cut fitted to "ex)" against "1)". The
"=>" example markers are typed as bullets because they are narrow. A symbol line
that begins with a single letter and a space is typed as a bullet because the gap
after the letter looks like a marker. None of that is handwriting difficulty; it
is a rule that learned three marker shapes and met three others.

**Rejected:** tuning the marker rules on this set tonight (it would produce a
better number and a worse measurement); withholding the number until it looked
better (the whole point of a third set is that its number is not negotiable).

**Next step it implies:** marker identity has to come from something other than
width — a marker that is a written token rather than a glyph, read from the shape
of its ink and its position relative to the text baseline, not from how wide it
happens to be.

---

## D20 · Marker identity waits for a gap model, not another threshold

**Date:** 2026-12-14 · **Status:** accepted

**Choice:** leave the marker rules as they are and record the two failed attempts
rather than ship either. The next attempt at marker identity starts with a page
level gap model: the median word gap measured on the page, a marker gap required
to be wider than it, and the marker strip required to be ink-dense relative to its
width.

**Why:** both shape-based attempts lowered every page set (fitted 42/46 to 40/46,
second 27/33 to 24/33, third 12/20 to 8/20). The diagnosis is not the shape test:
it is that the code decides whether a marker exists at all from the first gap of
five pixels, which is below a word space on these pages, so the decision is made on
noise before shape is ever consulted. Adding shape tests on top of a noisy
"is there a marker" question cannot work.

**Rejected:** shipping the version that helped one page set and hurt the others
(there was no such version); reading the marker's kind from the recognised text
(the recogniser's text already has the marker stripped, so that is circular).

---

## D21 · One demo route and a container, synthetic fixtures only

**Date:** 2026-12-14 · **Status:** accepted

**Choice:** `GET /demo` ingests the fixtures if the database is empty, writes
section 3.1 and redirects to that run's review screen. A `Dockerfile` ships the
fixtures and runs the service on `$PORT`. The container sets
`NOTES_ALLOW_CLOUD=0` and the service still accepts no uploads.

**Why:** the challenge needs a demo that a stranger can open in one click, and the
review screen is the part worth showing. One route that ends on the screen is
worth more than a page of instructions, and a container is the smallest thing that
runs the same way on whatever host he chooses.

**Rejected:** a separate demo script (a second entry point to keep working); a
hosted demo on his notebook pages (needs clearance, and uploads break the privacy
rule the project is built on); turning the cloud path on for a nicer demo (the free
tier may train on inputs, which is the reason the default is local).

**What a deploy still needs:** his choice of host and, if the host needs an
account, his account. Nothing is signed up for on his behalf.

---

## D22 · Freeze the layout classifier and surface its uncertainty instead

**Date:** 2026-12-14 · **Status:** accepted

**Choice:** no fifth attempt at marker classification. The four attempts are in
NOTES with their numbers, and the classifier stays as it is. What changes is that
the uncertainty travels: every line in the review screen shows its block type and,
when it is not trusted, says so, and the screen tells the reviewer that keeping a
citation does not mean the sentence they write is supported by it.

**Why:** four attempts, each principled and each measured, lowered at least one
page set (shape tests 41/46 and 24/33, joint scoring 41/46 and 26/33, component
counting 41/46 and 26/33). That is the signature of trading renderer-specific
errors, not of improving generalisation, and the demo needs a demo more than it
needs a fifth classifier. The remaining risk is not a wrong number in the README,
which is stated; it is a person trusting a block type that was guessed.

**Rejected:** one more classifier attempt (no evidence it would generalise); hiding
the uncertainty so the screen looks cleaner (the screen exists to let a person
disagree with the machine).

**Open, and recorded rather than fixed:** the confidence of the layout line does
not reach the claim, because a draft block does not carry it, so today the flag
fires only on block types that are themselves "uncertain". Carrying the note
block's confidence through to the claim is the follow-up.

## D23 · Host the demo on Vercel, with state in /tmp and the cloud path off

**Date:** 2026-12-14 · **Status:** accepted

**Choice:** the demo runs as one Vercel Python function (`api/index.py`) on the
user's existing account, reached through a rewrite so `/`, `/demo` and `/review/*`
keep the paths the local container serves. State moves to `/tmp`: `NOTES_VAR_DIR`
and `NOTES_RUNS_DIR` override the database, index and run directories, defaulting
to the repo as before. The hosted deploy serves the synthetic fixtures only, keeps
`NOTES_ALLOW_CLOUD=0`, and accepts no uploads.

**Why:** the demo has to be openable by a stranger with one link, and the account
already exists. The function's own directory is read-only, so a hosted instance
cannot keep a database beside the code; rebuilding fixtures and one run on a cold
start costs about two seconds and removes any writable-state assumption. Deploying
the Docker image would need a container host, which is a new account for no gain.

**Rejected:** a new hosting account (the user has one; a second one is another
thing for him to own); committing a prebuilt database (it would go stale against
the code, which is the exact failure that produced a wrong emphasis number in the
README); a hosted upload path (someone else's notebook pages would land on a
machine we do not control).

**Open:** the hosted database is per-instance, so review marks left on a preview
deployment do not persist across cold starts. That is acceptable for a demo whose
point is the screen, and it is stated in the README rather than hidden.

## D24 · Measure the component marker rule on a fourth renderer, and do not adopt it

**Date:** 2026-12-14 · **Status:** accepted (rule rejected)

**Choice:** the marker's ink is now measured as connected components
(`components.py`): component count, tallest component, widest component, ink.
The decision that uses it (`classify(..., use_components=True)`) is behind a flag
that stays off. A fourth page set, drawn by a fourth renderer that no earlier fix
had seen (`scripts/make_fourth_pages.py`), is measured once and reported as it
comes out: line detection precision 0.87, recall 1.00 (26 of 26 labelled lines
found plus the page number on each page), block typing 19/26.

**Why:** the third set's failures said the marker's identity should come from the
shape of its ink rather than from the width of its bounding box, and a component
is a different measurement from a box, so it was worth one honest test. It failed
that test: 25/33 on the second set against 27/33, 7/20 on the third against
12/20, 19/26 on the fourth against 19/26. The diagnosis is the useful part. The
bullet glyphs in these sets are letters (`o`, `x`), so a letter-shaped bullet
stands 0.57 to 0.62 of the line box tall, while a written token stands 0.85 to
1.0. Any threshold low enough to call a full stop a bullet also calls every `o`
a written token. Counting blobs answers a question these pages do not ask.

**Rejected:** moving the threshold to 0.70, which would separate the two ranges
on the data in hand. That number would be fitted on the third and fourth sets,
and the fourth set's whole value is that nothing has been fitted to it. Fitting
it would buy a better-looking table and destroy the only unbiased layout number
this project has.

**Open, recorded rather than fixed:** the honest next measurement is real pages,
not a fifth synthetic set. A component rule fitted on a fifth set I draw myself
would be the sixth attempt at the same question with the same blind spot: I would
be choosing the generator and the labels.

## D25 · Drop a page number that sits alone at the page edge, then freeze the layout path

**Date:** 2026-12-14 · **Status:** accepted

**Choice:** `segment` now drops a line that is the first or last on the page when
four things hold at once: it is narrower than a quarter of the page, it stands off
its neighbour by more than twice the page's median line gap, its box is under 0.8
of the page's median line height, and it is at an edge of the text block. That is a
page number or a running head, not a line of notes. Everything else is untouched:
no marker rule, no size rule, no classifier change.

**Why:** the fourth page set exposed a real defect, not a tuning opportunity. One
line per page was being reported as a line of notes when it was the page number in
the corner, so line-detection precision on that set read 0.867 when the detector
had in fact found every line of writing. The fix is a defect repair: the
conditions are properties of a page number on any page, and none of them is a
threshold fitted to a page set's marker vocabulary.

**Measured after the change:** fourth set precision 1.000 (was 0.867), recall
1.000, 26/26 lines found and nothing extra; second and third sets unchanged at
1.000/1.000; the fitted pages unchanged at 46/46 and 42/46 block typing; block
typing on the fourth set unchanged at 19/26, which is the point, because this
change was never supposed to touch a block type.

**What this costs, stated plainly:** the fourth set's line-detection number is no
longer an unbiased measurement, because the defect it found is now fixed. Its
block typing at 19/26 was not affected by the fix and remains the one number here
that no fix was ever tuned against. Anything published from now on has to say which
of the two it is quoting.

**Frozen from here:** the layout path is finished. No sixth marker rule, no new
signals, no further work on this decision, whatever a future page set shows. The
remaining honest measurement is real handwriting, which needs his pages and his
clearance. A defect report from a real page is still a defect report and will be
handled as one; a better score on a synthetic set is not a reason to reopen it.

## D26 · Cover every outcome before covering one twice, and report coverage two ways

**Date:** 2026-12-14 · **Status:** accepted

**Choice:** sentence selection is now outcome first. Every required outcome that
any retrieved sentence speaks to gets one sentence before any outcome gets a
second, and the leftover budget goes to the best remaining sentences, which used
to be the whole rule. Separately, `eval_coverage` now reports two counts: the
original word proxy, exam verb included, unchanged, and a content proxy that drops
the exam verb and folds plurals.

**Why:** the notes for section 3.1 said "A binary tree with n nodes has height at
least floor(log2 n) and at most n minus one" and the traversal sentence, and still
scored 0 on the outcome "Describe the three traversals and the cost of each",
because the note does not contain the words "describe" or "three". The evidence
was retrieved and the sentence was available; the selector spent its budget on the
outcome with the highest overlap. Covering each outcome once is a real improvement
in what the notes contain. The proxy defect is separate, and it is published
rather than fixed by rewriting the old number.

**Measured, same harness, both metrics, old writer then new:**

| | original word proxy | content proxy |
| --- | --- | --- |
| score-first selection (before) | 4/10 | 6/10 |
| outcome-first selection (after) | 5/10 | 7/10 |

Faithfulness after the change: 17/17 extractive claims supported on first pass (it
was 16/16 before, with one more claim now), 17/17 after repair for the naive writer.
The citation guarantee is unchanged: every line still carries an exact quote and
the same verifier.

**Rejected:** replacing the old number with the new one (that would hide a metric
change inside a product change, and the README would stop being comparable with
every earlier version of itself); leaving the selector alone because the proxy
scored it low (the traversal sentence was there and was not used, which is a real
miss).

**Open:** the content proxy still scores 3 of 10 as uncovered, and the next honest
question is whether those are budget misses (a section with five outcomes and a
five-line budget), retrieval misses, or wording again. That is next cycle's
diagnosis, not this one's.

## D27 · Score coverage against frozen atomic requirements, not whole outcomes

**Date:** 2026-12-14 · **Status:** accepted

**Choice:** coverage is now also measured against 24 atomic requirements covering
the ten second-half outcomes (`fixtures/syllabus/requirements.json`), with each
requirement satisfied only by a single cited line. Reported alongside the two
keyword proxies, which stay as they are.

**Why:** the whole-outcome proxy turns "Describe the three traversals and the cost
of each" into a single 0 or 1, and it does so on words the note need not contain.
The atomic version says what is actually missing. First result: 23 of 24
requirements satisfied and 9 of 10 outcomes fully covered, with the one miss being
"a rotation named or described" in section 3.2. That is a real gap and it has a
cause: 3.2 carries five outcomes and the standard band allows five lines, so there
is exactly enough budget to touch each outcome once and no room to say anything
twice.

**Measured:** 23/24 requirements (0.958), 9/10 outcomes fully covered. Before this
measure existed there was no way to tell a notes gap from a wording artifact; the
first run under it separated the two, and the only remaining gap is a budget
question rather than a matching question.

**Corrections made to the requirements, recorded rather than hidden:** two word
groups were wrong in a way that had nothing to do with the notes. "o(n)" can never
match, because tokenisation splits it into "o" and "n", and "balance" does not
match the word "balanced". The first score was 21/24 with those two failing; the
corrections are listed in the fixture's own metadata with the date, and both scores
are in NOTES. This is the one place a label was touched after seeing a score, and
it was a matcher defect, not a threshold.

**Rejected:** replacing the keyword proxies with this number (they measure
different things, and the old one is the only coverage number comparable with
earlier versions of the README); editing a requirement because the notes missed it
(that would be fitting the ruler to the object).

**Open:** the requirements are hand labels by the person who built the pipeline,
so this is a better denominator, not an independent judgement. The budget question
(should the line budget scale with the number of outcomes a section carries?) is
next cycle's work, measured the same way.

## D28 · Greedy set cover is a budget diagnostic, not a selector

**Date:** 2026-12-14 · **Status:** accepted (set cover rejected as the selector)

**Choice:** the writer keeps outcome-first selection. Greedy set cover over the
frozen requirements is computed on every run and recorded in the run trace as a
measurement: how many lines a cover would need, against the band's budget and the
band-plus-a-fifth ceiling. It does not choose the lines.

**Why:** set cover was tried as the selector first, exactly as the previous
decision proposed. It did not improve anything and it made the notes worse in
words. Two runs: covering requirements and stopping there gave 22/24 requirements,
9/10 outcomes and 3/10 on the original keyword proxy; covering and then filling to
the band budget gave 23/24, 9/10 and 4/10, with a different single miss (the worst
case lookup instead of rotations). Both were worse than the outcome-first rule's
5/10 and 7/10 on the keyword proxies, and the requirement count did not move. The
cause is visible in the output: the requirement matcher is coarse, so greedy cover
prefers a cheap sentence that happens to contain the right nouns over the sentence
that explains the thing. Section 3.2 lost the search-cost line to "Its height is at
most twice log2 of n plus one", and section 3.3 picked up an unrelated array line
from section 2.1 as fill.

**The finding that matters more than the rejection:** the budget was not the wall.
A greedy cover needs 4 lines for section 3.2, 3 for 3.3 and 3 for 3.1, against a
band budget of 5. The cover fits with room to spare in every section, so the
previous cycle's conclusion ("3.2 carries five outcomes and five lines, so there is
no room for rotations") was wrong, and the trace now says so on every run. The
remaining miss is selection quality, not line count, and the ceiling added to the
planner is therefore never reached; it stays because it is the honest bound, not
because anything uses it.

**Rejected:** keeping set cover as the selector with a better matcher (that is a
new matcher and a new evaluation at once, and the requirement labels would have to
be re-frozen); removing the ceiling now that it is unused (it documents the bound
the budget question was about).

**Open:** selection quality is now the measured problem. The next question is what
makes the outcome-first rule pick a weaker sentence for an outcome, and whether the
sentence scoring can use the requirement groups as evidence of fit rather than as a
greedy objective.

## D29 · An edited line is re-verified, and loses its badge if the quote cannot support it

**Date:** 2026-12-14 · **Status:** accepted

**Choice:** saving an edit now re-runs the verifier on the edited text against the
same quote, and the result is stored beside the edit (`recheck_verdict`,
`recheck_reason`, `recheck_at`). The review payload carries it, and the badge is
decided by it: an edited line shows "supported, re-checked" only when the verifier
passes the new text, and "edited, not re-verified" when it does not, whatever the
person pressed. The screen also separates "verifier on the generated line" from
"verifier on the edited line", and says when a person kept a line the machine did
not check.

**Why:** this is the one claim the project rests on. The screen said, honestly,
that keeping a citation is not support, but the code kept showing a supported badge
next to words the quote had never been checked against. A disclaimer under a green
badge is a contradiction, and the badge wins in a reader's eye. A person's own
judgement is still recorded, but it is labelled as their call rather than as a
verified claim.

**Measured:** the faithfulness harness is unchanged (17/17 extractive first pass,
17/17 after repair) because it measures generation, not review. The review tests now
cover both directions: an edit that the quote cannot support ends as `unverified`
with basis `recheck_failed`, and an edit that is the quote itself ends as
`supported` with basis `recheck`. Suite 64 passing.

**Rejected:** dropping the edit when it fails the re-check (the person's words and
the reason they wrote them are the record, and deleting them is the one thing a
review screen must not do); showing the person's verdict as supported because they
pressed the button (that is the bug, not the fix).

**Open:** the re-check runs the same verifier that generated the line, so it inherits
its blind spots; a quote that supports the edited line to that checker is not a
promise that it supports it to a reader. The next honest step for this path is a
second, differently-written check, not a stronger badge.

## D30 · The hosted demo is stateless, and a mark is written to the browser first

**Date:** 2026-12-14 · **Status:** accepted

**Choice:** the review screen writes a mark to this browser's local storage first
and to the server second. It renders from the server's lines merged with the
browser's marks, counts from the merged set, and if the run is not on the instance
that answers, it rebuilds it (`/demo`) instead of showing a dead screen. The hosted
copy says, on the screen itself, that it keeps nothing on the server. The local
copy is unchanged: marks go to the database and the browser copy is just a
convenience.

**Why:** the hosted function keeps its SQLite database in `/tmp`, which is per
instance, so two requests can land on different instances. I hit it while verifying
the re-check: a run created on one instance 404'd its own data from another, and a
save appeared to do nothing. That is a demo-level bug in the one interaction the
whole project is about. A free Vercel Blob store already exists on his account, but
it is public and belongs to another project, and a marketplace database would mean a
third-party account; neither is worth it for a demo whose data is synthetic and
rebuildable in two seconds.

**Measured:** after the change, an edit that the quote cannot support still shows
"edited, not re-verified" and an edit that is the quote shows "supported,
re-checked", both verified on the live URL, and a stale run id now rebuilds instead
of 404ing. Suite 64 passing.

**Rejected:** provisioning a paid or third-party store for a demo (cost and an
account for state that is regenerable); keeping the server as the only home for a
mark (that is the 404); hiding the instance problem behind a spinner (the person
deserves to know their mark is only in their browser).

**Open:** the real workflow needs a real store, because uploaded pages and their
notes are not regenerable. That arrives with the upload step, not before it.

## D31 · The printable sheet comes before the upload, and it names what it does not touch

**Date:** 2026-12-14 · **Status:** accepted

**Choice:** `GET /review/{run_id}/print.pdf` renders an A4 sheet from the same
claims the review screen shows: a title block stating the depth and which textbook
pages the lines came from, subsection headings taken from each line's own heading
path, one bullet per line with a page reference after it, a block naming the
syllabus outcomes this section does not touch at all, and a footer that says the
page number is where a sentence came from rather than proof that it supports the
line.

**Why:** the workflow is phone photo in, printed notes out, and a student who
photographs ten pages and gets six bullets on a nearly empty sheet has been given a
toy. The printed page is the product, so it gets designed before the upload path is
built, not after. Two things make it worth printing rather than screenshotting: it
is grouped the way notes are (subsections, bullets, page references in the margin of
each line) and it says what it does not cover. A sheet that hides its gaps is worse
than no sheet.

**Measured:** the sheet renders from a real run and carries every claim; tests check
the PDF opens, that the "does not touch" block is present, that the footer's warning
is present, and that a line's text appears in the extracted page text. Suite 66
passing. The outcome-touch test is deliberately weak and says so: one content word
counts, because a stricter rule listed outcomes whose subject plainly appears.

**Rejected:** printing only the lines and leaving the gaps to the screen (the paper
travels, the screen does not); including the source quotes in the printed sheet
(that is the audit trail, and it is on the screen); a title page or a cover (one
section, one sheet).

**Open, and the reason the upload is next:** a single section is a thin sheet. What a
student prints is a unit, so the next step is several sections in one document with
one table of contents, and that is exactly where the upload workflow and a real
store become necessary.

## D32 · A borrowed heading is printed with the section it came from

**Date:** 2026-12-14 · **Status:** accepted

**Choice:** a line whose span belongs to a different section than the one being
printed keeps its place in the sheet, and its heading is printed with the section it
came from: "2.3.1 Base case and recursive case (from section 2.3)". Lines whose span
belongs to the printed section are unchanged.

**Why:** the line is a deliberate bridge to an earlier section, which is a feature of
this system rather than an accident, so dropping it would hide real behaviour and
would make the printed sheet disagree with the screen. But printing a 2.3 heading
inside 3.1 with no note reads as a mistake on paper, and a student would notice in
the first second. Labelling it costs five words and keeps both truths: the line is
borrowed, and here is where from.

**Measured:** the printed sheet now shows "2.3.1 Base case and recursive case (from
section 2.3)" under the 3.1 lines; a test builds a two-claim sheet and asserts both
the local heading and the labelled borrowed heading appear in the extracted text.
Suite 67 passing.

**Rejected:** dropping foreign lines from the print (it would hide the callback and
disagree with the review screen); printing the foreign heading as if it were local
(the defect being fixed); moving borrowed lines into a separate appendix (they are
part of the section's argument and belong where they are used).

**Open:** nothing on this path. The next piece is the upload workflow on the
no-store design: one request in, one PDF out, nothing kept.

## D33 · Upload is one JSON request, processed in a temporary directory, and refuses a page it cannot read

**Date:** 2026-12-14 · **Status:** accepted

**Choice:** `POST /upload` takes JSON — a section id and a list of pages, each with
a base64 image and its text — writes them only to a temporary directory created for
that request, runs the same pipeline against it, renders the printable sheet, and
deletes the directory before responding (`cache-control: no-store`). A page with no
text is refused with a 422 that says why. No multipart dependency, no store, no
upload page in the UI yet.

**Why:** the owner chose the no-store design, so the request is the whole lifetime of
a page. JSON rather than multipart keeps a new dependency out of the deployment for
one endpoint, and base64 in a body is easy to produce from a browser without a form.
The refusal is the honest part: this build has no handwriting recogniser of its own,
the cloud vision path is off by his instruction, so a photographed page cannot become
text here. Guessing at a photo would be the worst possible failure in a tool whose
whole claim is provenance.

**Measured:** a six-page upload returns a rendered sheet (2,488 bytes) with the same
lines, page references and borrowed-heading label as the fixture demo, and the test
asserts the request's temporary directory is gone afterwards by comparing the
`/tmp/notes-upload-*` set before and after. Suite 69 passing.

**Rejected:** multipart (a new runtime dependency for one endpoint); accepting an
image with no text and returning layout-only notes (a sheet with headings and no
sentences is not notes, and the student would think the tool had failed); writing the
upload to the repo or to a store (the owner's choice, and the reason the request is
the whole lifetime).

**Open, and the real blocker for "phone photo in":** text. Two honest routes, both
needing his decision: turn the cloud vision path on for material he clears, with a
key; or run a local recogniser, which is a research project, not a cycle. Until one
of those exists the upload path works for pages that arrive with their text, which is
exactly what a browser-side OCR or a phone's own text extraction could supply.

## D34 · The upload page, and a cloud flag that exists but is off

**Date:** 2026-12-14 · **Status:** accepted

**Choice:** `/upload` serves a browser page: pick page photos, pick one text file per
page, choose a section, get a PDF. It disables the button and explains, per missing
page, why a page needs its text ("this build reads layout from a photo but not
handwriting: the cloud vision path is off and there is no local recogniser, so each
page needs its text alongside it"). The upload contract gained an explicit `ocr`
field, defaulting to `local`; `cloud` is refused with a 409 when no key is configured
or the cloud path is off, and an unknown value is a 400. Nothing in the page mentions
the cloud path.

**Why:** route 0 keeps the privacy line intact and makes the workflow real now, and
the refusal has to teach rather than bark: a student who gets a 422 learns nothing,
one who reads "we cannot read your handwriting here, and here is why" learns what the
tool is. The flag exists so that turning the cloud path on later is a switch rather
than a rewrite, and it is refused by default so no deployment can drift into sending
pages off the machine because a request asked nicely.

**Measured:** 72 tests passing. New coverage: the page renders and carries its
explanation and its "nothing you upload is stored" line; `ocr: "cloud"` with no key
returns 409 naming the reason; an unknown mode returns 400. The existing test still
proves the request's temporary directory is deleted.

**Rejected:** enabling the cloud path behind an environment variable alone (a request
could then turn it on; the owner's clearance is about his pages, not a flag); hiding
the flag entirely (route 1 would then be a rewrite); showing the option greyed out in
the UI (it would advertise a path he has not agreed to).

**Open:** nothing in the UI points at the cloud path, and nothing will until he says
yes out loud. Route 2, a local recogniser, stays off the table until real pages exist.

## D35 · The upload writes a unit, not a section

**Date:** 2026-12-14 · **Status:** accepted

**Choice:** the upload request takes a list of sections (the page still accepts one),
ingests the pages once, runs each section, and returns a single PDF with a contents
page, one page per section, and the "does not touch" block at the end of each. The
upload page now labels the text files as required and explains why, and offers a
picker of the textbook's sections from a new `GET /sections` endpoint instead of a
free-text box.

**Why:** a section is a third of a page; a unit is what a student prints, and a stack
of single-section sheets is not a document. Two details from the owner's read of the
page mattered as much as the feature: a field labelled "optional" that the tool
requires is a trap, and a free-text section box with no hint tells a stranger nothing.

**Measured:** a three-section upload from six pages returns a four-page PDF (contents
plus three sections, 5,589 bytes) whose extracted text carries the contents line, each
section's heading, its lines with page references, the borrowed-heading label and the
"does not touch" block. 74 tests passing, including the contents and the page count,
the sections endpoint, and the required label on the page.

**Rejected:** one PDF per section (a download per section is worse than one document);
concatenating single-section sheets (no contents, repeated footers); a section picker
built from the upload's own text files (the textbook is the source of truth for which
sections exist, and the upload may cover only some of them).

**Open:** page numbers on the sheet ("page 2 of 4") are not printed yet; the contents
line names sections but not pages. That is the next small piece, and it is what makes
a printed unit navigable.

## D36 · Subsections print in number order, borrowed lines last, and the unit is navigable

**Date:** 2026-12-14 · **Status:** accepted

**Choice:** within a printed section, subsections are ordered by their own number
("3.2.2" before "3.2.3") rather than by the order the selector produced them.
Borrowed headings are never re-ordered by their own number, because that would put
"2.3.1" in front of "3.1.1"; they keep their order and follow the section's own
subsections. The unit is rendered twice: the first pass finds where each section
starts and how many pages there are, the second prints the contents entries with
page numbers and a "page n of m" footer on every page.

**Why:** the owner read the sheet and found 3.2 printing 3.2.1, 3.2.3, 3.2.2,
3.2.4. On the page that is meant to be the product, that reads as unreliable, and
the cause was selection order leaking into print order. Page numbers are the other
half of the same problem: a printed unit you cannot navigate is half a document.

**Measured:** the three-section unit now prints 3.2.1, 3.2.2, 3.2.3, 3.2.4 in order,
the borrowed 2.3.1 line last, contents entries reading "page 2 / page 3 / page 4",
and a footer "page 1 of 4". 76 tests passing, including the order assertion, the
borrowed-last assertion, the contents page number and the footer.

**Rejected:** sorting every heading by number including borrowed ones (it moved a
2.3 heading above 3.1.1, which is worse than the original bug); dropping borrowed
lines to make the ordering simple (they are part of the section's argument).

**Open:** the sheet still prints no page number on the lines themselves, only the
source page reference, which is a different thing and correctly different.

## D37 · The sample unit is made by the running pipeline, not shipped as a file

**Date:** 2026-12-14 · **Status:** accepted

**Choice:** `GET /sample` runs the repository's own fixture pages through the same
ingest, selection and render path that `/upload` uses, and returns the PDF it just
made, inline and `no-store`, with its temporary directory deleted before the
response. No PDF is committed to the repository for this.

**Why:** the point of a sample is that a stranger can see what the tool produces
from them today. A checked-in PDF is a photograph of a past run: it keeps looking
right after the code has moved, and it hides exactly the defects a reader is being
asked to judge. It also cannot answer the obvious question, "is this what I would
get?" — only the pipeline can.

**Measured:** the endpoint returns a 5.8 KB A4 PDF with a contents page, three
sections and page numbers, built in about a second from `fixtures/book` and
`fixtures/notes`. 78 tests passing, including one that asserts the response is a
PDF, carries `cache-control: no-store`, contains the contents page and the section
numbers, and leaves no temporary directory behind.

**Rejected:** committing a generated `sample.pdf` (drifts from the code, and the
first thing a reader would ask is which version it is); generating the sample at
build time into the deploy bundle (same drift, one layer down, and it would be
served as a static file with no sign of when it was made).

**Open:** the sample uses the synthetic fixture pages, not a real notebook, so it
shows the format and the citation behaviour but not how the tool copes with real
handwriting. The page says so in its subtitle rather than leaving a reader to
assume otherwise.

## D38 · A page's text can arrive as plain lines, and a count mismatch is refused

**Date:** 2026-12-14 · **Status:** accepted

**Choice:** the text that arrives with a page may be plain lines, one per line of the
page, in reading order, as well as the sidecar structure with a box per line. Geometry
always comes from the pixels. For a plain-text page the i-th non-empty line of the
text belongs to the i-th line the layout pass found. If the two counts disagree, the
request is refused with both numbers and nothing is guessed, padded or truncated.

**Why:** the upload page asked for a JSON sidecar with a bounding box per line, and no
student can produce that. The README already said the text could come "from your
phone's text extraction or another OCR", which was false: a phone gives you a `.txt`.
The tool's whole claim is that a photo plus the text alongside it becomes a printable
unit, and until now the second half of that was a file format only this repository
could write. That is the difference between a workflow and a demo.

**Measured:** a six-page upload whose text arrives as plain `.txt` produces the same
two-page sheet, with the same five lines and the same page references, as the same six
pages sent as sidecars. A page whose text has one line more than the photo shows is
refused with "the text for n01 has 9 lines and the photo shows 8 lines" rather than
being paired up to the shorter of the two. 80 tests passing.

**Rejected:** padding the shorter side with empty lines (silently moves every
character on the page onto the wrong line, which is the worst failure this tool can
have); trusting the text's own blank lines as line breaks (a phone's extraction wraps
long lines, so blank-line counting is not line counting); asking the person to supply
boxes (back to the format nobody can write).

**Open:** plain text assumes the text file has one line per printed line. A phone's
OCR that wraps a long line into two will be refused rather than mis-paired, which is
honest but means a real page may need its text tidied before it goes in. Nothing here
measures how often that happens, because no page written by a person has been through
it yet.

## D39. A page photo is downscaled in the browser before it is sent, and read upright on the server

**Problem.** The upload page sent the photo's own bytes, base64-encoded, all pages in
one request. A phone writes 3024x4032 at 2 to 4 MB, base64 adds a third, and the host
rejects a request body over 4.5 MB with `413 FUNCTION_PAYLOAD_TOO_LARGE` before the
function runs. Measured on the live deployment: one photo of that size arrives as a
2.7 MB body and returns a sheet in 9.6 s; two arrive as a 5.4 MB body and are refused
by the edge with a 93-byte plain-text error. So the workflow could carry exactly one
full-resolution photo, while the thing a student actually has is a roll of six.

**Choice.** The page downscales each photo to a 2000 px long edge, re-encoded as JPEG
at quality 0.85, before it is encoded for the request. A photo that is already within
that size is sent as it is. If the assembled request would still exceed 4 MB the page
says so and sends nothing. The server decodes what arrives, applies the photo's
orientation tag, and hands the pipeline an upright image; bytes that are not a
decodable image are refused with a reason instead of raising.

**Why.** The limit is on the way in, so no server-side change can fix it: the body is
dropped at the edge, before any of this code runs. The opt-in for a 20 MiB body needs
a Pro plan and the 4 GB performance setting, which is a paid tier and a card, and the
standing instruction is free tier only. Sending one page per request would need a
server-side store to join the results, which breaks the promise that nothing is kept.

**Measured.** Six page photos at 3024x4032, as simulated below: 11.8 MB of base64 in
the request body before, 1.9 MB after the downscale, against a 4.5 MB limit. The sheet
is the same file, byte for byte, at the full resolution and at a 2000 px long edge. A
page takes 3.8 s of pipeline time at full resolution and 1.5 s at 2000 px. The
caveat, stated because it matters: these are the repository's own synthetic pages
rendered up to phone resolution with sensor noise, a lighting falloff and a 1.5 degree
tilt, not photographs of paper. No page from my notebook was used, so what this
measures is payload and robustness, not whether the layout pass reads a real photo.

**Rejected.** Raising the host's limit (paid plan and a card); one request per page
(needs a store to join them, and the store is the thing this design refuses to have);
uploading to blob storage and passing a URL (a third-party account, and the pages
would be stored); downscaling on the server (never reached: the body is refused before
the function is called); asking the person to resize their own photos (the phone is
the only device they have, and a phone's default export is the full-resolution HEIC).

**Open.** A 2000 px long edge is a guess at what the layout pass needs, chosen from the
fixture pages being 1400 px tall. Nothing has been measured on a photograph of paper at
a real phone's distance and angle, because that needs pages that are not in this
repository. If a real page comes back with its line count wrong, the first thing to
raise is this number.

## D40. A request whose pages gave no words is refused, and two pages may not share a name

**Problem.** Two holes, both found by trying the ugly cases rather than the tidy ones.
A blank white photo carrying a real page's sidecar came back as the same 2,957-byte
sheet as the real photo: the layout pass found 0 lines, the page contributed nothing,
and the request answered 200, because the sheet is written from the textbook whether
or not the pages add anything to it. And two pages named the same thing (which is what
a Files app or a cloud drive hands you) were written to one path inside the request, so
the second photo replaced the first and the sheet came back built from one of them.

**Choice.** After ingest, if none of the request's pages gave a single line of text,
the request is refused with the reason and nothing is written. Each page is given its
own working name inside the request, so a repeated file name cannot make one photo
overwrite another. The upload page refuses to send two photos with the same name at
all, because it is the page that pairs each text file with its photo by name and it
cannot do that for two files with one name.

**Why.** A sheet made from the textbook alone is the exact failure this tool is built
to avoid: it looks like a result, it carries page references, and nothing on it says
that none of the person's own page was used. Refusing is the only honest answer when
the pages contributed nothing. On the duplicate names, the file name is a label the
client invents, so the server cannot treat two of them as one page; the page, which
does the pairing, has to stop and ask for a rename instead of guessing which text
belongs to which photo.

**Measured.** A blank 1000x1400 photo with the text for a real page: 0 lines detected,
and before this change the same 2,957-byte two-page sheet as the real photo; now a 422
saying none of the pages could be used. Two pages both named `page.png`: before, the
pipeline was handed the same image path twice, so the first page's photo was gone;
now the pipeline is handed both photos, byte for byte, and the page refuses the pair
before it sends anything. 87 tests passing.

**Rejected.** Warning inside the sheet instead of refusing (a sheet that admits it is
mostly the textbook is still a sheet someone prints, and the refusal costs one retry);
refusing when only some pages are empty (a half-read set is normal and its empty lines
already print as uncertain); making the file name the page's identity (it is a label,
and a label may repeat); pairing text to photo by selection order on the page (a person
picking six files in a phone's picker cannot see the order they were chosen in).

**Open.** A sidecar is matched to the photo's line boxes with a tolerance, so a sidecar
whose boxes drift from the photo can still pair the wrong words with a line as long as
the page gives some text somewhere. Nothing here measures how far the boxes can drift
before that happens, and no page written by a person has been through it.

## D41. The front door redirects to the upload page, and the prose stops denying that uploads exist

**Problem.** The bare domain, which is the link the README gives, returned 404 with a
JSON body: `{"detail":"Not Found"}`, 22 bytes. Every other route answered: `/upload`,
`/sample`, `/demo`, `/sections`, `/review/<id>`, its `.json`, its `print.pdf`,
`/notes/<id>` and `/health`. So the documented way into the deployed tool was the one
route that did not exist. Two pieces of prose had the same problem in words: the module
docstring of the file that contains the upload route still said nothing there accepts an
upload, and the README's paragraph about the hosted copy said it accepts no uploads.

**Choice.** `GET /` redirects, 303, to `/upload`. There is no landing page. The docstring
and the README paragraph are corrected to what the code does.

**Why.** A person who clicks the link in the README is the only audience this deploy
has, and they were getting a JSON 404. A landing page would be a second page to keep
true, when the upload page already says what the tool is, what each page needs and what
it refuses; a redirect is the smallest change that removes the dead end. The prose is the
same defect: a repository that says it accepts no uploads while serving an upload route
cannot be trusted about the numbers either, and this project's whole claim is that its
numbers are the ones the code produces.

**Measured.** Before: `/` 404. After: `/` 303 to `/upload`, and the same nine routes
above answer as they did. 89 tests passing.

**Rejected.** A landing page (another page to keep true, and another thing to get wrong
about what the tool does); changing the README link to `/upload` and leaving `/` dead (a
stranger who types the domain still lands on nothing); rewriting the old decision entries
that said "accepts no uploads" (they were true when written, and a decision log that gets
edited is not a log).

**Open.** Nothing measures how anyone arrives at the deploy: it has no analytics, and
this project does not add any, so whether the front door was ever used is unknown.

## D42. The page names the text file it paired with each photo, and leaves the sheet as a link as well as downloading it

**Problem.** Two things a person cannot see, and they are the two that go wrong. The
page said only "text found" beside each photo, so someone whose text file was named
differently saw "no text" and had no way to tell that their text file had been ignored
completely rather than read. And the sheet arrived only as an automatic download started
from an anchor that was never in the document and whose object URL was revoked on the
next line, several awaits after the tap that began the request.

**Choice.** Each photo lists the name of the text file it was paired with, and any text
file that matched no photo is named in the same explanation, with the rule ("same name
as the photo, apart from the extension"). After the response the sheet is left as a link
in the page as well as being downloaded, and its object URL is kept until the next sheet
is made.

**Why.** Pairing is by name and cannot be guessed (D40), so the page owes the person the
pairing it made and the files it dropped. A download started after several awaits is not
tied to the tap that began it, which Safari is allowed to drop; a link is a gesture the
person makes themselves, and it is also the only way to see that a sheet exists when a
download silently does nothing. Revoking the object URL on the line after the click can
cancel the very download the link is there to back up.

**Measured.** The matched name and the unmatched list render on the page, the sheet link
appears with a blob URL and the file's size, and the automatic download still fires in
the browser this repository is checked in. The caveat, stated because it matters: no iOS
device was available here, so the Safari behaviour is the reason for the link and not
something this repository has measured.

**Rejected.** Pairing a text file to a photo by selection order (D40: a person picking
six files in a phone's picker cannot see the order they were chosen in); showing only
"no text" and leaving them to work out why (that is the defect); keeping the automatic
download as the only way to get the sheet; revoking the object URL immediately after the
click.

**Open.** Whether a phone browser drops the download is unmeasured. Nothing counts how
often a sheet is downloaded but not opened, and this project does not add analytics to
find out.

## D43. A page's file name is reduced to a safe label before it becomes a file name

**Problem.** The page's name arrives from a stranger's client and was used, after
`Path(...).stem`, as the base of the files written inside the request's directory. Two
names it could not survive: a 300-character one, which raised `OSError: File name too
long` and came back as a bare 500, and one containing a null byte, which raised
`ValueError` and did the same. Neither is a refusal with a reason, and both are reachable
by anything that can POST to the endpoint.

**Choice.** The name is cleaned to a short run of letters, digits, spaces, dots, dashes
and underscores and cut to 48 characters before it is used as a file name, and the page's
identity inside the request is still its position, not its name.

**Why.** The name is a label, not an identity: the request carries each page's own text
with it, so nothing downstream depends on the name matching anything. Cleaning it keeps a
malformed name from raising, and keeps a traversal-shaped name (`../../etc/passwd.png`)
from reaching the filesystem as anything but `passwd`. Refusing the request over a file
name would be worse: a person picking photos on a phone cannot rename them, and the name
has nothing to do with the sheet.

**Measured.** Before: a 300-character name and a name with a null byte both answered 500
with an empty body; every other hostile name tried (`../../pwned.png`,
`a/../../pwned2.png`, `/etc/pwned3.png`, `..png`, `.png`, an empty name, a slash alone)
answered 200 and wrote nothing outside the request's directory. After: all of them answer
200 with the same sheet as a plain name. 93 tests passing.

**Rejected.** Refusing the request on an unusable name (the person cannot act on it, and
the name is not what the sheet is made from); keeping the full name and only catching the
`OSError` (it would still write a file whose name depends on what a stranger sent);
treating the name as the page's identity (D40 already found where that leads).

**Open.** The cleaned label is what a refusal message names, so a person with a very long
file name sees a shortened version of it. Nothing measures whether that confuses anyone.

## D44. A request names its sections once, and a section the textbook does not have is refused by name

**Problem.** Two ways for a request to ask for something the sheet cannot honestly
answer. The same section listed twice was written into the sheet twice: `["3.1","3.1"]`
returned a 4,145-byte sheet with the section in it twice, against 2,957 bytes for one.
And a section the textbook does not have (`9.9`, an empty string, `../../etc`) came back
as "the pages produced no citable lines", which blames the pages for what the request
asked.

**Choice.** The requested sections are reduced to their first occurrence, in the order
they were asked for, and a section the shipped textbook does not have is refused with its
name and the list of sections that exist.

**Why.** One sheet holds one page per section, so asking for a section twice can only
mean the same page twice; the request's intent is unambiguous, which is why this is
de-duplicated rather than refused. The second is a wrong explanation, and a wrong
explanation is worse than no explanation: the person reads "your pages produced nothing"
and goes looking at their photos when the real problem is the section id they asked for.
The upload page cannot produce either case, so this is the API being honest with a client
that is not the page.

**Measured.** Before: `["3.1","3.1"]` 4,145 bytes with the section twice; `9.9` a 422
reading "the pages produced no citable lines". After: the duplicate request returns the
same 2,957-byte sheet as a single section, and `9.9` returns a 422 naming it and listing
the six sections the textbook has. 95 tests passing.

**Rejected.** Refusing a duplicated section (the intent is unambiguous and refusing would
be a puzzle for no reason); letting an unknown section through to the "no citable lines"
refusal (that message is true of the pages and false of the request); filtering unknown
sections out silently (a client that asked for 9.9 and got a sheet would believe it had
9.9).

**Open.** A valid section whose pages give nothing still returns "the pages produced no
citable lines", and that is the correct message for it. Nothing distinguishes that from a
section that exists but has no claims for another reason, because no such case has come
up.

## D45. A refusal names every page whose text needs checking, not just the first

**Problem.** The ingest reads every page and records each page's failure, but the endpoint
reported only the first one it found. A six-page upload with three pages whose text was
off by a line told the person about one page, they fixed it, uploaded again, and were told
about the next. The information to name all three was already in hand.

**Choice.** One refusal lists every page that needs its text checked, with that page's own
numbers, and the general advice appears once at the end.

**Why.** The most likely thing to go wrong on a first real attempt is the text line count
(D38), and a person fixing one page per round trip over six pages will give up before the
sheet. Nothing is guessed by naming them all: each sentence is the same sentence that was
already being produced for that page.

**Measured.** A six-page upload with three mismatched pages: before, a 422 naming one page;
after, a 422 naming all three with their own counts ("n01 has 9 lines and the photo shows
8; n02 has 7 lines and the photo shows 6; n03 ...") in one response. A single bad page
still gets the same sentence it did before. 97 tests passing.

**Rejected.** Fixing the text for them (D38: joining wrapped lines is a guess about which
lines belong together); refusing with a count only ("3 pages have a problem") without
saying which (the person would have to compare every page by hand); reporting the failures
in a JSON field the page would have to format (the page's status line is the only place a
person reads this).

**Open.** The message grows with the number of bad pages; six bad pages is a paragraph. No
page has come from a real attempt yet, so how often that happens is unknown.

## D46. The writer stage can run on a local model, and its refusal rate is measured rather than assumed

**Problem.** The writer is extractive: every line is an exact sentence of a span. That is
what makes it faithful, and it is also the reason the pipeline cannot be moved onto an open
model without losing the property the project is built on. A model that writes its own lines
can state something the cited page does not say. The question worth answering before any
switch is not how good the prose is but how often the writer cites a line it should have
refused, and the repository had no way to measure that: the extractive writer has no refusal
path to compare against.

**Choice.** A second writer (`agents/ollama_writer.py`) asks a local model for bullet lines
with a `[E<n>]` citation on each, allows an explicit `REFUSE:` line, and hands the result to
the existing verifier unchanged. `eval/refusal_probe.py` measures three things: ten probes
that pair a requirement with another section's evidence (the pairing scored for content-word
overlap first, so the answer really is absent), the same ten probes against the section's own
evidence as a control for over-refusal, and the real writer task on 3.1-3.3. The extractive
writer runs every probe as the baseline.

**Why.** The control row is what makes the headline interpretable. Without it, a model that
refuses everything scores perfectly on "never cites what it should refuse", and that is
exactly what a 7B model did here: 0 of 10 citations on absent evidence, and 7 of 10 refusals
when the evidence did answer the question. The measurement has to include the failure the
metric cannot see.

**Measured.** Free Kaggle T4 x2, `qwen2.5:7b-instruct` 4-bit, `bge-m3`, 13 calls, 151 s of
model time. Absent evidence: extractive cites 10/10 (verifier catches 0, they are copies),
local cites 0/10. Control: local refuses 7/10. Real task: extractive 17/17 supported on the
first pass, local 7/15, with 8 repaired to their exact quote and 0 withheld, so the rendered
sheet is still fully cited. bge-m3 reproduces the shipped retrieval table exactly.

**Rejected.** Counting refusals only (a model that refuses everything would look perfect);
letting the local model write its own quote field (the hard gate would compare a paraphrase
against a span and pass or fail on wording, not support, so the cited span's own text is the
evidence the claim is checked against); trusting the prose because it reads well (8 of 15
lines were over-broad restatements, every one of them plausible).

**Open.** Ten probes and fifteen claims are small, one model at temperature 0 is one model,
and the two prompts got different refusal behaviour from the same model, so refusal is
prompt-sensitive. A larger should-refuse set, a second model size, and a prompt that does not
mention refusal would each change the number. Nothing here ran on a real notebook page.

## D47. Measure what the verifier does not check before changing the verifier

**Problem.** The evidence check is a set of token tests: quantities match, bounds match, no
negation is flipped, no condition is dropped, the vocabulary is covered. A claim that keeps
every token and reverses the relationship between them should pass all of them. The
repository had no measurement of that, only a 12/12 agreement with labels written by the same
person who wrote the checker.

**Choice.** `eval/contrastive_probe.py` builds minimal pairs from real sentences of the
fixture textbook. Each pair keeps every word except the edit that changes the meaning: two
entities exchange places, a bound moves to another operation, a quantifier is strengthened, a
negation is deleted, or a number is swapped for another number from the same span. The
unmodified sentence is the positive control.

**Why.** The number has to exist before the fix, or a fix cannot be shown to work, and the
control is what stops a checker that rejects everything from looking perfect.

**Measured.** 22 pairs, 17 accepted (0.77). Every entity swap (5/5), every bound swap (1/1)
and every quantifier change (8/8) was accepted; 3 of 4 deleted negations were accepted; no
number swap was (0/4). Positive control 83/84 with the sentence as the quote and 55/84 with
the whole span as the quote, which is the same sentence passing or failing on how much text
is called the quote, and is why 8 of the local writer's 15 lines needed repair.

**Rejected.** Fixing the checker first (the number is the evidence that a fix is needed and
the yardstick for whether it worked); counting the 12 hand labels as validation (same author,
and they test vocabulary, not relationship).

**Open.** 22 pairs is small, and the pairs are machine-generated from six pages, so the 0.77
is a floor on the defect rather than a rate for real material. A relationship-aware check
(subject-verb-object comparison between claim and quote, or an entailment model) is the
candidate fix and is not built yet. Whether the fix belongs in the verifier or in the
writer's contract is a design question this number does not settle.

## D48. Add relationship checks to the verifier, and measure what they buy and what they cost

**Problem.** D47 measured the verifier accepting 17 of 22 claims that kept every word of a
sentence and reversed its meaning. A verifier that only asks whether the right tokens are
present cannot tell "AVL trees are O(log n) worst case, BSTs O(n)" from its reverse.

**Choice.** Four checks on the relation, not the vocabulary: a complexity bound must sit next
to the same subject in the claim as in the quote; two subjects named in both must keep their
relative order; a hedged source may not become a universal; and a bound may not change
direction ("at most" is not "at least").

**Why.** The failure is cheap to construct and expensive to miss: a note that cites the right
page and says the opposite is worse than a note with no citation, because the citation is what
makes a reader stop checking.

**Measured.** Minimal pairs: 17/22 accepted before, 5/22 after. Entity swaps 5/5 to 0/5,
quantifier changes 8/8 to 1/8, bound direction 8/8 to 1/8, changed numbers 0/4 throughout.
Positive control with the sentence as the quote 83/84 before and after; the pipeline's own
faithfulness 17/17 extractive and 14/17 naive before and after; 97 tests still pass. So twelve
of the seventeen holes closed at no measurable cost.

**Rejected.** A blanket "a negation in the quote must appear in the claim" rule: dropping a
negation is sometimes faithful, and the false-rejection cost of the rule is not measured. Also
rejected: an entailment model at this stage, which would trade a rule that can be inspected for
a black box that cannot.

**Open.** Three deleted negations and one bound swap are still accepted; the bound swap has no
domain term in its sentence and the subject comparison needs one. The checks compare the
subject matter of this textbook, so claims outside that vocabulary fall back to the token tests.
And the checks were designed while looking at the same 22 pairs that measure them, so 5/22 is a
fitted number, not a held-out one; a fresh pair set is the next honest step.

## D49. Hold out a transformation family before believing the fix generalises

**Problem.** D48's four checks were written while D47's 22 pairs were in front of me, so the
drop from 17/22 to 5/22 is a fitted number. A fitted number says the checks handle the families
I was looking at; it says nothing about the family I was not.

**Choice.** Add two transformation families afterwards and report them separately: comparator
swaps ("faster than" to "slower than") and qualifier swaps ("best case" to "worst case"). Then
add the one check the hold-out justified: a qualifier the claim carries that the quote does not.

**Why.** The hold-out is the only way to find out whether the last round was engineering or
memorisation, and it is cheap here because the generator is the same.

**Measured.** Hold-out before the fifth check: 3 of 3 accepted, including "in the best case,
when all keys collide, lookup in a hash table costs O(n)", which reverses the case the source
describes. After: 1 of 3. The fitted set is unchanged at 5 of 22, the positive control is
unchanged at 83 of 84, and 97 tests pass. The surviving pair is a narrower claim than its quote
("best, average and best case" against "best, average and worst"), which the checker accepts
deliberately: a narrower claim is supported by a broader quote.

**Rejected.** Counting the post-fix hold-out as a clean hold-out. It is now fitted too. A third
family, not yet written, is what a real generalisation claim would need.

**Open.** Three deleted negations, one bound swap with no domain term, and the vocabulary limit
remain. Each round of this kind converts one family of failure into a fitted rule and leaves the
next family for the following round; the honest summary is a shrinking set of measured holes,
not a verifier that is correct.

## D50. Every unseen transformation family is accepted, so the verifier is fitted, not general

**Problem.** D49 held out two families and found them accepted 3 of 3. That is one hold-out. A
second, larger family says whether the pattern repeats.

**Choice.** Add operation swaps (the two operations a sentence describes exchange verbs) and
cause-effect reversals (the halves around "because" swap) and report them before touching the
verifier.

**Measured.** Operation swaps 3 of 3 accepted: "Enqueue removes at the rear and dequeue adds
from the front" passes against the sentence that says the opposite. Cause-effect reversals 4 of
4 accepted, though at least two of those remain true statements ("the list must be walked from
the head because access costs O(k)"), so only the operation swaps are counted as defects. Fitted
set 5/22 and hold-out 1/3 unchanged; positive control 83/84 unchanged.

**Why it matters.** The pattern across three rounds is now clear and is recorded rather than
explained away: every new family of edit is accepted until a rule is written for it. The
verifier's rules are a growing list of specific checks, not a model of meaning, and the honest
claim is "these five families are guarded", not "the verifier is correct".

**Open.** The candidate fix is a comparison of subject-verb-object order around each verb, which
is the same idea as the bound-subject check extended to every verb rather than only complexity
bounds. It is not built.

## D51. Measure answerability, not just faithfulness

**Problem.** The faithfulness harness asks whether a line is supported by its citation. It never
asks whether the line answers the requirement the section exists to cover, and the extractive
writer's perfect 17/17 is a statement about copying, not about teaching.

**Choice.** `eval/answerability_probe.py` runs ten second-half requirements twice: against the
section's own evidence and against another section's, with the same writer. It reports false
acceptance, false rejection, relevance (accepted and covering half the requirement's content
words) and repair success, with a repair counted only when the repaired line is supported and
still on the requirement.

**Measured.** False acceptance 10/10, false rejection 0/10, relevance 5/10, repairs 0 (nothing
was rejected, so there was nothing to repair). So the pipeline never refuses, accepts every line
that cannot answer its requirement, and half of what it accepts is not even on the requirement's
vocabulary.

**Rejected.** A model-based relevance judge at this stage: it would be unmeasured and
unauditable, and the keyword proxy, weak as it is, can be read and argued with. Counting a
repair to an exact quotation as success, which is what the faithfulness harness does and what
his critique called out: the quotation is faithful and may be irrelevant.

**Open.** The proxy is not a judge. The real fix is a requirement-aware acceptance check, which
means deciding what "answers this outcome" means for a note line, and that is a design question
about the product rather than a bug.

## D52. A requirement-aware gate trades nine false accepts for one false rejection

**Problem.** D51 showed the pipeline accepting every line that could not answer its requirement.
The verifier cannot tell, because it compares a claim with a quote and never with the outcome the
section exists to cover.

**Choice.** Use the artefact that already exists: `fixtures/syllabus/requirements.json` holds
atomic requirements per outcome with word groups, frozen before scoring, and the writer already
has `_satisfies`. A line is accepted only when its cited sentence satisfies one atomic
requirement of the outcome. Simulated in `eval/answerability_probe.py` first, so the trade is
visible before the pipeline changes.

**Measured.** Before: false acceptance 10/10, false rejection 0/10. With the gate: 1/10 and
1/10. Nine false accepts removed for one false rejection. The one unanswerable pairing that did
meet a requirement is the probe's own error, not the gate's: that pairing was answerable after
all, which is worth knowing about the construction.

**Why the spec and not the keyword proxy.** They disagree, five of ten against nine of ten. The
spec is frozen before scoring, atomic and inspectable; the proxy is a bag of content words. When
two proxies disagree by four out of ten, the weaker one should not be the one in the README's
headline.

**Rejected.** Enforcing the gate immediately: the requirement matcher is coarse (it looks for
word groups), so it can be satisfied by a sentence that contains the right nouns and the wrong
relation, which is the failure D47 measured one level down. The gate narrows the hole; it does
not close it.

**Open.** Enforcing it in the pipeline is the next step and needs a measured cost on the
pipeline's own faithfulness and coverage tables, not only on this probe.

## D53. Enforce the requirement gate, and report what it costs

**Problem.** D52 simulated the gate and found nine false accepts traded for one false rejection.
A simulation is not a pipeline change, and the pipeline has its own tables that a stricter
acceptance rule could damage.

**Choice.** `NOTES_REQUIRE_GATE=1` turns the gate on in the controller: a line is withheld when
its cited sentence satisfies no atomic requirement of an outcome the section must cover. Off by
default, because the matcher looks for word groups.

**Measured.** With the gate on, the pipeline keeps 17 of 20 lines; three accepted lines satisfied
no requirement of their section and are withheld rather than repaired. Syllabus coverage is
unchanged at 0.50 and 0.70, style 0.75, and the faithfulness table reports 17/20 with three
`no_requirement` failures. So the three lines cost nothing to drop, which is the number that
decides whether the gate is worth having on by default.

**Rejected.** Repairing a gated line to its quotation, which is what the verifier does elsewhere:
the quotation is faithful and the line is irrelevant, so a repair would keep exactly the failure
the gate exists to remove.

**Open.** The gate is coarse in both directions: it can pass the right nouns in the wrong relation
(D47) and it can drop a good line whose sentence phrases the requirement differently. Three
withheld lines out of twenty is a small sample of the second failure, and coverage not moving is
weak evidence that it does not matter.

## D54. Compare the emphasis features rung by rung, and change nothing on twelve labels

**Problem.** The composite loses to a page count on the published table, which argues for
deleting it. Deleting it is also a claim: it says the extra features are worthless, on the
strength of one table with twelve labels.

**Choice.** `eval/emphasis_compare.py` scores four nested feature sets with the same banding
rule on the same twelve labels, adding one feature per rung, and reports Kendall tau between
the rungs as well as band agreement.

**Measured.** Page equivalents 5/12, plus subheadings 7/12, plus examples 11/12, all four 9/12;
the shipped composite 6/12. So worked examples carry most of the signal, digressions give back
two labels, and the frozen reference's normalisation costs three labels against the same
features banded by plain terciles.

**Why nothing changes yet.** The ladder was searched over the same twelve labels that score it,
so 11/12 is the best of five rungs on a sample of twelve, and the gap between rungs is one or
two labels. Acting on it would repeat the mistake the project is trying to stop making. The
comparison is the deliverable; the default stays.

**Open.** Two candidates now have numbers behind them: drop digressions, and replace the frozen
reference's normalisation with per-run terciles. Both need labels that were not used to find
them. The honest summary is that the feature set is probably fine and the normalisation is
probably not, which is the opposite of what the README said before this round.

## D55. Ask a different author for the labels, and find the labels agree

**Problem.** D54's ladder was searched over the twelve labels it scores, so the labels are the
weak point as much as the features. The cheapest honest check is another author writing labels
from the same pages, blind to the features.

**Choice.** His ChatGPT, in a fresh conversation, was given the six note pages' block text and a
stated rubric (brief: a few lines, no structure, no example; standard: a block, at most one
subheading; deep: a page or more, sub-structure, a worked example or cost comparison) and asked
to band each topic, with no sight of any feature, weight or cut point.

**Measured.** Deep, brief, deep. The project's own labels for the same three topics are deep,
brief, deep. Agreement 3/3 at section level, recorded in `eval/independent_labels_2026-12-26.json`.

**Why it is not the hold-out D54 needed.** Three topics, not twelve, and one pass by one
labeller. The ladder is scored at topic granularity, so this says the labels are not one
person's private reading; it says nothing about whether the twelve topic labels are right.

**Open.** Twelve topic-level labels from two or three independent labellers, written before the
features are computed, is what would settle the ladder. Failing that, his own notes, where the
student is the ground truth rather than a model reading synthetic pages.

## D56. One command that reproduces every number

**Problem.** The critique's fifth item: a stranger should be able to clone the repository and
run a documented command that produces the results. The scorecard listed five commands and a
virtualenv, which is documentation rather than reproduction, and a probe run against an empty
store printed zeros instead of failing.

**Choice.** A `Makefile` with `make reproduce` (install, tests, ingest, eval, all three probes)
and `make gate` for the gated run. The probes now exit with a message and status 2 when the
store is empty rather than reporting a false zero.

**Why.** The failure that motivated the guard is the one worth remembering: an empty database
made the contrastive probe report zero false accepts, which reads as a perfect verifier. A
measurement tool that silently measures nothing is worse than no tool.

**Measured.** From a clean clone with a fresh virtualenv, `make probes` reproduces 5/22 on the
fitted set, 1/3 on the hold-out, 7/7, 1/7, 10/10 and 8/9 on the four later families, 32 false
accepts over 58 pairs, and the emphasis ladder unchanged.

**Open.** `make reproduce` still needs a GPU and Ollama for the local-model numbers, which are
recorded rather than regenerated. The Makefile says so by omission; the README and the recorded
run are where those numbers live.

## D57. A seventh family, and a guard against measuring nothing

**Problem.** Two things after ten rounds: another unseen family, and the risk that a probe
reports a number from no data.

**Choice.** Add a category swap (the class word in a definition changes: "a stack is a
collection" to "a stack is a sequence"), and make every probe exit with status 2 and a message
when the store is empty.

**Measured.** Category swaps accepted 3 of 3, including "a binary tree is a graph in which each
node has at most two children". The guard fires: run without ingest, the contrastive probe
prints "no spans in the store" instead of reporting zero false accepts, which is what it did
before this round and what a perfect verifier looks like.

**Why the guard matters more than the family.** A measurement tool that silently measures
nothing produces the best possible number from no data, and that is the failure mode this
project has already hit twice in other forms: thresholds fitted on the pages they are scored on,
and README numbers that decayed while nobody re-ran them.

## D58. The emphasis band is a question for the user, not a decision for the agent

**Problem.** The band decides how many lines a section gets, and it no longer has a
defensible number behind it. On the twelve labelled topics the shipped rule agrees with
the labels 4/12 times. Adding note pages to give the cut points a real population made
that worse (5/12, then 4/12), because the more bands the rule can express, the more
places it can disagree. The composite orders the labels better than either rule bands
them (spearman 0.691 against 0.335), and ordering is not what a length budget needs.

**The two honest options.**

*Option A, keep a band and earn it.* Somebody labels more topics by hand. Twelve labels
cannot separate 4/12 from 8/12: at 80 per cent power and a two-sided 5 per cent test,
separating those two rates needs about 32 labels, so roughly twenty more than exist.
Cost: a person reading pages and judging them, which is exactly the thing this project
cannot do for itself. Gain: the band could then be either supported or dropped on
evidence rather than on taste.

*Option B, drop the band from what the notes claim.* The planner would size a section
from its syllabus requirements instead: one line per requirement, plus one line of slack
either side. Cost: the notes stop reflecting the shape of the earlier notes, which is
one of the three things the project exists to do, and every section's length changes.

**Measured, for option B.** Under the shipped rule all three written sections are banded
"standard", a budget of 4-5 factual lines. Their requirement counts are 7 (3.1), 11
(3.2) and 6 (3.3), so a requirements-only budget would be 6-8, 10-12 and 5-7: all three
sections change, by two to seven lines each. That is not a cosmetic difference; 3.2
would roughly double.

**Choice made here: neither, yet.** The change is visible in every note the tool
produces and it trades one stated goal against another, so it is the user's call. What
the agent does in the meantime: keeps the band, keeps it labelled as provisional with
the 4/12 beside it in the README and SCORECARD, and reports the decision upward with a
recommendation rather than implementing either branch.

**Recommendation.** Option A if the user wants the band to remain a feature, because
option B removes a goal rather than fixing a number. If no more labels are coming,
option B, because a length rule that agrees with human judgement four times in twelve is
not worth a section-shaped promise in the README.

## D60. The refusal rate is published as a property, not chased with a third prompt

**Problem.** The local writer refuses answerable requirements. Two prompt designs have been
measured against the base prompt, and the better one helps by six requirements out of forty.

**Measured.**
* base prompt: refuses 12 of 20 with the answer in the top six and 13 of 20 with it ranked
  last; 7 of 40 supported.
* restate (the model restates the requirement before answering): refuses 9 and 10 of 20;
  11 of 40 supported, for one extra model call per probe.
* two-step self-check (ask whether the evidence answers, then write only if yes): refuses 15
  and 18 of 20; 6 of 40 supported, for fewer calls because a "no" skips the writing call.
* absent evidence: 0 of 20 cited under every variant. The model never writes a line on
  evidence that cannot answer; it refuses evidence that can.

**The proposal not taken.** Turn the one-line task into a selection task: give the model the
requirement and the evidence lines, ask which line answers it, and let the verifier check the
pick. A refusal then becomes a wrong pick, which is measurable. Cost: a second probe path,
re-measured baselines for every local-model row, and a real risk that a wrong pick is harder
to detect than a missing line, because a line that quotes the wrong evidence looks exactly
like a line that quotes the right one until the verifier's relationship checks run. What it
would prove: whether this model can locate an answer when it is not asked to compose one.
What it would not: whether the composed notes are better, which is what the pipeline needs.

**Choice.** Publish the refusal rate as a property of a 7B instruct model on this task and
stop spending rounds on prompt wording. The evidence for stopping: three designs measured,
the best at 19 refusals out of 40, and every instruction to be careful moving the rate the
wrong way. Further prompt work would be fitting a small model's quirk rather than improving
the product, and the product's shipped writer is the extractive one.

**What would reopen it.** A larger model on the same probes (the probe is model-agnostic and
costs about a hundred calls), or real notebook pages, where the requirements will be messier
than the syllabus's and the refusal rate may stop being the interesting number.

## D61. A plain word at the margin is not a written marker (2026-12-27, round 34)

**Context.** The fourth page set, drawn by a renderer nothing had been tuned against,
scored 19/26 on block typing. Seven failures. Four of them were prose lines typed as
examples and two were prose lines typed as numbered or bullet, all because the marker
detector takes the first inter-word gap on a line and `marker_width >= 20` then reads
that gap as a written example marker. The width cut cannot separate the two cases: a
word is measured in the same pixels as a marker.

**Choice.** Reject the marker when the recognised text's first token is a plain word of
three or more letters that is not eg, ie, ex or nb. A token ending in a colon stays a
marker, because "check:" is how this writer labels a line. The rule costs the second
renderer two lines (0.818 to 0.758) and buys three on the two clean sets, two of them
on the fourth renderer (0.731 to 0.808) and one on the third (0.600 to 0.650). The
fitted set is unchanged at 0.923. The log is `eval/first-word-marker-2026-12-27.log`.

**Rejected in the same round.** An "example when the text carries a number, a call or an
operator" rule scored the same 21/26 on the fourth set, but it turned a fitted-page line
("check: is AVL height 1.44 log n") from prose into an example, so it traded a clean-set
line for nothing. It also made any numbered line with a digit in it an example. Dropped.

**What would reopen it.** A page set whose markers include a multi-word written label
("for example", "see also"): the three-letter test would reject those.

## D62. The fifth renderer is the clean layout number, and size-before-marker is not shipped (2026-12-27, round 35)

**Context.** Every earlier page set has been responded to, so none of them can say
whether the layout code generalises. A fifth generator was written with conventions
none of the four used: monospace hand, plain paper with one vertical margin rule,
`o`, `(a)` and `e.g.` markers, a 40 px indent unit, a 900 x 1250 page.

**Measurement.** Line detection 23/23 (precision 1.00, recall 1.00). Block typing
10/23 = 0.435, against 0.923 fitted, 0.758, 0.650 and 0.808 on the older sets.
Eleven of the thirteen failures are a non-bullet line typed as a bullet.

**Choice.** Keep the shipped order. Checking size before the marker is what the
classify docstring already says should happen, and it fixes four lines on the fifth
set, but it costs five on the four older sets (119/144 to 114/144), because a body
line carrying digits or brackets is taller than the body and gets typed as a
subheading before its marker is considered. The log is
`eval/fifth-renderer-2026-12-27.log`.

**What the next fix has to do.** The geometric rule cannot separate a letter-shaped
bullet from the first glyph of a written marker, because they are the same ink. Any
fix has to use the recognised text of the marker, which the pipeline does not
currently produce: the block text is the fixture's own string, with the marker
already removed.

**What would reopen it.** A marker recogniser that returns the margin token, which
would make the bullet/example/numbered decision a lookup instead of a width test.

## D63. A bullet is the marker shape the page repeats (2026-12-27, round 36)

**Context.** The fifth renderer scored 10/23 clean, with eleven non-bullet lines typed
as bullets. The bullet test is a width test, and on a monospace page a written
marker's first glyph is 4 to 13 px wide, exactly where a letter-shaped bullet sits.
The two are the same ink, so no reordering of the geometric tests separates them
(D62 rejected that attempt).

**Choice.** Reduce each line's marker ink to a 4x4 occupancy grid, group the grids on
the page with a tolerance of five cells out of sixteen and a minimum class size of two,
and require the bullet test to fire only when the page repeated the marker's shape. An
empty signature, which is a page with a single marker, leaves the width test alone.
Measured: fitted 60/65 unchanged, second 27/33 (was 25), third 13/20 unchanged, fourth
21/26 unchanged, fifth 13/23 (was 10). No set lost a line. Log:
`eval/repeated-marker-2026-12-27.log`.

**Fitted parameter, declared.** The tolerance and the minimum count were chosen from a
sweep over the four independent sets, and the sweep is published in the log. Tolerance
5 with a minimum of 2 was the only setting that cost no set anything. A reader should
treat the fifth-set number as post-hoc, not as a clean hold-out.

**What it does not solve.** Written markers on pages where the same marker shape
repeats: two "e.g." examples on one page would both be read as bullets. Recognising the
marker token itself is still the real fix.

## D64. Two operators make a formula, and the decidable-only denominators are published (2026-12-27, round 37)

**Context.** The planned marker-alphabet step was dropped after the failure taxonomy:
28 failures over the four independent sets, of which the largest clean class was
formulas typed as prose, bullet or numbered (4), and the largest class overall was
lines labelled `uncertain` (4), which `classify` cannot produce.

**Choice.** A line carrying two or more operators (`=`, `<`, `>`, `+`, `-`, `*`, `/`,
`^`) is a symbol, in addition to the existing share-of-non-letters test. Measured:
fitted 60/65 to 61/65, second 27/33 unchanged, third 13/20 unchanged, fourth 21/26
unchanged, fifth 13/23 to 15/23. No set lost a line. Log:
`eval/formula-operators-2026-12-27.log`.

**Also published.** A second set of denominators that excludes the one `uncertain`
line per independent set, because a label the classifier cannot emit is a guaranteed
failure and inflates every layout number. Both readings now appear in the README.

**Known limit, measured.** The same text is labelled two ways across sets:
`load factor = entries / buckets` is a symbol on the fifth set and a bullet on the
third. One conflict exists, so the ceiling is small, but the symbol class cannot be
cleaned up by rule alone.

**What would reopen it.** A real notebook page, where the writer's own conventions
settle which of those two labels is right.

## D65. Three page generators drew the example marker twice, and the fourth renderer's number is corrected (2026-12-27, round 38)

**Context.** Chasing the "example typed bullet or prose" failures found that the
third, fourth and fifth generators store the marker inside the line text as well as
drawing it, so example lines were drawn as "eg eg three jobs...". The doubled ink is
twice as wide, which passed the written-token width test by accident: example lines
were typed correctly for the wrong reason, and the fourth set's 0.808 was three lines
of that.

**Choice.** Fix the generators, not the classifier: the text field now holds the line
without the marker. Regenerate the three sets and re-measure everything with the
round-37 classifier unchanged.

**Effect.** Fitted 61/65 unchanged, second 27/33 unchanged, third 13/20 unchanged,
fourth 21/26 to 18/26 (0.808 to 0.692), fifth 15/23 unchanged. All five 137/167 to
134/167. Line detection is unchanged everywhere. Log:
`eval/fixture-doubled-marker-2026-12-27.log`.

**Why it matters beyond the number.** A published figure moved down because a fixture
was wrong, not because the code got worse. Any claim resting on the fourth renderer
before this round should be read against the corrected figure.

**What it unblocks.** The example class can now be fixed against fixtures that are
drawn correctly: the first-token rule reads the word after the marker and, when that
word is three letters or more, stops treating the marker as a marker at all.

## D66. The remaining layout error is one missing capability, not four thresholds (2026-12-27, round 39)

**Context.** Three rounds have tried to fix the "example typed bullet or prose" class:
the first-token rule (D61), an instance rule (rejected in the same round), and a
repetition and cluster analysis. None separated the class without costing another
page set a line.

**Measurement.** Label-by-prediction over the 102 lines of the four independent sets:
bullet 36/37, prose 10/11, heading 8/8, subheading 11/13, symbol 4/6, numbered 0/10,
example 1/10, uncertain 0/4, margin 3/3. Overall 73/102 = 0.716. The eval prints the
matrix now, so the number is reproducible. Log: `eval/block-type-confusion-2026-12-27.log`.

**Choice.** Stop adding marker heuristics. The two written-marker classes are 1/20
together and every remaining error is "a written marker is present and the code cannot
see it". Typing those correctly would take the same 102 lines to 91/102 = 0.892, so the
work is a marker-token recogniser, not another threshold.

**What that recogniser needs.** The margin ink is already cropped per line and reduced
to a signature; what is missing is a way to say which token a crop is. Two routes: ship
a small template library drawn from the same hands as the fixtures, or run the crop
through a character recogniser. Neither is a layout-threshold change, and both need a
labelled set of margin tokens to measure against.

**What would reopen the threshold route.** A page whose written markers differ from its
text by ink alone (a different pen, a boxed marker, a marker in a margin column). The
second renderer's margin column is the closest thing to that, and it is already 3/3.

## D67. The marker-token recogniser is worth building: 0.825 against 0.649 on the same lines (2026-12-27, round 40)

**Context.** D66 concluded that the remaining layout error is a written marker the code
cannot see, and that the fix is a recogniser rather than another threshold. Before
wiring one in, this round measured what it would be worth.

**Measurement.** Every marked line on the four independent page sets gives one margin
crop labelled with the token its generator drew. Crops are resampled to a 12x12 ink
grid; each page is held out in turn; each crop takes its nearest template's label.
Result: token 47/57 = 0.825, block type from token 47/57 = 0.825, against 37/57 =
0.649 for the shipped classifier on exactly those lines. Templates: 9 tokens, 12
token-and-hand combinations. Log: `eval/marker-token-recogniser-2026-12-27.log`.

**Choice.** Build it, and do not wire it in yet. The estimate if wired in is 73/102 to
about 83/102 = 0.814 on the four independent sets, but that is an estimate and the
next round has to earn it.

**What limits it now.** Every one of the ten errors is the crop cut short at the first
inter-glyph gap: `1)` loses its bracket, `e.g.` keeps only its `e`. Widening the crop
to the word space after the token is the next measurement, and it is the same defect
that has limited the width rules since round 34.

**What would reopen the threshold route.** Nothing so far: four attempts have failed,
and this one is measured at seventeen points better on the same lines.

## D68. Two marker cuts: 5 px for the width rules, 6 px for the recogniser's crop (2026-12-27, round 41)

**Context.** All ten of the recogniser's errors were the crop stopping at the first
inter-glyph gap. Raising the single gap constant fixes the crop and also changes the
width rules, which were fitted at 5 px.

**Measurement.** At 6 px everywhere: recogniser 47/57 to 52/57, second renderer 27/33 to
28/33, fitted pages 61/65 to 59/65. At 7 px and beyond the marker starts swallowing the
first word of the line. Log: `eval/wider-marker-crop-2026-12-27.log`.

**Choice.** Keep `MARKER_GAP = 5` for the width rules and add `MARKER_TOKEN_GAP = 6` for
the crop a recogniser reads. Recogniser 0.825 to 0.912, every block-typing number
unchanged. The two constants are named and tested together, so a future change cannot
silently move one without the other.

**Why not one cut.** A wider cut is right for a crop and wrong for a width threshold,
and the two were only coupled because they shared a constant. Splitting them is the
same principle as D66: the features the rules use and the evidence a recogniser uses are
not the same evidence.

**What is left.** Five recogniser errors, four of them the fifth set's monospace "e.g.",
whose first gap is wider than 6 px. Recognising it needs a per-token gap, or a template
match that tolerates a truncated crop.

## D69. The marker-token table is per hand, and the recogniser stays out of the eval (2026-12-27, round 42)

**Context.** Round 41 measured the recogniser at 52/57 = 0.912 with one page held out and
templates from the other pages of the same hands. This round wired it into `classify` and
asked whether a table built from three hands works on a fourth.

**Measurement.** Leave one set out: 27/33, 13/20, 18/26 and 15/23, identical with and
without the recogniser, 73/102 both ways. The recogniser never fires: the nearest
template across hands is 28 to 41 grid cells away against a 26-cell threshold, where
within a hand it is a few cells. Log: `eval/recogniser-cross-hand-2026-12-27.log`.

**Choice.** Keep the recogniser in the tree as an optional table (`markers.py`, plus the
build and measurement scripts) and keep it out of the eval, so every published
block-typing number remains rules-only. A per-hand table is the right shape for the
product: a real notebook is one hand, and its first labelled pages supply the templates.

**What this rules out.** Shipping one template table for all handwriting. The 12x12
occupancy grid is not robust to a change of font or stroke width.

**What would reopen it.** A descriptor built on the ink's shape rather than its pixels:
an aspect ratio plus a projection profile, or a moment-based descriptor. Measured on the
same leave-one-set-out split, that is the next number worth publishing.

## D70. A shape descriptor makes the token table travel between hands, and it is wired in (2026-12-27, round 43)

**Context.** D69 found that a 12x12 occupancy grid never fires across hands, because it
encodes where ink falls in a fixed frame. The idea was not wrong; the descriptor was.

**Choice.** Describe the ink's shape instead: aspect ratio, ink density, and horizontal
and vertical projection profiles inside the ink's own bounding box, eighteen numbers per
crop. Build the table per scored set from the other three, so no set is scored against
templates drawn from its own pages.

**Measured.** Second renderer 27/33 to 29/33, third 13/20 to 14/20, fourth 18/26
unchanged, fifth 15/23 to 17/23, confusion over the four independent sets 73/102 to
78/102. The fitted pages stay at 61/65 because they carry no token metadata and the eval
leaves them on the geometric rules. Log: `eval/shape-descriptor-2026-12-27.log`.

**Cost, stated.** Numbered and example move from 1/20 to 7/20, bullets reach 37/37, and
prose drops from 11/11 to 8/11: three prose lines whose first word resembles a token are
now typed as that token's class. The trade is positive by five lines.

**Next.** Make the recogniser refuse when the crop is wider than a token can be. That is
the same first-word problem as D61, seen from the other side, and it is now measurable in
the confusion matrix.

## D71. The recogniser's prose cost cannot be removed by refusing wide crops (2026-12-27, round 44)

**Context.** D70's recogniser costs three prose lines: a prose line whose first word
resembles a token takes that token's type.

**Measured.** Two refusal signals on the 55 lines the recogniser speaks on: the crop's
aspect ratio (medians 0.54 correct against 0.59 wrong) and its ink column-runs (1 against
1). Neither separates. Gating the recogniser behind the width test, so it never overrides
a bullet, gives 76/102 against 78/102 ungated, because it removes the fifth set's two real
gains as well as the wrong overrides. Log: `eval/recogniser-refusal-2026-12-27.log`.

**Choice.** Ship nothing. Every published number stays as round 43 published it.

**What the round adds.** A boundary: at this resolution a token and a short word are the
same evidence, so the recogniser cannot be made safe by rejecting crops that look like
words. The next signal has to come from outside the crop, and the pipeline already has
one: a real marker's body starts at the page's text column, while a prose line's first
word pushes its body one word further right.

## D72. The text-column signal is inverted on these fixtures, and the synthetic layout work is done (2026-12-27, round 45)

**Context.** D71 said the next evidence for "marker or first word" had to come from
outside the crop, and named the page's text column.

**Measured.** 13 of 90 marked lines have their body at the page's leftmost body column; 77
have it further right. The signal is not weak, it is inverted: these fixtures draw markers
inline, so the leftmost column belongs to unmarked lines and a marked line's body begins one
marker-width to the right. Log: `eval/text-column-signal-2026-12-27.log`.

**Choice.** Ship nothing. `text_start` and `body_at_column` stay on the line as measured
facts, unused by `classify`.

**Why this ends a line of work.** Position, width, ink shape, ink repetition and token
shape have now all been measured against the written-marker class. The first four cannot
separate it because the fixtures draw markers inline; the fifth took the class from 1/20
to 7/20 and cost three prose lines (D70). Further gains on synthetic pages would be fitting
this fixture convention.

**What would reopen it.** A real notebook page. Real notes usually hang a marker in a
margin, which makes the text-column signal work and makes the recogniser's job easier; and
real ink would say whether any of these thresholds survive contact with a pen.

## D73. A self-citation can never contradict, and the wrong-citation probe has a control (2026-12-27, round 46)

**Context.** The bad-citation probe ran on one section, paired adjacent spans, and had
two cases and no control. Widened to every section against the next, with a control that
the same quote against its own span is accepted, it read 25/25 caught and 9/10 accepted.

**Finding.** Three of twenty-two self-citations were rejected as `contradicted`, for two
reasons, both in the D47 relationship checks: the bound-subject check compared the claim's
second occurrence of a bound with the quote's first, and the guarantee check fired without
asking whether the quote carried the same universal.

**Choice.** Match the nth occurrence of a bound; require the claim's universal to be
absent from the quote before treating it as a strengthened guarantee. Measured: control
9/10 to 10/10, probe unchanged at 25/25, extractive and naive faithfulness unchanged at
17/17, checker against the hand audit unchanged at 12/12, tests 140 to 142. Log:
`eval/verifier-selfcitation-2026-12-27.log`.

**Why it matters.** A false rejection is a supported line the user loses, and it was
invisible because the probe had no control: a checker that withholds everything would
have scored 100% on it.

## D74. The checker's real accuracy on contradictions is 1/3, and a compound swap is now caught (2026-12-27, round 47)

**Context.** The checker's 12/12 against the hand audit was a same-session consistency
check. A second label set was written from the notes with the labelling rule stated first:
twelve pairs, six supported, three insufficient, three contradicted.

**Measured.** 8/12 before any fix: supported 6/6, insufficient 3/3, contradicted 0/3. The
three accepted contradictions were a stack described as first-in-first-out, an inverted
load-factor ratio, and separate chaining described with open addressing's behaviour. Log:
`eval/second-checker-audit-2026-12-27.log`.

**Choice.** Add `_swapped_compound`: when the claim and the quote share a hyphenated
compound whose tokens match except one, the claim is contradicted. It catches the first
case and leaves the rest alone. After: 10/12, contradicted 1/3. Faithfulness, the
wrong-citation probe, its control and the first audit are unchanged.

**What is left.** An inverted ratio and a scheme described with another scheme's behaviour
both need semantic knowledge the checker does not have. Naming that limit is more useful
than another regex.

**Caveat, stated in the file itself.** The second label set was written by the same agent a
round later, from the notes rather than from the checker. It is closer to independent than
the first audit and still not a second person.

## D75. On 32 pairs written from the notes, the checker is 25/32 and weakest on contradictions in different words (2026-12-27, round 48)

**Context.** D74's second label set had twelve pairs, so its 1/3 on contradictions was an
anecdote. A third set of twenty pairs was written the same way.

**Measured.** Third set 14/20 before any fix: supported 7/7, insufficient 4/7, contradicted
3/6. One miss was fixable without a model: number extraction ignored multiplier words, so
"twice log2 n" carried no number and could not disagree with a quote's 1.44. Reading
multiplier words as numbers took it to 15/20 and contradicted to 4/6; the second set is
unchanged at 10/12. Log: `eval/third-checker-audit-2026-12-27.log`.

**Together, 32 pairs:** supported 13/13, insufficient 7/10, contradicted 5/9, all 25/32 =
0.781.

**Choice.** Stop adding rules. The five accepted contradictions share a shape that needs
semantic knowledge: a positive claim against a prohibition in the quote, or a scheme named
that the quote never mentions.

**Next.** A model-backed contradiction check, measured on these same 32 pairs. That is the
first place in this project where a model would earn its cost, and the label sets already
exist to judge it.

## D76. The depth band: label more topics, and treat the syllabus as a coverage constraint (2026-12-27, review)

**Context.** D58 put this question to Daksh. He answered by asking his ChatGPT to review it and
told this loop to apply the recommendation. The review is in
`critique/2026-12-27-chatgpt-design-decisions.md`.

**The review's pick.** Label about twenty more topics and re-fit, with conditions: state explicit
criteria for the three bands, draw topics from different notebooks or courses, evaluate simple
baselines alongside the composite, keep some topics unseen while fitting, and freeze thresholds
before scoring them. Report exact band accuracy, mean absolute band error, Spearman correlation
and a majority-class baseline. Twenty more topics is an exploratory experiment, not a proof.

**The reframing, which is the more valuable part.** Structural emphasis in the notes and the
required study depth are two variables, not one: a student may write half a page on something they
already understand. The review's structure: notebook emphasis decides the preferred level of
detail; the target depth band comes from the user's choice; the syllabus is a coverage constraint
on the final note budget, not a replacement for personalization. If the composite cannot beat
simple baselines after the next experiment, drop automatic topic-level depth and let the user pick.

**What this loop does with it.** Keep the shipped composite (option a) until the labelled set
exists, then run the experiment as specified, baselines included. Record the syllabus-as-constraint
model in the README's description of depth, since it changes what the product claims.

**Why not option (c) now.** The review's reason is better than mine was: sizing from requirements
measures curriculum importance, not student emphasis, so it changes the product instead of fixing
the measurement.

## D77. The refusal rate: a span selector with an explicit NONE, and 200 probes (2026-12-27, review)

**Context.** D60 published the refusal rate as a property of the 7B model. The review rejects the
framing and the sample size.

**On the sample.** At 20 probes the numbers are a diagnostic, not an estimate: 12/20 = 60% with a
95% Wilson interval of 39 to 78%, 13/20 = 65% with 43 to 82%, and 0/20 incorrect citations with 0
to 16%. A balanced set of about 200 probes is what makes the rate a rate: 40 supported, 40 missing
evidence, 30 dropped conditions, 30 inverted ratios, 30 wrong entity, 30 negation, with four
mutually exclusive outcomes per probe (correct answer, correct refusal, unsupported accepted,
incorrect refusal), and independent probes distinguished from paraphrases of the same example.

**On the framing.** "How often does the model refuse" is the wrong question; the right one is at
what coverage the pipeline keeps the unsupported rate acceptable, which is selective prediction.

**The pick.** Build a span-selection task: the model chooses a span id or NONE, and the pipeline
renders the chosen extract with its citation. That removes the chance to invent a proposition
instead of relying on a checker to catch it. A model in the checker is deferred until the residual
errors of that architecture are measured.

**Order of work the review recommends, adopted.** (1) a frozen, balanced evaluation set; (2) span
selection with NONE; (3) compare extractive, generative and selector writers on identical probes;
(4) improve the checker by residual failure category; (5) label topics and re-evaluate the depth
composite against baselines.

## D78. The frozen probe set exists, and the shipped pipeline scores 64/153 on it (2026-12-27, round 49)

**Context.** D77 adopted the review's order of work, whose first step is a frozen, balanced
evaluation set.

**Built.** `fixtures/probes/probes_v1.json`: 153 probes over six categories, generated from
the notes by `scripts/make_probe_set.py`, carrying a content hash and covered by two tests
that fail if the set drifts. The review asked for 200; the source supplies 40 supported and
40 missing-evidence probes in full and is short of ratio and negation sentences, so the set
is 153 with the shortfall recorded rather than padded with paraphrases.

**Baseline.** 64/153 = 0.418, interval 0.34 to 0.50. By category: supported 40/40,
dropped_condition 12/21, inverted_ratio 6/10, wrong_entity 6/30, negation 0/12,
missing_evidence 0/40. The last row is true by construction because the extractive writer
has no refusal path, and the run record labels it that way. Log:
`eval/probe-set-baseline-2026-12-27.log`.

**What it establishes.** The checker's weakness is concentrated in the two categories that
need meaning rather than shared words, entity swaps and negations, at a sample four times
the size of the audit that first showed it. It also gives every later comparison in the
review's order of work a fixed denominator.

**Next.** Span selection with an explicit NONE, measured on this set against the extractive
baseline, which is the review's step two.

## D79. The selector stand-in is dominated by refusing everything, so the checker comes first (2026-12-27, round 50)

**Context.** D77 adopted the review's order of work: probe set, then span selection with NONE,
then a three-way writer comparison, then the checker by residual category.

**Measured.** A deterministic stand-in for the selector (hybrid retrieval, a quantile score
threshold, the shipped checker) on the 153-probe set. At the only cut that answers anything:
60 answered, 24 correct, 36 unsupported, coverage 0.39. A selector that refuses everything
scores 113/153 = 0.739 at zero coverage, higher than the extractive baseline's 64/153. Log:
`eval/span-selector-2026-12-27.log`.

**Choice.** Do not build the model selector yet, and do not report selector correctness without
coverage. The frontier is flat at zero coverage because 16 of 40 supported probes are refused
on retrieval order and 34 of 73 transformation probes are accepted by the checker.

**Why this departs from the review's order.** The review put the selector second, before
improving the checker. On this pipeline the selector's answer rate is decided by the two
components around it, so measuring it now would measure them. Improving the checker by
residual category, the review's step four, is what moves the frontier, and the selector is
re-measured after it.

**What would change the order back.** A model selector that reads the claim and the candidate
spans together, rather than ranking by similarity, could beat retrieval order on the supported
probes. That needs a model this sandbox does not have, and it is the first thing to try when
one is reachable.

## D80. An entity the quote does not name, and the positive of a prohibition, are both contradictions (2026-12-27, round 51)

**Context.** The frozen probe set (D78) put the checker's worst categories at entity swaps
6/30 and negations 0/12, which are 36 of its 89 failures.

**Choice.** Two narrow checks. A claim that names a domain term the quote never names, while
the quote names a different term of the same kind, is contradicted, unless the claim also names
the quote's own term, which makes it a narrowing rather than a swap. And a claim that states the
positive of a prohibition is contradicted, firing only when the claim reuses two or more of the
words the quote negates.

**Measured.** Probe set 64/153 to 82/153 (entity 6 to 18, negation 0 to 6, supported unchanged
at 40/40). Audits 12/12 unchanged, 10/12 to 11/12, 15/20 to 17/20. Faithfulness, the
wrong-citation probe and its control unchanged. Tests 148. Log:
`eval/checker-entity-negation-2026-12-27.log`.

**A fixture bug fixed in the same round.** Four of the thirty wrong-entity probes were
unaltered copies of their quotes, because the generator's swap sometimes changed nothing. The
generator now skips those and the probe file was regenerated; before and after are both measured
on the corrected set.

**What is left.** Half of each category: a swap inside a sentence that names several entities,
and a prohibition paraphrased rather than repeated. Both need the meaning of a sentence, which
is the model-backed check the review deferred until this point.

## D81. A sentence is about its first entity, and the model-backed check stays unmeasured (2026-12-27, round 52)

**Context.** D80 left half of each of the checker's two worst categories open, and the review's
next step is a model-backed check. No model is reachable from this sandbox: no Ollama endpoint,
no model file, no API key.

**Choice.** Record the model row as unmeasured rather than estimated, and take the one
rule-only gain still available: a claim whose first domain term differs from the quote's, with
neither containing the other and the claim's term absent from the quote, has changed the subject
even when it names the quote's term later.

**Measured.** Probe set 82/153 to 89/153 (entity 18/30 to 25/30); audits unchanged at 12/12,
11/12, 17/20; supported 40/40. Log: `eval/checker-first-term-2026-12-27.log`.

**Rejected in the same round.** A window rule for negation paraphrases took negations 6/12 to
11/12 but cost supported probes 40/40 to 37/40 and both audit sets. A rule that gains five and
loses five, three on the control, is not a gain.

**What is left.** 9 dropped conditions, 4 inverted ratios, 5 entity swaps, 6 negations, and the
40 missing-evidence probes the extractive writer cannot refuse. Every one needs the meaning of a
sentence. The model-backed check is the only thing that closes them, and it needs a model path.

## D82. Five dropped-condition probes were fragments, and the model row is plumbing-complete (2026-12-27, round 53)

**Context.** The dropped-condition category was 12/21, but six of the nine accepted probes were
not claims: removing the condition left sentences ending in "is", "has" or "and".

**Choice.** Fix the generator rather than the checker: a dropped-condition probe must be at
least five words and must not end in a function word. The set was regenerated to 148 probes,
hash `a6515530ebc0`, with dropped conditions 21 to 16.

**Measured.** Shipped pipeline 87/148 = 0.588 on the corrected set, against 89/153 = 0.582 on
the set with fragments. The audits, faithfulness and the wrong-citation probe are unchanged.
Log: `eval/probe-set-corrected-2026-12-27.log`.

**And the model row.** Since no model is reachable, the row is made fillable instead of
estimated: an exporter writes the 108 claim probes as JSON Lines with the instruction and no
label, an importer reads one-word verdicts back into a fixture with per-category counts and an
interval, and a test runs the round trip end to end, including a synthetic all-SUPPORTED answer
that scores 39/108 and is cleaned up so a fake model result cannot be committed.

**What this unblocks.** One notebook run on a free GPU fills the row, and the comparison against
87/148 becomes mechanical.

## D83. The last two probe categories were mostly garbled, and the model row has a runner (2026-12-27, round 54)

**Context.** Inverted ratios (6/10) and negations (6/12) were the remaining rule-only gaps. Reading
the accepted probes showed that most were not claims: the ratio transform matched verb phrases and
the negation transform deleted the negator outright.

**Choice.** Constrain both generators rather than add rules. A ratio probe needs a clean "A
divided by B" of short noun phrases with no verb; a negation probe replaces the negator with a
positive quantifier and carries the same guard as dropped-condition probes. Set regenerated to 146
probes, hash `7889e89aaa52`.

**Measured.** 88/146 = 0.603 on the corrected set, inverted ratios 7/8, supported 40/40. No
checker rule shipped: both candidates failed the control, one measured this round and one in D81.
Log: `eval/probe-generators-tightened-2026-12-27.log`.

**And the runner.** `scripts/model_row_kaggle.py` asks an Ollama or transformers model for one word
per claim at temperature 0 and writes verdicts the importer accepts; `notebooks/model-row.md` is
the five cells that run it on a free GPU and commit the fixture back. No key needed.

**What is left.** The six remaining negation probes and five entity swaps need the meaning of a
sentence. The model row is the only instrument that closes them, and it is one notebook away.

## D84. Automatic topic-level depth does not beat the majority class, so it becomes a user choice (2026-12-27, round 55)

**Context.** D76 adopted the review's depth-band experiment and its condition: keep automatic
topic-level depth only if it beats simple baselines on held-out topics.

**Ran.** `scripts/measure_emphasis.py`, with criteria written into
`fixtures/heldout/emphasis_labels_v2.json` before labelling, 25 new topics held out, cut points
fitted on the 12 original labels and frozen before scoring.

**Result.** Majority class 0.560 exact, composite 0.400, page count 0.400, block count 0.320; the
composite's Spearman correlation with the labels is 0.10. It does not beat the baseline. Log:
`eval/emphasis-experiment-2026-12-27.log`.

**Decision, taken from the review's own wording.** Remove automatic topic-level depth prediction
and let the user choose the depth. The composite becomes a diagnostic, in the same way the
composite emphasis score was demoted in D57.

**Why the code change is not in this commit.** The composite still runs in the pipeline, and the
call sites need mapping before the behaviour changes: `band_for_topic` feeds the eval, the store
holds bands frozen at ingest, and the renderer reads them. A rushed edit across those three would
be worse than a documented intent carried one round. The next round does it with the call sites
listed.

**What would reopen it.** A feature that beats the majority class on these 25 topics. Nothing in
the current feature set does: extract counts, formula density and page span are all measured and
all fail.

**Implemented (round 56).** Depth is now the student's: `run_section(..., depth=...)`, `--depth` on the
CLI, and `DEFAULT_DEPTH_BAND = "standard"` when they have not chosen. The measured band is still
computed and returned as `measured_depth_band` / `measured_depth_reason`, so nothing is hidden, it
just no longer sets the length. On section 3.1 the three paths print 6 lines (default), 9 (chosen
deep) and 4 (chosen brief), with the measured band reported as standard in all three. The eval now
prints the shipped default beside the measurement: the default agrees with the twelve labels on
6/12 (0.5) against the measurement's 4/12 (0.333). Both numbers are in the same block, because a
choice scoring higher than a prediction is not a better predictor and should not read as one.

## D85. The model row is filled with a 1.5B CPU model, and it is not a candidate checker (2026-12-27, round 57)

**Context.** D81 left the model-backed contradiction check unmeasured because this sandbox has no
Ollama endpoint, no model file and no API key. The fill path was built and tested regardless.

**What changed.** `llama-cpp-python` installs from a CPU wheel here and a quantised GGUF downloads in
seconds, so the row can be filled locally: `scripts/model_row_local.py` runs the same prompts the
notebook would, resumably, and writes the same JSON Lines the importer reads. Model: Qwen2.5-1.5B-
Instruct Q4_K_M, temperature 0, grammar constrained to the three verdict words, seed 0. 106 probes in
132 s.

**Result.** 53/106 = 0.500 (Wilson 0.41 to 0.59) against the rules' 88/106 = 0.830 on the same 106.
Per category: supported 40/40 both; dropped_condition 10 rule vs 0 model; wrong_entity 25 vs 0;
negation 6 vs 5; inverted_ratio 7 vs 8. Log: `eval/model-row-local-2026-12-27.log`.

**Decision.** The 1.5B model is not a candidate checker and is not adopted as a second opinion. It
adds one caught case over the rules and 53 false accepts. The row stays in the repository as a floor
and as proof the path works; the 7B on a GPU remains the configuration worth measuring, and this row
does not stand in for it.

**What would reopen it.** A 7B-class model on a GPU scoring above 88/106 on this probe set, or above
the rules on the two categories where the small model collapses (entity swaps, dropped conditions).

## D86. A quantifier flip is a contradiction, and the rule is fenced to keep the supported set intact (2026-12-27, round 58)

**Context.** Negation probes were 6/12. Reading them showed the claim carries no negator: the quote's
"no" became "some" or "always" in the claim, which asserts the existence the quote denies.

**Rule.** Quote negates a term (negator plus a content word within three words); claim carries a
positive quantifier (some, always, all, every, any, each, both) within six words of that same term in
the claim; verdict contradicted. Two guards, each from a failure: a claim identical to its quote never
flips, and the quantifier must sit near the term in the claim rather than near the quote's negator.

**Result.** Negation 6/12 to 12/12, claim probes 88/106 to 94/106 (0.830 to 0.887), all probes
88/146 to 94/146 (0.603 to 0.644). Supported 40/40, bad-citation control 10/10, wrong-citation probe
25/25 and the three audits 12/12, 11/12, 17/20 all unchanged. Log:
`eval/quantifier-polarity-2026-12-27.log`.

**Rejected version.** Without the self-quote guard the rule gained 6 and lost 1 on the supported set;
the probe set showed only the gain. The supported set is the control that caught it, which is why
every rule in this project is now measured against it before adoption.

**What would reopen it.** A supported or control case that the rule rejects, or a negation probe it
still accepts.

## D87. An entity swap is a contradiction, against a closed set of twelve structures (2026-12-27, round 59)

**Context.** wrong_entity was 25/30: the claim names a different structure than the quote with the
rest of the sentence identical.

**Rule.** Closed set of the note's structures, matched longest-first; a claim naming one the quote
does not, where the quote names one the claim does not, and the two overlap by at least 0.6 stemmed-
word Jaccard, is contradicted. The overlap guard stops a long claim from being failed for mentioning
a structure.

**Result.** wrong_entity 25/30 to 30/30; claim probes 94/106 to 99/106 (0.934); all probes 94/146 to
99/146 (0.678). Supported 40/40, control 10/10, wrong-citation 25/25, audits 12/12, 11/12, 17/20,
faithfulness all unchanged. Log: `eval/entity-swap-2026-12-27.log`.

**Limit, stated in the source and the log.** The set has twelve structures; a swap to anything outside
it is invisible, and the probe set contains no such case. The 30/30 is about this vocabulary.

**What would reopen it.** A supported or control case the rule rejects, or an entity-swap probe
outside the set.

## D88. A truncated quote that drops its qualifier is insufficient evidence (2026-12-27, round 60)

**Context.** dropped_condition was 10/16. All six failures are the quote with a clause cut out, and
the cut clause carried the bound ("at least floor(log2 n)", "at most twice log2 of n plus one").

**Rule.** If the claim's words form a subsequence of the quote's (deletion preserves order) and the
recovered cut contains a condition word or a number, the verdict is INSUFFICIENT: the claim asserts
more than the quote states. Not CONTRADICTED, because the claim is broader than its evidence rather
than opposed to it.

**Result.** dropped_condition 10/16 to 16/16; claim probes 99/106 to 105/106 (0.991); all probes
99/146 to 105/146 (0.719). Supported 40/40, extractive 17/17 with nothing withheld, naive 14/17 then
17/17, bad-citation 25/25 with control 10/10, audits unchanged. Log:
`eval/dropped-condition-2026-12-27.log`.

**Positive control.** The extractive writer copies spans whole, so every line it emits is a full
quote; if this rule fired on the shipped writer, the 17/17 would break. It does not.

**What is left on the claim probes.** One inverted_ratio case out of eight. The 40 missing_evidence
probes are the writer's row: the extractive writer cannot refuse, and refusal rate is what the 7B
model row is for.

**Two guards, added after the first version broke four existing tests.** (a) The check now runs last,
before the coverage check, so a more specific rule (prohibition, condition) speaks first; before, it
answered INSUFFICIENT where CONTRADICTED was correct. (b) A cut introduced by because, since, so, as,
which, that or whereby is ignored, because dropping a reason narrows a claim rather than broadening
it: "The cost does not grow with n" is fully supported by a quote that adds "because no scanning is
required". Both were caught by tests from earlier rounds; the probe set rose either way.

## D89. The probe set is exhausted as a measure of the checker; the audits are the estimate (2026-12-27, round 61)

**Context.** The last accepted claim probe was a bound stated the other way: "at most floor(log2 n)"
against a quote saying "at least".

**Rule.** Recover every bound with the expression it governs; if the claim and the quote bound the
same expression in opposite directions, contradicted. A claim keeping one of two bounds is left alone,
because that narrows rather than reverses.

**Result.** inverted_ratio 7/8 to 8/8; claim probes 105/106 to 106/106; all probes 105/146 to
106/146 (0.726). Supported 40/40, control 10/10, extractive 17/17 with nothing withheld, audits
unchanged. Log: `eval/bound-direction-2026-12-27.log`.

**Decision.** Stop treating the probe set as evidence of generalisation. Five consecutive rounds wrote
rules while reading its individual failures; a perfect score on it means the set is exhausted, not that
the checker is right. The independent estimate is the three audits, 12/12, 11/12, 17/20, and the 17/20
is the number to quote.

**Where effort goes next.** The 40 missing_evidence probes are 0/40 and no checker rule can move them:
the extractive writer copies spans and cannot refuse. That row is the generative writer's, and the
refusal rate against the hosted run is the number the project exists to report.

**What would reopen it.** A new probe family generated without reading the checker, or a writer that
can refuse, either of which gives the checker something it has not been tuned against.

## D90. The checker scores 13/30 on a family it was not written against, and that is the number to trust (2026-12-27, round 61)

**Context.** D89 recorded that `probes_v1.json` is exhausted as a measure. A checker cannot be judged
only on cases its rules were written from.

**Ran.** `scripts/make_probe_family_v2.py`: 30 probes whose claim is the quote plus a condition the
quote never mentions ("provided the tree stays balanced"), generated from the source text with the
transformation defined before any rule was read, plus 10 untouched controls. Scored by
`scripts/measure_family_v2.py`.

**Result.** added_condition 13/30 = 0.433 (0.27 to 0.61); control 10/10. Log:
`eval/family-v2-baseline-2026-12-27.log`.

**What it means.** 106/106 on the tuned set and 13/30 on this one are the same checker on the same day.
The gap is the estimate of how much of five rounds of rules was fitting, and it is large. The earlier
rules are not wrong: each fixed a failure that is still fixed, and each is gated on the supported set,
the control and the extractive writer. What is missing is a general rule for a claim that is narrower
than its quote through a condition.

**Next.** Add that rule, measured against this family, with a third family (condition swapped rather
than added) held back so the next measurement is again untuned.

**Standing consequence.** Every future checker claim is reported against both sets. A single number
from a set rules were written from will not be quoted again on its own.

## D91. A condition the quote does not state makes a claim insufficient, and the held-out family is the evidence (2026-12-27, round 62)

**Context.** D90 measured the checker at 13/30 on `family_v2` while it scored 106/106 on the set its
rules came from.

**Rule.** A condition marker the claim carries and the quote does not (when, if, unless, provided,
assuming, only when, but only, as long as, given that, except, whereas, only if), with at least 0.6
stemmed-word overlap between the two texts, is INSUFFICIENT. Runs last, after every more specific
finding.

**Held-out discipline.** `family_v3` (condition swapped, 15 probes, 8 controls) was generated from the
source text before the rule was written, with the transformation fixed in the script.

**Result.** `family_v2` 13/30 to 26/30; `family_v3` 12/15 to 15/15; both controls intact; tuned set
still 106/106; extractive 17/17 with nothing withheld; bad-citation 25/25 with control 10/10; audits
12/12, 11/12, 17/20 unchanged. Log: `eval/added-condition-rule-2026-12-27.log`.

**Why it counts.** A rule scoring well on the family it was written against proves nothing; `family_v3`
was never used to shape it and moved from 12/15 to 15/15. That is the first rule in this project with
evidence of generalising. The sample is small (15 probes), and the claim is limited to condition swaps.

**Next.** Read the four remaining `family_v2` failures; the 40 missing_evidence probes remain the
writer's row. Every future rule gets a family generated before it is written.

## D92. The added-condition guard measures recall against the quote, not Jaccard of the pair (2026-12-27, round 63)

**Context.** Four `family_v2` cases carried the marker and were still accepted: each attached a long
condition to a short quote, and Jaccard overlap of the pair fell below the 0.6 threshold even though
the claim restated the quote completely.

**Change.** The guard now measures |claim ∩ quote| / |quote| (stemmed) with a 0.8 threshold: how much
of the quote the claim restates. That is the question the guard was always asking.

**Held-out discipline.** `family_v4` (number changed: O(1) to O(n), log2 to log3, twice to three
times; 24 probes, 8 controls) was generated before the change.

**Result.** `family_v2` 26/30 to 30/30; `family_v3` 15/15 unchanged; `family_v4` 22/24 unchanged;
`probes_v1` 106/106 with supported 40/40; extractive 17/17 with nothing withheld; bad-citation 25/25
with control 10/10; audits 12/12, 11/12, 17/20. Log: `eval/overlap-guard-2026-12-27.log`.

**Reading of the held-out result.** No regression, not a gain: a guard fix inside an existing rule
should not move an unrelated family, and the control half is what would have caught a loosening that
began refusing correct claims.

**Next.** The two remaining `family_v4` failures (a changed quantity accepted). Generate a fifth family
before writing any rule for them.

## D93. A logarithm's base is part of the quantity, and the next gap is antonym flips (2026-12-27, round 64)

**Context.** The last two `family_v4` failures change log2 to log3 with every other word identical.

**Rule.** Bases are recovered from log tokens in both texts; if the claim's bases and the quote's are
disjoint and the claim restates the quote (recall 0.8), the claim is contradicted. Keeping the quote's
base and adding another is not a swap.

**Held-out discipline.** `family_v5` (antonym flip: grows to shrinks, before to after; 10 probes, 8
controls) was generated before the rule.

**Result.** `family_v4` 22/24 to 24/24; `family_v5` 4/10 unchanged; `family_v2` 30/30, `family_v3`
15/15, `probes_v1` 106/106 with supported 40/40; extractive 17/17 with nothing withheld; bad-citation
25/25 with control 10/10; audits unchanged. Log: `eval/log-base-2026-12-27.log`.

**Reading.** The held-out family did not move, correctly: the rule is about logarithms. It also shows
the next gap without any tuning in between, which is the point of generating families ahead: the
checker accepts 6 of 10 claims that state the opposite direction to their quote.

**Next.** An antonym-flip rule, judged on `family_v5`, with a sixth family generated first.

## D94. Reversed opposites are caught by comparing balances, and causal swaps are the next gap (2026-12-27, round 65)

**Context.** Six of ten `family_v5` probes were accepted: the claim shares every word with the quote
except one, which is replaced by its opposite.

**Rule.** For each curated pair of opposites, compare the balance (count of the first minus count of the
second) between claim and quote. A difference is a contradiction. Balance rather than presence is what
catches a quote containing both words where the claim swapped one: "smaller in the left subtree ...
larger in the right" became "larger ... and larger", balance 0 to -2.

**Held-out discipline.** `family_v6` (causal swap: because becomes despite; 9 probes, 8 controls) was
generated before the rule.

**Result.** `family_v5` 4/10 to 10/10; `family_v6` 0/9 unchanged; v2 30/30, v3 15/15, v4 24/24,
`probes_v1` 106/106 with supported 40/40; extractive 17/17 with nothing withheld; bad-citation 25/25
with control 10/10; audits unchanged. Log: `eval/antonym-flip-2026-12-27.log`.

**Next gap, measured before any rule exists.** The checker accepts every causal swap: 0/9 on
`family_v6`, the worst number any family has produced. A claim that says "because" where the quote says
"despite" reverses the claim with the same words in the same order, and nothing looks at connectives.

**Limit.** The pairs are curated, so an opposite outside the list is invisible, in the same way the
entity set is closed.

## D95. A swapped causal connective is a contradiction; named algorithms are the next gap (2026-12-27, round 66)

**Context.** `family_v6` scored 0/9: every causal swap accepted, because nothing in the verifier looked
at connectives.

**Rule.** Causal versus contrastive connectives compared between claim and quote (because/despite,
because/although, since/despite, so that/although, therefore/nevertheless), with recall 0.8 against the
quote. If the quote uses one and the claim the other, contradicted.

**Held-out discipline.** `family_v7` (named algorithm or traversal swapped: mergesort to quicksort,
pre-order to post-order, depth-first to breadth-first; 5 probes, 8 controls) was generated first.

**Result.** `family_v6` 0/9 to 9/9; `family_v7` 0/5 unchanged; `family_v5` 10/10; v2 30/30, v3 15/15,
v4 24/24; `probes_v1` 106/106 with supported 40/40; extractive 17/17 with nothing withheld;
bad-citation 25/25 with control 10/10; audits unchanged. Log: `eval/connective-flip-2026-12-27.log`.

**Next gap.** Named algorithms and traversals are a closed vocabulary the entity rule does not cover
(`ENTITY_TERMS` holds structures, not algorithms), so every named swap is accepted: 0/5.

**Limit.** Both vocabularies are curated lists; a swap outside them is invisible, which is now the
recurring shape of the checker's blind spots and should be stated wherever the numbers are.

## D96. A substituted algorithm is caught by counting group members; side swaps are the next gap (2026-12-27, round 67)

**Context.** `family_v7` was 0/5. One case had no new name at all: the claim repeated post-order where
the quote had pre-order, so a "new name" test would have missed it.

**Rule.** Within groups of mutually exclusive names (the three traversals, depth-first/breadth-first,
mergesort/quicksort, insertion/selection sort, binary/linear search), a member whose count rises while
another falls, inside a claim that restates the quote (recall 0.8), is a substitution and the claim is
contradicted. A claim that only names fewer members loses counts without gaining any and is left alone.

**Held-out discipline.** `family_v8` (side swap: left subtree to right subtree, head to tail, parent to
child, root to leaf; 11 probes, 8 controls) generated first.

**Result.** `family_v7` 0/5 to 5/5; `family_v8` 1/11 unchanged; `family_v6` 9/9, `family_v5` 10/10,
v2 30/30, v3 15/15, v4 24/24; `probes_v1` 106/106 with supported 40/40; extractive 17/17 with nothing
withheld; bad-citation 25/25 with control 10/10; audits unchanged. Log:
`eval/algorithm-swap-2026-12-27.log`.

**Next gap.** Ten of eleven side swaps are accepted: the structure rule catches a whole structure being
replaced and misses the two sides of one being exchanged.

## D97. The two sides of one structure join the substitution vocabulary; the ninth family is 0/26 (2026-12-27, round 68)

**Change.** Side pairs (left/right subtree, left/right child, head/tail, parent/child, root/leaf) join
`ALGORITHM_GROUPS`, so the existing count-based substitution rule covers them.

**Held-out discipline.** `family_v9` (confused terms: height/depth, key/value, node/edge, subtree/path;
26 probes, 8 controls) generated before the change.

**Result.** `family_v8` 1/11 to 11/11; `family_v9` 0/26 unchanged; v7 5/5, v6 9/9; `probes_v1` 106/106
with supported 40/40; extractive 17/17 with nothing withheld; bad-citation 25/25 with control 10/10;
audits unchanged. Log: `eval/side-swap-2026-12-27.log`.

**Pattern.** Eight held-out families, eight vocabularies added, a new gap found every time. The ninth is
0/26, the largest yet, and it is the evidence going to the design review for the question of whether the
next rounds should keep adding lists or move to the writer's refusal row (still 0/40).

## D98. The next four rounds go to the writer's refusal row, and the curated vocabularies are frozen (2026-12-27, round 68)

**How the decision was taken.** The user's standing instruction is to take design decisions to his
ChatGPT as reviewer ("Ask gpt and work tirelessly"), so the question went there: keep adding curated
vocabularies to the rule checker, or move to the writer's refusal row? Verbatim answer saved at
`critique/2026-12-27-writer-vs-lists.md`; conversation
https://chatgpt.com/c/6b3108c2-b560-83e9-a6be-cf6809cf5768.

**Its decision.** Move to the writer's refusal row. Freeze the eight existing vocabularies, keep the
0/26 family visible as a known limitation, prioritise the missing-evidence refusal path, evaluate the
actual target writer, and justify any future rule addition with blind testing and ablation.

**Its reason, in its own framing.** "You have demonstrated that once you know a category of error
exists, you can build a rule to detect it. You have not demonstrated that your checker can reliably
identify errors belonging to unknown categories." And the question to ask instead is "at a fixed level
of useful syllabus coverage, which architecture minimizes unsupported claims accepted into the final
notes", because a writer that refuses everything scores perfectly on refusal and is useless.

**Its acceptance thresholds** (its words: engineering targets, not established benchmarks):
correct refusal at least 38/40 on the missing-evidence probes; correct generation at least 36/40 on 40
matched answerable controls; rules must cut unsupported claims by at least 20% relative for at most 2
percentage points of extra false rejection; replicated across at least two independently evaluated
course units. "A 20% relative reduction from five errors to four is not persuasive evidence by itself."

**Its methodological correction, which applies to this project's own method.** Pre-generated is not the
same as held-out: if the transformation or examples were seen while writing the rule, the result shows
transformation-specific generalisation, not generalisation to unknown semantic errors. It asks for
three reported categories: regression tests, transformation-aware tests, and blind semantic tests
generated independently. The 17/20 audit is the closest thing to the third and is too small.

**Applied as follows.**
1. The refusal path is the deliverable for the next four rounds. `missing_evidence` at 0/40 is the row
   that gets the work, with matched answerable controls frozen before the writer changes.
2. No new curated vocabulary unless it passes the ablation thresholds above. The eight stand as they
   are; the 0/26 confused-term family stays visible and unfixed.
3. If the target 7B cannot be reached from here, the row is reported unmeasured rather than filled
   with a different model's number. A 1.5B CPU substitute is already recorded as a floor (D85) and is
   not a stand-in.

**What would make me stop.** If four rounds of writer work leave the refusal row unmeasurable for lack
of a model, that is the finding to report, not a reason to substitute another model or to return to
adding lists. If the writer measures well and the ablation shows the rules add nothing, the rules get
retired rather than extended.

## D99. The refusal row is frozen and measured: 40/40 refusal and 40/40 acceptance on a 1.5B CPU floor (2026-12-27, round 69)

**Per D98**, the next rounds belong to the writer's refusal row, with matched answerable controls frozen
before the writer changes.

**Frozen set.** `fixtures/probes/refusal_set.json`, hash `41b8f13a909d`: 40 requirements the notes do
not answer and 40 they do. Both halves carry the same kind of evidence, a deterministic top-three span
retrieval, so a writer cannot score by noticing that one half got its own quote.

**Measurement.** `scripts/measure_refusal.py`, one grammar-constrained word per row, temperature 0,
resumable and flushed per row. Model: Qwen2.5-1.5B-Instruct Q4_K_M on CPU through llama.cpp.

**Result.** correct refusal 40/40 (0.91 to 1.00); correct acceptance 40/40 (0.91 to 1.00). Both clear
the review's targets of 38/40 and 36/40. Log: `eval/refusal-row-2026-12-27.log`.

**What it establishes.** The sufficiency decision is separable from the checker, measurable on a frozen
set, and a small model clears both halves instead of collapsing to a degenerate strategy (refuse
everything would be 40/0).

**What it does not.** The task is a two-way judgement over given evidence, which is easier than writing
the line. 40/40 on both halves says the decision is easy for this model, not that the system is safe. The
review's generation threshold (36/40 correct generation on the answerable controls) needs a writer that
emits text and is not measured yet. The target 7B remains unmeasured and this row is labelled a floor.

**Next.** The three-way outcome path: the writer proposes a line, the checker verifies it, and the result
is kept, repaired or refused, with all three counted on these 80 rows.

## D100. Three-way outcomes on the frozen rows: kept 15/40, and the cause is instruction-following (2026-12-27, round 70)

**Ran.** `scripts/measure_outcomes.py` over the same 80 frozen rows: the writer writes a line, the line is
given the excerpt sentence it leans on as its quote, the shipped checker decides keep or withhold.

**Result.** On the 40 unanswerable rows: refused 40. On the 40 answerable rows: kept 15, withheld 25.
Generation 15/40 against the review's 36/40 target. Model: Qwen2.5-1.5B-Instruct Q4_K_M on CPU.
Log: `eval/refusal-outcomes-2026-12-27.log`.

**Cause, from the rows.** 37 of 40 outputs are more than one sentence despite the instruction, 17 carry a
preamble ("To revise the notes, I'll..."). Three outputs are a single sentence and all three were kept.
The checker's verdicts were 15 supported, 22 contradicted, 3 insufficient. So this row measures a 1.5B
model's inability to follow a format instruction, not its judgement about evidence, which was 40/40 on
the same rows last round.

**Two limits in the measurement itself.** (1) The quote is assigned by a word-overlap heuristic rather
than chosen by the writer, so some contradictions are the heuristic's fault; the writer must emit its own
quote next. (2) `stop` and a token cap do not enforce one line, so the parser must take the first
sentence and drop the preamble before scoring.

**What it establishes.** The path runs end to end on frozen rows with a countable outcome per row, and the
answerable half is where the cost is, as the review predicted. It does not establish that the checker is
too strict: every well-formed output was kept.

**Next.** Writer emits its own quote and one line; parser takes the first sentence; then re-measure the
same frozen rows so the two numbers are comparable.

## D101. The harness was half the gap: kept 15/40 to 30/40 with the model unchanged, and a second parser change rejected (2026-12-27, round 71)

**Change.** The writer is asked for `LINE:` and `QUOTE:` in one reply; the parser takes the first real
sentence and drops a preamble; the model's own quote is used when it appears verbatim in the evidence,
with the word-overlap heuristic as fallback. Rows, checker, set (`41b8f13a909d`) and model unchanged.

**Result.** kept 15/40 to 30/40, withheld 25 to 10, against a target of 36/40. Of the 10 withheld: 5
contradicted, 5 insufficient. Only 14 of 40 replies carried a quote that appears verbatim in the evidence;
the other 26 fell back to the heuristic. Log: `eval/refusal-outcomes-v2-2026-12-27.log`.

**Rejected change.** A second parser rule (a reply that quotes instead of writing a line has still produced
a usable line, so keep the quotation) scored 27/40 on the same stored replies, three worse than the parser
it was meant to improve. Rejected on its number; `scripts/reparse_outcomes.py` keeps the experiment free and
repeatable from stored replies.

**What it means.** The harness accounted for half the gap and the rest is the model: a 1.5B on CPU now sits
six rows from a target written for a 7B, and every remaining failure is the model's (a verbatim citation
two times in three is beyond it). The row needs a model that copies and formats reliably, which is the 7B.

**Next.** No more harness changes without a measured reason. The remaining levers are the model, or the
review's ablation (writer alone, writer plus refusal, writer plus checker, both) on the same frozen rows.

## D102. The ablation: refusal carries the row, the checker is a 25% tax for redundancy (2026-12-27, round 72)

**Ran.** The review's four configurations on the same 80 frozen rows, with 40 forced generations on the
unanswerable half (a writer not allowed to decline) so A and B could be scored.

| Configuration | Answerable kept (of 40) | Unsupported kept (of 40) |
| --- | --- | --- |
| A writer alone | 40 | 40 |
| B writer + checker | 30 | 1 |
| C writer + refusal | 40 | 0 |
| D writer + refusal + checker | 30 | 0 |

Log: `eval/ablation-2026-12-27.log`; summary `runs/ablation-summary.json`.

**Findings.** Refusal removes all 40 unsupported lines and costs nothing on this set. The checker catches
39 of 40 forced unsupported lines (0.975), which is real redundancy, but it withholds 10 of 40 answerable
rows (25% false rejection) against the review's tolerance of at most 2 percentage points.

**Decision.** Refusal is the primary safeguard; the checker is redundancy against a writer that will not
decline, and at this model quality its cost is twelve times the tolerance. The rules are not retired: 39 of
40 caught is not nothing and a better writer may produce failures refusal misses. But no further rule work
until a writer exists whose false-rejection cost is measured and acceptable.

**The one false accept, p129.** A line inventing a disjoint sparse table, accepted because the quote shares
the vocabulary of the sentence's second half. The checker never asks whether the line's subject appears in
the evidence; refusal already prevents this case, which is why the ablation matters more than another rule.

**Next.** Report the ablation; the remaining lever is the model (7B) or a subject-coverage check, and the
latter is a rule, so it waits for a writer that does not already refuse correctly.

## D103. The ten withheld rows are five model failures and five parser shapes; the parser is not tuned further (2026-12-27, round 73)

**Ran.** Read all ten answerable rows the checker withheld in the ablation (D102), then tried a
marker-aware parser on the same stored replies.

**Classification.** p019, p038, p039: both markers on one line, so marker text ended up inside the line.
p027, p029: the model answered with a table of contents. p028, p030, p032, p033, p035: a QUOTE line with
no LINE. None is the checker being too strict about evidence.

**Result.** marker-aware parser 24/40 kept; round-71b variant 27/40; shipped round-71 parser 30/40. The two
alternatives are rejected. Log: `eval/parser-variants-2026-12-27.log`.

**Decision.** Stop tuning the parser against this set. Three defensible parsers rank 30/27/24 in an order
none of the reasoning predicted, which means the 40 rows can rank variants but can no longer say which
parser is right. The ablation's 10/40 false-rejection figure stands as an upper bound that includes five
harness losses, and it is labelled that way wherever it is quoted.

**Next.** A fresh answerable set generated the same way and never used to choose a parser, if the writer row
is still where the work is. That is the probe-family discipline applied to the writer's harness.

## D104. A fresh answerable set scores 16/19, and one false rejection was a rule bug (2026-12-27, round 74)

**Ran.** A new answerable set built from the eight families' untouched control sentences, which no writer,
parser or prompt decision has touched: `fixtures/probes/writer_fresh.json`, hash `d4557e9ac22b`, 19 rows,
each answerable by construction (its source span is in the evidence). Run once with the shipped harness.

**Result.** kept 16/19 = 0.842 (0.62 to 0.94), withheld 3. The tuned 40-row set scored 30/40 = 0.750 with the
same harness, so the tuned set was not inflating the number. Both are below the 36/40 target.
Log: `eval/writer-fresh-2026-12-27.log`.

**Rule bug found and fixed.** The withheld rows were lines that are exactly the first sentence of a
two-sentence quote, refused because the dropped-condition rule (D88) treated the missing second sentence as a
cut and found "if" in it. A claim that matches a sentence of the quote exactly is not a truncation; the rule
now returns early. 15 to 16 kept, every other set and the eval unchanged.

**Second guard held back.** The same bug exists in the older conditions rule. Its guard takes the fresh set to
19/19 with every other set unchanged, but the full eval did not finish inside the run window, so it is not
shipped: written to `patches/2026-12-27-sentence-guards.patch`, pinned by an xfail test. Round 75 applies it,
runs the eval, and ships or rejects it on that control.

**Why this matters more than the number.** Two rules were refusing correct lines because of where a sentence
ended. Neither was visible from the tuned set, where quotes are single sentences by construction. A fresh set
of well-formed quotes found both in one round.

## D105. The second sentence guard passes every control and ships; the answerable half reads 19/19 (2026-12-27, round 75)

**Applied.** The conditions rule now skips when the claim matches a sentence of the quote exactly, so a
condition belonging to another sentence is not read as one the claim dropped.

**Controls, all unchanged:** extractive 17/17 with nothing withheld, naive 14/17 then 17/17, bad-citation
probe 25/25 with control 10/10, checker audits 17/20, 11/12, 12/12, tuned probe set 106/146, families v2
40/40, v5 18/18, v9 8/34. Suite 202 passing, no xfail left. Log:
`eval/sentence-guard-shipped-2026-12-27.log`.

**Result on the writer row.** fresh answerable set 16/19 to 19/19 (interval 0.83 to 1.00).

**How much this is worth.** Two rules written months apart in this project both refused a correct line for
where its sentence ended, and neither was visible on a set whose quotes are single sentences by
construction. That is a real find and the first time the writer's rows exposed a checker bug.

**What it is not.** Nineteen rows is a small sample; the set is small because only nineteen control sentences
were found verbatim inside one ingested span; and both guards were written after seeing this set's failures,
so the set is now tuned as well. The claim is limited to: 16/19 to 19/19 on a set now used twice, with every
other control intact. A third fresh set is what would confirm it, and the review's own standard (report
regression, transformation-aware and blind tests separately) says this number belongs in the second category,
not the third.

## D106. RESULTS.md is generated from the run files, and generating it found a stored interval that belonged to the wrong row (2026-12-27, round 76)

**Change.** `scripts/make_results.py` reads `runs/*.json`, `runs/*.jsonl` and the fixture hashes and emits
`RESULTS.md`: the writer row, the ablation, the checker's tuned set and held-out families, and a section on
what is not measured. Nothing in it is typed by hand, and intervals are recomputed from the counts rather than
read from a file.

**Bug found by the first run of it.** The tuned probe set's stored `overall.interval` read `[0.193, 0.68]` for
106/146. `scripts/measure_probes.py` printed the model row after computing that interval and reassigned
`lo`/`hi` for every model category it printed, so the pipeline's interval was written from the model's last
category (negation, 5/12). Fixed: the pipeline interval is captured under its own name, the file now stores
`[0.649, 0.792]`, and a test pins it.

**Why this mattered.** The wrong interval had been sitting in the artefact since round 57 and was copied into
no message only because I quoted the printed line rather than the file. A number in a file that contradicts its
own counts is exactly the failure a generated results page is for.

**Standing.** `RESULTS.md` is the single page a reader or a successor should trust; README keeps the
per-change table, LOOP-STATE keeps the working state, and both must agree with it.

## D107. RESULTS.md read as a stranger: two rows that were not evidence, and the run files a clone cannot see (2026-12-27, round 77)

**Ran.** Cloned the repo clean, installed from `requirements.txt` into a fresh virtualenv, then read
`RESULTS.md` as a stranger and checked every number against the file it says it comes from.

**Four things tripped a stranger, worst first.**

1. **The fresh-set row printed `len(rows)` twice.** Once as "19 rows written", once as "19 verified". The
   verified count was never computed, so the page would have said 19/19 whatever the checker decided. The row
   now reads the stored outcome column.
2. **`runs/` is gitignored, and the generator silently degraded.** On a clean clone `make_results.py` wrote a
   page with no checker row, no families, an empty ablation and "no rows" for the refusal decision, and exited
   0. It now names every missing input on the page and exits 2.
3. **The ablation table printed `-`** for the two answerable cells the summary file does not carry, which reads
   as a zero. It now prints *not stored* and points at D102, which reports those two counts from the same run.
4. **The suite was red on a clean clone:** 13 failed, 190 passed, and every failure was a missing run file
   rather than a defect in the code. The tests now skip with the command that produces the file, and
   `tests/test_published_evidence_reproduces.py` recomputes the committed run files on every run.

**The re-run.** The 1.5B model turned out to be reachable from a fresh sandbox: a prebuilt CPU wheel for
llama.cpp plus the Q4_K_M GGUF, generation greedy (temperature 0.0, seed 0). `scripts/measure_writer_fresh.py`
re-executed all 19 fresh rows from scratch: **kept 19/19 = 1.000 (0.83 to 1.00)**, the same number D105
reported, now read from a stored outcome column that is in the repo.

**Also corrected.** README said "97 tests" and SCORECARD "140 passed"; the suite collects 213.

**What is still not in the repo.** The 80-row refusal run, the tuned 40-row outcomes and the ablation. The page
labels them missing and cites their logs; reproducing them is the next round, at about 12 seconds a generation.

**Round 77, continued.** The 80-row refusal run was reproduced the same way, from scratch, on the same fresh
sandbox: refusal 40/40 = 1.000 (0.91 to 1.00) on the rows the notes do not answer, acceptance 40/40 = 1.000
(0.91 to 1.00) on the rows they do, against the review's targets of 38/40 and 36/40. Identical to D99.
`runs/refusal-decisions.jsonl` is committed, so the writer row's first line is now repo-backed.

## D108. The writer runs reproduced on a fresh sandbox, and two numbers moved (2026-12-27, round 78)

**Ran.** The remaining three writer runs, from scratch, on the same 1.5B Q4_K_M model with greedy decoding
(temperature 0.0, seed 0), in a sandbox that had none of the original run files: the tuned 40-row answerable
set, the 80-row refusal set (round 77) and the 40 forced generations for the ablation.

**Reproduced exactly.** Fresh answerable set 19/19 = 1.000 (0.83-1.00). Refusal set: refusal 40/40 = 1.000
(0.91-1.00) on the rows the notes do not answer, acceptance 40/40 = 1.000 (0.91-1.00) on the rows they do.
Every family and the checker's 106/146 reproduced category for category in round 77.

**Two numbers moved, both in the direction the sentence guards predict.**

| Row | D101/D102 recorded | Re-run | Why |
| --- | --- | --- | --- |
| tuned answerable half, kept | 30/40 = 0.750 | **31/40 = 0.775** (0.62-0.88) | D101's run predates the two sentence guards; a guard that accepts a claim matching a sentence of a longer quote can only add kept lines |
| forced unsupported lines the checker catches | 39/40 | **37/40** | same cause: two forced lines now match a sentence of their quote and are accepted |

Neither is a regression: no line that was accepted became refused, and the refused-half numbers are identical.
But it means the tuned 30/40 quoted since D101 was a pre-guard figure and RESULTS.md now carries the
post-guard one, labelled as such.

**What the run files can and cannot carry.** `measure_ablation.py` stores only the model name, the forced-row
count and the checker's withhold count. The four-configuration table (writer alone 40/40, plus checker 1/40,
plus refusal 0/40, both 0/40) exists only as D102's record and as the log, so RESULTS.md prints the withheld
count and says the table is not in the file rather than reprinting numbers from a decision entry. Tests now
assert the reproduced values and fail if they move again without an explanation.

**State.** Every row on RESULTS.md is now read from a file that is in the repo: refusal decisions, fresh and
tuned outcomes, the forced ablation, the checker, and all nine families. `make_results.py` exits 0 on a clean
clone. Suite: 205 passed, 8 skipped; the 8 need run files that are still only in the original sandbox
(`refusal-outcomes-v2b/v2c`, `refusal-outcomes.jsonl` and its summary, `parser-variants`).

## D109. The four configurations are computed, not restated, and the last run files are reproduced (2026-12-27, round 79)

**Change.** `measure_ablation.py` now writes the four-configuration table by reading the three stored runs
(`refusal-outcomes-v2.jsonl`, `ablation-forced.jsonl`, `refusal-decisions.jsonl`) instead of the page carrying
D102's prose. No new generation is involved: A is the writer producing a line for every row, B applies the
checker, C is the refusal run, D both. A bug in the first version of this: the unanswerable half's refusal
column was set to the count of refusals (40) rather than to the lines it kept (0), which would have printed a
refusal configuration keeping all 40 unsupported lines. Caught by reading the table before it was committed.

| Configuration | Answerable kept | Unsupported kept |
| --- | --- | --- |
| writer alone | 40/40 | 40/40 |
| writer + checker | 31/40 | 3/40 |
| writer + refusal | 40/40 | 0/40 |
| writer + refusal + checker | 31/40 | 0/40 |

The checker's false rejection is 9/40 = 22.5% of the answerable half, against 25% in D102; the forced-line
catch is 37/40 against D102's 39/40. Both moves are the two sentence guards, and the conclusion is unchanged:
refusal carries the row, the checker is a tax for redundancy at this writer quality.

**Reproduced.** The pre-fix 40-row outcome run (D100): kept 15/40, withheld 25/40, refused 40/40 on the
missing-evidence half, identical to the recorded run. Its summary and rows are now in the repo.

**The parser rejection changed its ground.** D101 rejected the alternative parser on 27/40 against the shipped
30/40. On the same stored replies, re-parsed with the checker as it now stands, the three parsers read 31/31/30
(D103's marker-aware variant was 24/40 and is now 30/40). The rejected parser is no longer worse; it ties. So
the rejection stands on D103's argument (three defensible parsers within a row of each other cannot choose) and
no longer on that parser being worse, and the test that guarded the old claim now guards the new one.

**State.** Every run file RESULTS.md reads is in the repo, the generator exits 0 on a clean clone, and the
suite is 213 passed with no skips: every stored number is now checked by a test that runs on a clone.

## D110. The 7B hole priced in hardware, and the first blind family measured (2026-12-27, round 80)

**The 7B, priced.** "Needs a GPU" was never the real constraint. The measurement machine is one vCPU with
2.04 GB of RAM (`nproc`, `grep MemTotal /proc/meminfo`), the Qwen2.5-1.5B Q4_K_M file is 1.12 GB and the 7B
Q4_K_M is 4.68 GB across two shards. The 1.5B is therefore the largest model that fits, and the floor is a
hardware limit rather than a choice of quality. `scripts/measure_writer_fresh.py` already takes the model path
as its first argument, so an 8 GB machine closes this row with no code change. Both files and the commands that
report their sizes are in `fixtures/environment.json`, and RESULTS.md prints them instead of "no endpoint".

**The blind family.** Nine families were each written after a failure was known, which is why D98 calls them
transformation-aware. `scripts/make_blind_family.py` builds a tenth that is not: a corpus of four Wikipedia
articles (Recursion, Stack, Hash table, Quicksort; CC BY-SA, extracts committed in `fixtures/blind/corpus.txt`),
a fixed schedule of five transformations, and a seeded draw (seed 20261227). The generator, the corpus and the
resulting 40-probe set were committed as `a75c3d0` **before** the checker was run on it, and the script does not
import `src/`.

**Result: 33/40 = 0.825 (0.68 to 0.91).**

| Half | Correct |
| --- | --- |
| control (the sentence verbatim) | 20/20 |
| number changed | 4/4 |
| negation inserted | 4/4 |
| condition added | 3/4 |
| antonym flipped | 1/4 |
| entity swapped | 1/4 |

**What it says.** On wording nobody selected, the checker makes no false refusals at all (20/20) and catches
every number change and every negation. It fails on exactly the two categories whose rules are driven by the
curated vocabularies: the antonym rule fires on the pairs it was written with and not on `empty/full` or
`maximum/minimum` appearing in Wikipedia prose, and the entity rule does the same. That is the closed-vocabulary
limit the design review predicted, now measured on a set the rules were never fitted to, rather than argued from
the review's text.

**What it does not say.** The five transformation *categories* are still the five this project already knows;
a failure mode nobody has thought of cannot appear here. Twenty pairs is small, four probes per category is
smaller, and the corpus is encyclopedic prose rather than a computer-science textbook. This is the third
category of test the review asked for, at the smallest size that could be honest, not a claim that the checker
generalises.

**Next.** The vocabulary limit now has a number, so the choice is explicit: keep it as a measured limitation
(the review froze new vocabulary), or replace the two list-driven rules with an entailment check that does not
need a list. The second is a design change and goes to the reviewer before any code.

## D111. The reviewer's answer on the vocabulary limit: keep the rules, publish the number, and measure paraphrases next (2026-12-27, round 81)

**Asked.** The design question went to the user's ChatGPT as his standing instruction requires, with the blind
family's numbers and three options: keep the rules and disclose, replace them with a mechanically derived
polarity dictionary, or put a small local model in the verify path as a second opinion. Answer saved verbatim in
`critique/2026-12-27-blind-family-limitation.md` (conversation `6b314717-f944-83e8-9196-81cbcaf4208b`).

**Decision: option (a), keep the two list-driven rules and publish the measured limitation.** Its reasons:
a mechanically derived dictionary is still vocabulary-dependent, so it changes how the list is built without
removing the limit, and deriving it from the blind corpus would contaminate that corpus; a model in the verify
path would trade the project's actual advantage (deterministic, inspectable, no model judgement) for a new class
of semantic error, and belongs at most as a separately reported baseline.

**The strongest argument against it, which the reviewer gave itself:** the verifier knowingly misses 75% of the
tested antonym and entity contradictions, and for a study-notes tool that means a student can be handed a wrong
definition marked verified. So the review draws the distinction the page now has to keep: *passed the
deterministic checks* is not *verified semantically correct*, and the project may claim only the first.

**Its one correction to my question.** I wrote "eight closed held-out families" and listed seven scores. The
count is seven closed (v2-v8) and one frozen (v9). The question was wrong, not the repo; noted here so the
error is not carried forward.

**Next, by the review's instruction.** Freeze the checker and this benchmark, and spend the next evaluation round
on **valid paraphrases from unseen sources** rather than another contradiction family: how much semantic
variation does the checker accept before it starts refusing supported claims? That is a false-refusal
measurement on the other side of the ledger, and it is the number the review says must exist before any more
conservative replacement is designed.

## D112. The false-refusal half measured: 23 of 24 paraphrases accepted (2026-12-27, round 82)

**Why.** D111's instruction from the reviewer: before designing anything more conservative, measure how much
wording variation the checker accepts. blind1 measured the contradiction side (13/20 transformed claims refused);
nothing measured the other side.

**Built.** `scripts/make_paraphrase_family.py`: six Wikipedia articles that appear in neither the blind corpus nor
any earlier fixture (Sorting algorithm, Compiler, Interpreter, Garbage collection, Binary tree, Cache), a fixed
quota of eight rows per transformation drawn from its own seeded shuffle, and five transformations that preserve
meaning by construction (one-word synonym swap, digit to number word, leading hedge, possessive to of-phrase,
subordinate clause moved to the front). Committed as `c291fb9` before the measure script existed.

**Result: 23/24 accepted, a false-refusal rate of 1/24 = 4.2% (acceptance 0.80 to 0.99).**

| Transformation | Accepted |
| --- | --- |
| synonym swap | 8/8 |
| leading hedge ("In general, …") | 8/8 |
| possessive → of-phrase | 3/3 |
| digit → number word | 1/1 |
| subordinate clause moved to the front | 3/4 |

**What it says.** The checker tolerates light rewording almost completely; the single refusal is the only
transformation here that changes word order rather than a word. Read with D110, the checker is asymmetric in a
way worth stating plainly: it accepts unfamiliar *phrasing* and misses unfamiliar *contradictions* (antonym 1/4,
entity 1/4 on the blind family). That is the opposite of a conservative verifier and the opposite of a
permissive one, and it is exactly the behaviour the reviewer's warning describes: what the rules recognise is
vocabulary, not meaning.

**What it does not say.** These are light paraphrases. Nothing here tests a heavy rewrite (voice change, two
clauses merged, an explanation replaced by its consequence), so "the checker tolerates paraphrase" would be a
false generalisation from this set. The set is 24 rows, four transformations have fewer than eight, and
`number_word` reached one row because the corpus rarely carries a small integer.

**Two generator revisions, both before any measurement.** The first corpus (Linked list, Big O, Priority queue,
Dynamic programming) left three usable rows and mangled mathematics, so it was replaced; and the first selection
let each sentence take whichever transformation it could, which produced 31 of 40 rows as the leading hedge. Both
changes were committed before `measure_family_paraphrase1.py` existed, which is the property the pre-registration
rests on; the discarded corpus and its reason are recorded in the corpus file itself.

## D113. Structural rewrites are accepted too: 21/21 (2026-12-27, round 84)

**Why.** D112 measured light paraphrase only, and said so. The reviewer's point in D111 was that the paraphrase
question has to be answered before anything more conservative is designed, and a set of single-word edits does
not answer it.

**Built.** `scripts/make_paraphrase_heavy.py`: three transformations that change sentence structure while keeping
its meaning, drawn with a quota and a seed from the two corpora already committed, and committed as `b2da1e4`
before the measure script existed. A definition restated as "is defined as" or "refers to"; two adjacent
sentences merged with "and"; a because-clause turned into a so-clause.

**Result: 21/21 accepted, false-refusal rate 0% (acceptance 0.85 to 1.00).** definition 8/8, merge 8/8,
consequence 5/5.

**One transformation was dropped before any measurement.** Passive to active, rewritten by regular expression,
produced sentences like "The timing for this the write governs policy": broken grammar, not a paraphrase. Testing
the checker against broken claims would measure the wrong thing, so it was removed and the reason is in the
script.

**The finding, stated once.** With D110 and D112 this closes the question from both ends:

| Set | What it varies | Result |
| --- | --- | --- |
| blind1 | the relation between words (antonym, entity) in unseen wording | 13/20 transformed claims refused |
| paraphrase1 | one word or a small phrase, meaning kept | 23/24 accepted |
| paraphrase_heavy | sentence structure, meaning kept | 21/21 accepted |

The checker's failures are not about how far the wording moves. It accepts rewrites of every size that keep the
words, and misses contradictions that change the relation between them. That is one property, measured three
ways, and it is the vocabulary limit D110 named rather than a conservatism D112 could have been read as.

**Caveat.** Twenty-one rows, and the merges quote two sentences at once, which is a shape the pipeline rarely
produces; the consequence rows are five. This is a direction, not a rate.

## D114. Repairing a withheld line with the checker's reason takes the answerable half to 37/40 (2026-12-27, round 85)

**Why.** The writer row is the weakest published number: 31/40 kept on the tuned answerable set against the
review's 36/40 target, and the 1.5B is a hardware floor here (D110), so the improvement had to come from the
harness rather than a bigger model.

**Ran.** `scripts/measure_repair_frozen.py`: the nine rows the checker withheld are re-asked once, with the
checker's own refusal reason in the prompt, and the reply goes through the same parser and the same checker. The
31 kept rows are not re-generated, and the unanswerable half cannot move because the refusal path decides before
any generation.

**Result: 6 of 9 repaired. First pass 31/40, final 37/40**, above the review's 36/40 target on the same model, for
nine extra generations.

**What repaired and what did not.** The six that repaired were claims the checker refused for a reason the model
could act on: a reversed pair (p019, p039), a claim missing the quote's qualifiers (p030, p032, p033), a universal
where the quote hedges (p038). The three that did not are the two table-of-contents failures (p027, p029), where
the model answers with a list of headings whatever the prompt says, and p028, where the quote's own qualifiers
leave nothing for it to write.

**Caveats.** The tuned set has now been used for many rounds, so 37/40 is transformation-aware in the same sense
as everything else measured on it, and this is the first repair run: it needs a fresh answerable set before it is
called real. The repair prompt is generic (no per-row tuning), which is the only reason to believe it generalises.

**Decision.** Do not make it the default yet. It ships as an opt-in path with the measurement recorded here, and
the default stays single-pass until a fresh answerable set reproduces the gain. That is the same gate every rule
in this project passed: a set that did not shape the change.

## D115. The repair gain reproduces on a fresh answerable set: 13/20 to 18/20 (2026-12-28, round 87)

**Ran.** `answerable_fresh2` (hash `5b7d61b45a22`, twenty answerable requirements built mechanically from the two
external corpora, evidence = the paragraph, pre-registered as `7a58182` before any writer run): the shipped
single-pass path, then one repair attempt per withheld row with the checker's reason in the prompt, on the same
1.5B.

**Result: first pass 13/20, repaired 5 of 7, final 18/20.**

| | Tuned set (D114) | Fresh set (this) |
| --- | --- | --- |
| first pass kept | 31/40 = 0.775 | 13/20 = 0.650 |
| withheld | 9 | 7 |
| repaired | 6 | 5 |
| final kept | 37/40 = 0.925 | 18/20 = 0.900 |

The repair rate is the same on both (6 of 9, 5 of 7), and the fresh set starts lower because it is harder: whole
paragraphs as evidence and plain "state what the excerpt says about X" requirements, rather than the tuned set's
matched spans. The gain is therefore not an artefact of the set the repair was measured on the first time.

**Decision: repair becomes the default path.** The gain reproduces on a set that did not shape it, and the
unanswerable half cannot move because the refusal gate decides before any generation (D99, D102). The cost is one
extra generation per withheld row: 7 of 20 here, 9 of 40 on the tuned set.

**Caveats.** Twenty rows; the first pass on this set is a harder number than the tuned 31/40 and should not be
compared with it as if the sets were the same difficulty; and the repair prompt has now been run on two sets, so
it is no longer unseen, though nothing in it was changed between them.

## D116. Correction: the repair path D114 and D115 measured is already the shipped default (2026-12-28, round 88)

**What I got wrong.** D114 recorded the repair-with-the-checker's-reason experiment as a new path and decided it
"would ship as an opt-in"; D115 then "made it the default" as if that were a change. It is not. The pipeline has
repaired a withheld line this way since D53/D59: `verify_blocks` takes a `repair_fn`, calls it with the claim, the
span and the verdict, re-verifies the candidate, and falls back to the exact quote; `Settings.repair_attempt`
defaults to `"append"`; `OllamaWriter.repair_claim` writes the prompt that carries the rejection reason; and
`tests/test_repair_default.py` already pins the default. Nothing needed wiring, and no default changed.

**Why it happened, plainly.** I measured the mechanism from the measurement scripts rather than from the pipeline:
`scripts/measure_outcomes_v2.py` calls `verify_claim` directly, with no `repair_fn`, so every writer row this
project has published since round 70 is a *no-repair* number. The repair path exists one layer up, in the
orchestrator, and I never opened it before claiming the gain was new. The number the pipeline actually achieves
with repair on these sets has never been measured.

**What D114 and D115 still say, correctly.** The size of the gain, on two sets, with a repair prompt written for
the probe harness: frozen rows 31/40 to 37/40 (6 of 9 repaired), fresh rows 13/20 to 18/20 (5 of 7). Those are
measurements of a mechanism the repo already had, made through a different prompt than the shipped one, so they
are an estimate of the shipped path's headroom, not a description of it.

**What changes now.** No code change is made on the strength of this; the default stays as it was. The next round
measures the shipped prompt (`repair_claim`, style `append`) on the same two sets, so the repo can state what the
pipeline achieves rather than what a harness prompt achieves. Until then, README and RESULTS.md say the writer
rows are single-pass numbers and the repair path is shipped and measured only on 3.1-3.3 (D53/D59).

**The lesson worth keeping.** A measurement script that bypasses the pipeline measures the components it calls,
not the product. Every writer number in this repo is a `verify_claim` number; that was true before this round and
nobody had written it down.

## D117. The shipped repair prompt produces copies, not rewrites, on these sixteen rows (2026-12-28, round 89)

**Ran.** `scripts/measure_shipped_repair.py`: the shipped `OllamaWriter.repair_claim` (style `append`, unchanged)
called on the sixteen rows the shipped single-pass path withheld (nine from the frozen set, seven from
`answerable_fresh2`), with `repair_with_text` and `repair_with_quote` applied exactly as `verify_blocks` does.

**Result: 0 of 16 repaired by the model, 16 of 16 repaired by falling back to the exact quote, 0 still withheld.**

So the shipped path keeps every row: 40/40 on the frozen answerable half and 20/20 on the fresh set. What it keeps
them *as* is the problem: all sixteen become the evidence sentence verbatim, and the project's own copied-share
metric exists because that is not a written line. The two harness prompts measured in D114 and D115 produced
rewritten lines on 6 of 9 and 5 of 7 of the same rows; the shipped prompt produced none.

**Why, and the caveat that comes with it.** The candidates show the model echoing the rejection reason instead of
writing a line ("The line was rejected because it did not qualify the claim..."), so `repair_claim` finds nothing
usable and the quote fallback takes over. Two explanations are possible and this run cannot separate them: the
shipped prompt ends with an instruction in prose and no output skeleton, while the harness prompts ask for
`LINE:`/`QUOTE:` lines the 1.5B already follows; and this sandbox has no Ollama server, so the model was called
with a raw prompt rather than through the chat template the product uses. **The comparison is therefore between
two prompts under one call format, not between the product and a harness.** Whether the shipped prompt fares
better through the real chat path is unmeasured here and is the first thing to check before changing it.

**What this means for the writer row.** Every published writer number is single-pass (D116). With the shipped
repair the kept count is perfect and the copied share rises by exactly the number of withheld rows, which is why
"kept 40/40" is not a better product result than "kept 31/40 with nine withheld". The honest reporting is the
pair, and RESULTS.md should carry both once the chat-path comparison exists.

**Next.** Ask the reviewer which repair prompt should ship, with these two numbers and the call-format caveat, or
run the comparison through a real chat template here if one can be built from the GGUF's metadata.

## D118. Through the model's own chat template the shipped repair prompt is still a copy machine (2026-12-28, round 89)

**Ran.** D117 measured the shipped repair prompt on a raw prompt and found 0 of 16 model repairs. The obvious
confound was the missing chat template, so the same sixteen rows were re-run with Qwen2.5's ChatML template
rendered from the GGUF's own metadata, which is how the product's Ollama call presents the prompt.

**Result with the template: 2 of 16 repaired by the model, 14 of 16 by the quote fallback, 0 still withheld.** And
the two "model" repairs are not rewrites: both are the model echoing code text from the evidence
("Change: merge_sort(A): if length(A) <= 1 return A..."), which happens to verify. So the effective number is 0 of
16 genuine rewrites, against 11 of 16 for the two harness prompts measured in D114 and D115 (6 of 9 and 5 of 7).

**The comparison is no longer ambiguous.** Under the product's own call format the shipped repair prompt produces
verbatim copies; the harness prompt produces lines the checker accepts as written. The likely cause is visible in
the prompt: it asks the model to "change as little as possible" and add a clause, with no output skeleton, and a
1.5B model responds by repeating the evidence or the rejection reason rather than editing.

**The pair that has to travel together.** With the shipped repair the writer row reads **40/40 kept, 16 of them
verbatim copies of the evidence sentence**; without repair it reads **31/40 kept with nine withheld** (frozen), and
**20/20 with seven copies** against **13/20 with seven withheld** (fresh). The first looks perfect and is not
better: a copied line is not a written line, and this project already tracks the copied share for that reason.

**Decision.** Replace the shipped repair prompt with the harness one (ask for a corrected line that the evidence
supports, in the `LINE:`/`QUOTE:` shape this model follows), keep the quote fallback, and measure it on both sets
with the full eval before it ships. Not done in this round: a prompt change to the product path needs the eval, and
the eval needs a run of its own.

## D119. The repair prompt change ships: 12 of 16 rewrites instead of 2, every control unchanged (2026-12-28, round 90)

**Changed.** `OllamaWriter.repair_claim`, style `append`: the instruction now names the output line explicitly
("Answer with one line in exactly this shape and nothing else: LINE: the corrected sentence ...") instead of
asking the model to change as little as possible. The reason and the rejected line stay in the prompt, the
`REFUSE:` escape stays, the quote fallback stays, and `NOTES_REPAIR_ATTEMPT=quote` still restores the old path.
The parser now takes a `LINE:` prefixed line when there is one.

**Measured on the same sixteen withheld rows, through the model's own chat template:**

| | Old prompt (D118) | New prompt |
| --- | --- | --- |
| frozen, repaired by the model | 2/9 (both echoing code text) | **5/9** |
| frozen, quote fallback | 7 | 4 |
| fresh, repaired by the model | 0/7 | **7/7** |
| fresh, quote fallback | 7 | 0 |
| genuine rewrites | 0 of 16 | **12 of 16** |

**Full eval, every control unchanged:** extractive 17/17 first pass and 0 repaired; naive writer 14/17 with 3
repaired to 17/17; bad-citation 25/25 with control 10/10; checker audits 17/20, 11/12, 12/12; probes 106/146 with
missing_evidence 0/40; blind1 33/40; paraphrase1 23/24; paraphrase_heavy 21/21; refusal 40/40 both ways; suite 225
passing.

**The pair, restated with the new prompt.** The writer row now reads: **frozen 40/40 kept, 4 of them verbatim
copies** (was 16) and **fresh 20/20 kept, 0 copies** (was 7), against the single-pass **31/40 with nine withheld**
and **13/20 with seven withheld**. The kept count is unchanged because the quote fallback always rescues the row;
what changed is how many of those kept rows are written rather than copied, which is the number that was actually
wrong.

## D120. The prompt-shape comparison is confounded and ships nothing (2026-12-28, round 92)

**Asked.** Round 90 showed this model follows an explicit output skeleton where it ignored prose, which is why the
repair prompt changed. The obvious next question is whether the first-pass prompt has the same problem.

**Ran.** `scripts/measure_prompt_shape.py`: the shipped one-line prompt (prose rules, bullet ending in `[E<n>]`)
on the first ten rows of `answerable_fresh2`, in file order, compared with the harness prompt's result on the same
ten rows.

**Result: shipped prompt 1/10 kept, harness prompt 7/10 kept.**

**Why that number cannot be used.** The two sides are not verified the same way. The harness path lets the model
choose its quote and verifies the line against that quote; the shipped path's line was verified here against the
row's own source sentence, because the script did not resolve the `[E<n>]` citation the model wrote. So part of the
seven-to-one gap is the citation plumbing, not the prompt. A comparison whose two arms are scored by different
rules cannot decide a prompt change, and this one does not.

**Decision.** Nothing ships on this. The next measurement resolves the shipped line's `[E<n>]` citation to the
evidence line it names and verifies against that, which makes the two arms symmetric; only then is the number
comparable. Recorded rather than discarded, because the 1/10 is a real signal that the shipped first-pass prompt
may be weak, and because the confound is the kind that would have made a shipped change look justified.

**Cost note.** One row is about 60 seconds of generation plus a 30-second model load on this machine, so a
twenty-row two-arm comparison is roughly forty minutes: it needs two rounds, or a machine with more than one vCPU.

## D121. Symmetric, the shipped first-pass prompt keeps 0 of 9 rows where the skeleton keeps 7 of 10 (2026-12-28, round 93)

**Fixed the confound from D120.** The shipped arm was malformed, not just scored differently: the prompt tells the
model to end the line with the evidence line it came from as `[E<n>]`, but the script handed it an unlabelled
paragraph, so the model was asked to cite labels that did not exist. It now labels the evidence sentences
`[E1]...[En]` and resolves the model's citation to the sentence it names; a reply with no citation is counted as
uncited rather than as a refusal.

**Result on the first nine rows of `answerable_fresh2` (the tenth did not finish inside the round):** shipped prose
prompt **0 of 9 kept**, 4 of 9 replies carried no citation at all; harness `LINE:`/`QUOTE:` prompt **7 of 10 kept**
on the same rows. Both arms now resolve a citation and verify the line against the sentence it names, so the
comparison is between prompt shapes, not scoring rules.

**What it says.** The prose prompt asks for a bullet with a word ceiling and a rule list; this model answers with
sentences that do not match the sentence they cite. The skeleton prompt asks for two labelled lines; the model
follows it, and the quote it names usually supports the line. The same effect that made the repair prompt change
ship in D119 shows up in the first pass, and larger.

**Why nothing shipped this round.** The skeleton needs the `QUOTE:` line wired into the probe path: `write_one`
resolves spans through the `[E<n>]` labels in the evidence block, and a reply that names its own quote has no
`[E<n>]` to resolve. That is a parser and caller change, not a prompt string, and it needs the full eval behind it.
Recorded with the numbers so the next round starts from a measurement rather than from an impression.

**Sample.** Nine rows, one arm; ten rows for the other. Enough to justify the change, not enough to call it a rate.

## D122. The skeleton variant ships as a variant, with the quote resolved to its span (2026-12-28, round 94)

**Added.** `PROMPT_VARIANTS` gains `"skeleton"`. Its one-line prompt asks for `LINE:` and `QUOTE:` with the
labelled evidence, and `write_one` resolves the model's quote to the span that contains it instead of looking for
an `[E<n>]` label. A quote that matches no span is recorded as uncited rather than accepted; the `[E<n>]` path is
unchanged for the other five variants.

**Why this shape.** D121 measured the prose prompt at 0 of 9 kept (4 of 9 replies uncited) against the skeleton's
7 of 10 on the same rows, once both arms resolved a citation. The model follows a labelled two-line skeleton and
ignores a prose rule list; the repair prompt change in D119 was the same finding on the repair side.

**Controls, all unchanged:** extractive 17/17 first pass, 0 repaired; naive 14/17 with 3 repaired to 17/17;
bad-citation 25/25 with control 10/10; retrieval and graph rows unchanged; suite 230 passing.

**What it is not.** Not the default. The variant changes the one-line probe path, not the section task, so nothing
the product writes for a user changes yet. Making it the section-task default is a separate measurement on the
section prompt, and that prompt has a different job (several lines, a depth budget, an `[E<n>]` citation per line).

**Tests.** `tests/test_skeleton_variant.py` pins the prompt shape, the quote-to-span resolution, the uncited path,
and the parser's tolerance of extra lines; `tests/test_prompt_variants.py` now records the six variants and exempts
the skeleton from the `[E<n>]` assertion for the reason above.

## D123. The section prompt: the prose arm produces no cited line at all, the skeleton five (2026-12-28, round 95)

**Why.** D121 measured the one-line probe path; the section task is what a user receives, and it asks for several
lines in one call, so it needed its own measurement.

**Ran.** `scripts/measure_section_prompt.py` on sections 3.1, 3.2 and 3.3, same retrieved spans, same checker, both
prompts, one sample each.

| Arm | Kept | Withheld | Copied | Uncited |
| --- | --- | --- | --- | --- |
| shipped prose section prompt | 0 | 0 | 0 | 17 |
| skeleton (LINE/QUOTE pairs) | 5 | 6 | 2 | 4 |

**What it says.** The prose section prompt asks for bullets ending in `[E<n>]` and this model writes bullets with no
citation at all on all three sections, so every line is dropped as uncited before the checker sees it. The skeleton
gets citations but a third of its cited lines still fail, and 2 of the 5 kept lines are the evidence sentence
verbatim.

**Two parser fixes this round, both found by looking at the reply.** The model writes `LINE 1:` as often as `LINE:`,
and it copies the `[E1]` label into the quote it names; the first version of the parser matched neither and read
every pair as nothing, which would have reported both arms at zero.

**Not shipped.** Three sections, one sample each, and the skeleton's own numbers are poor: 5 kept of 15 produced.
The honest next step is more sections and the word ceiling the notes use, not a default change on five lines.

**Also worth noting.** This does not contradict the published 11/19 local-model number: that run used the one-line
per-requirement path, not the section prompt, so the two measure different prompts.

## D124. The section comparison is complete, and it stays a measured limitation rather than a default change (2026-12-28, round 96)

**Scope.** The book's second half is three sections (3.1, 3.2, 3.3), so the round-95 comparison already covered
every section the eval writes. Nothing was extended; what was missing was the decision and the reporting.

| Arm | Kept | Withheld | Copied | Uncited | Copied share of kept |
| --- | --- | --- | --- | --- | --- |
| shipped prose section prompt | 0 | 0 | 0 | 17 | - |
| skeleton (LINE/QUOTE pairs) | 5 | 6 | 2 | 4 | 40% |

**Decision: the skeleton does not become the default.** It keeps five lines where prose keeps none, which sounds
decisive until the numbers are read as a rate: five lines across three sections, two of them verbatim copies, from a
15-line attempt. The project's rule for shipping a prompt change was "keeps more lines and the copied share is not
worse"; with the prose arm at zero kept there is no share to compare, so the rule does not license the change, and
five lines is not a sample to set a product default on.

**What does change: the README says it.** A reader choosing the local writer now learns that the shipped section
prompt produces no cited line at all with this model, and that the skeleton variant produces five, two of them
copies. That is the honest description of the local writer's section task, and it is more useful than a default
nobody has measured at scale.

**Why this is the right place to stop.** The local writer is a floor by hardware (D110) and is not the shipped
writer: `run_section` defaults to the extractive writer, and the ollama path is opt-in. Spending more rounds
tuning prompts for a 1.5B that cannot cite reliably on this machine is not the highest-value work; making the
limitation legible is.

## D125. What actually fits: a 3B at Q2_K loads, a 3B at Q4 and a 7B at Q2_K do not (2026-12-28, round 99)

**The question.** D110 priced the 7B as a hardware limit. The useful follow-up is whether any larger-than-1.5B model
fits at all, since a bigger model is the one change that could move the writer row without more prompt work.

**Measured, by file size against the machine's 1.73 GB of available memory (`free -m`):**

| Model | File size | Fits |
| --- | --- | --- |
| Qwen2.5-1.5B-Instruct Q4_K_M (the floor used all along) | 1.12 GB | yes |
| Qwen2.5-3B-Instruct Q2_K | 1.38 GB | **yes: loads and generates** (24 tokens in 6.9 s) |
| Qwen2.5-3B-Instruct Q4_K_M | 2.10 GB | no |
| Qwen2.5-7B-Instruct Q2_K | 3.02 GB | no |

So the floor is not a single model: a 3B at Q2_K fits where a 3B at Q4 does not, and the trade is parameters against
precision rather than parameters alone.

**The head-to-head is not finished, and it is not a result.** Three of the twenty fresh rows ran on the 3B before the
round ended: 1 kept, against the 1.5B's 2 on the same three rows. Three rows say nothing, and a row on the 3B now
costs more than a 112-second slice on one vCPU, so finishing it needs either one row per run or more cores.

**Decision.** The published writer rows stay on the 1.5B. The 3B at Q2_K is reachable, slower, and on three rows no
better; the measurement is recorded so a later round can finish it from `runs/answerable-fresh2-single-3bq2k.jsonl`
rather than start again, and so nobody re-derives the size table.

**What this changes in the README's claim.** Nothing yet. "The 7B is a hardware limit" stands and is now joined by a
measured sentence about what does fit, which is the honest form of the same fact.

## D126. The 7B row made runnable by someone else, and the loop wound down (2026-12-28, round 100)

**Why.** D110 and D125 left one number behind hardware: the same writer measurements on a 7B, which is 4.68 GB against
this machine's 2.04 GB of RAM. A number that is missing because of a GPU is a number somebody else can produce in an
afternoon, so the last round of the loop turns it into an artifact rather than a note in a decisions file.

**Changed.** Three pieces, each small enough to test without a GPU.

* `scripts/gpu_7b_row.py`: download the two official Qwen2.5-7B-Instruct Q4_K_M shards (3.99 GB and 0.69 GB, resumed
  with a Range request), then run the three writer measurements through the shipped harness and regenerate
  `RESULTS.md`. `--check` prints what the run needs and what the machine has; `--model` points it at any GGUF, which
  is how it was tested; `--only` and `--limit` make a run fit inside a 30-minute session.
* `--tag` on `measure_outcomes_v2.py` and `measure_writer_fresh.py`, the same flag `measure_repair_fresh2.py` took in
  round 99, so a second model's rows land beside the first instead of resuming into them.
* A block in `scripts/make_results.py` that prints the larger-model table when the tagged files exist and one stated
  line when they do not. It is not in `INPUTS`: a GPU is not a missing input, it is a machine this project does not
  have, and the page says so rather than marking a row missing.

**Tested here, with the 1.5B standing in for the 7B.** `--check` on this box reports 2.1 GB of RAM and no
`nvidia-smi`; the Hugging Face shard answers a Range request with `206` and a total of 3,993,201,344 bytes; one row of
the tuned set ran through `gpu_7b_row.py --model /tmp/models/qwen1.5b.gguf --tag standin --limit 1` in 19 s, wrote
`runs/refusal-outcomes-v2-standin.jsonl`, and exited 0; a second invocation with the same arguments ran the next row
instead of repeating the first, which is the resume behaviour a cut-off run depends on; and both page states render,
with `tests/test_larger_model_row.py` pinning them.

**Untested, and only a GPU can test it.** The 4.68 GB download end to end, the CUDA build of `llama-cpp-python`, the
wall clock (about 15 minutes on a T4 is an estimate from token counts, not a measurement), and whether the 7B's
verdicts differ from the 1.5B's. Those are named in the script's docstring and in the report that hands it over.

**Also this round.** `HANDOVER.md`: one page for a reader with five minutes, the claims with their files, what the
project cannot claim, the three times the loop caught itself, the numbers to check first, and the one thing only the
user can supply (real notebook pages, since every fixture here is synthetic). Every number in it was re-read from the
stored run files while writing it, which is how one thing got labelled properly: 21 of 31 copied is the single-pass
tuned row in `runs/refusal-outcomes-v2.jsonl`, and 40/40 kept with 16 copies is the shipped repair path before D119,
a different measurement of a different code path. Written without the label, the two read as one row contradicting
itself.

## D127. A family generated by the model instead of by the checker's author: 11 of 16, and the misses are the vocabulary limit again (2026-12-28, round 101)

**Why.** `RESULTS.md` listed "the checker on a family generated without reading the checker: none exists yet" as
unmeasured. Every earlier family was written by someone who had read `src/`, which is why D98 calls them
transformation-aware. The one way to move that without a second person is to move the generator out of the
author's hands.

**Built.** `fixtures/blind/corpus_model1.txt` is two Wikipedia articles this repository has never been measured on
(Breadth-first search, Dynamic programming, MediaWiki API, CC BY-SA 4.0). `scripts/make_model_family.py` takes
eight sentences from them by a seeded draw and asks the 1.5B for two claims per sentence: a faithful restatement
(expected accepted) and a rewrite with exactly one factual detail changed (expected refused). The set was
committed at df5d525 with hash `efaa7aecf925` before `scripts/measure_family_model1.py` was ever run on it.

**Found, and it is not a good number.** 11 of 16 correct. The faithful arm is 7/8 accepted (one false rejection);
the altered arm is 4/8 caught, so the checker accepts half of the distortions this model invents.

| Row | The change the model made | Checker |
| --- | --- | --- |
| m02 | "present depth" to "next depth level" | accepted |
| m04 | "discrete solution" to "continuous solution" | accepted |
| m08 | "shortest path" to "longest path" | accepted |
| m05 | none, it only appended "thesis." | accepted |
| m07 | a faithful restatement, reworded | refused |

**What that says.** Three of the four misses are single-word semantic changes the rules have no vocabulary for,
which is the same closed-vocabulary limit blind1, paraphrase1 and paraphrase_heavy measured from three other
directions (D110 to D113). It is not a new failure mode; it is the known one arriving from a generator that was
never shown the checker. The fourth miss is a generator failure rather than a checker failure: the model did not
change anything, so there was nothing to catch. The false rejection is a legitimate restatement refused, which is
the cost the other side pays.

**What it does not close.** The claims were written by the same 1.5B that writes the notes, and the prompt asking
for "one changed factual detail" is still the author's sentence. `RESULTS.md` now says exactly that: the letter of
the row is closed, its point is not, and a family from someone with no access to this repository remains the only
thing that closes it properly.

**Rule kept.** Nothing was changed in response to this measurement. A rule that caught "next depth level" or
"longest path" would be new curated vocabulary, which the design review froze, and the alternative on the table is
still the reviewer's: disclose the limit and let the refusal path carry the safety.

## D128. The 7B on a real GPU machine: 15 of 19 kept, and every kept line is a copy (2026-12-28, rounds 102-103)

**How it ran.** His Kaggle account (djp177, already signed in), a private notebook, GPU T4 x2 session with internet
on. The GPU itself could not be used: `llama-cpp-python` 0.3.38 has no wheel for the image's CUDA 13 and its source
build fails there, and the prebuilt wheel index does not carry the version this project pins. Per the owner's
instruction the model ran on the box's CPU instead, with a CPU-only build of the same library version:
Qwen2.5-7B-Instruct Q4_K_M, 4 vCPU, 32.9 GB RAM, 1 h 15 m of generation for the fresh and fresh2 sets. The same
harness, prompts, parser and checker as every other writer row; nothing was changed for the run.

**The row.** Fresh answerable set, 19 rows: kept 15/19 = 0.789, interval 0.57 to 0.91, and **15 of the 15 kept lines
are the source sentence copied verbatim**. Not one written line. The 1.5B on the same rows keeps 19/19 with 13
copies, so six written lines.

**What that means.** On this task, at this prompt, the larger model is not better; it is quieter and lazier. It
refuses four rows the 1.5B kept, and every row it does keep is a copy rather than a written line. The likely cause
is visible in the raw replies: the 7B loops on the `LINE:`/`QUOTE:` skeleton (`#QUOTE: ... #QUOTE: ...` repeated
until the token budget runs out), so the parser falls back to the quote. A bigger model following the format worse
than the smaller one is a prompt-engineering finding, not a model-quality finding, and it is the kind of thing that
only shows up when the row is actually run.

**A bug the run found in this repo.** `measure_outcomes_v2.py` read `argv[3]` as the row limit, so the first Kaggle
run passed `--tag 7bq4` and raised `invalid literal for int()` before loading the model: the tuned measurement never
ran, and nothing said so except an exit code. Fixed by picking positionals out by what they are (`positional()`),
with three tests, committed 10dd5cd.

**The fresh2 set, imported and hash-checked.** 20 rows, 13/20 kept, and 0 of the 13 kept lines are copies, so on
this set the 7B wrote every line it kept: none of the 13 is an exact copy, a prefix or even a substring of its
quote. The 1.5B's 13/20 on the same rows is the identical kept count, and its lines are not written either: 0 of
the 13 are word-for-word copies, and 11 of the 13 are the excerpt cut short at the 90-token generation limit rather
than a sentence. So the kept count is identical and neither model wrote clean sentences on this set; the 1.5B's
lines are extracts, the 7B's are rewrites. An earlier draft of this paragraph said the 1.5B had "7 copies" on this
set; that number was wrong, it came from the set's withheld count (7), and the rule that counts a copy (line equal
to quote word for word) gives 0 here because the truncated extracts are not equal to their quotes. The row file in
the repo was verified against the
Kaggle version by sha256 (`2acb937d…`), the same check as the fresh row.

**The tuned set, imported and hash-checked.** 40 rows: 31/40 kept, 28 of them copied verbatim, against the 1.5B's
31/40 with 21 copies. Identical kept count, seven more copies. Row file verified against the Kaggle version by
sha256 (`e888744c…`), 40 rows parsing, 31 kept.

**All three rows, side by side.** Tuned 40: 31 kept both, 7B copied 28 against the 1.5B's 21. Fresh 19: 7B 15 kept
with all 15 copied, 1.5B 19 with 13 copies. Fresh2 20: both 13 kept, 7B copied none, and the 1.5B's 13 are
cut-short extracts rather than written lines. So the kept count is the same
on two of the three sets and lower on the one where the 7B's looping cost it rows, and the copied share is higher on
two of three. The failure mode is the prompt skeleton, not the model, and the next thing to try is a prompt that
survives its looping. The comparison caveat stands in the page: the 1.5B rows ran on a different machine (one vCPU,
2.04 GB), so the pair measures model size across two machines rather than two models on one.

## D129. A stricter prompt changes nothing on the 7B: 9 of 14 kept in both arms, and neither arm copies (2026-12-28, round 106)

**Question.** D128 found the 7B repeating `#QUOTE:` until the token budget ran out, so the parser fell back to the
quote and the kept line was a copy. If that is the mechanism, a prompt that forbids repetition and stops at a blank
line should raise the kept count and lower the copied share. That is a cheap, decisive test.

**Set and arms, pre-registered before any run (9f22690).** `fixtures/probes/answerable_fresh3.json`: 14 rows built
mechanically from the model-family corpus, which the writer has never written from, hash `5406d4b3d4e2`. Arm one is
the shipped prompt, unchanged, no stop sequence, 90 tokens. Arm two is the same two-line shape with "do not repeat
either line", an explicit WITHHOLD escape, and `stop=["\n\n"]` at 60 tokens. Both scored by `verify_claim` under one
rule (D120).

**Result, 7B Q4_K_M, CPU-only build, 4 vCPU, 28 generations in 1156 s:**

| Arm | Kept | Copied verbatim | Interval |
| --- | --- | --- | --- |
| shipped prompt | 9/14 = 0.643 | 0 | 0.39 to 0.84 |
| strict prompt | 9/14 = 0.643 | 0 | 0.39 to 0.84 |

**Reading.** The strict prompt moves nothing: same kept count, same zero copies. Two things follow, and the second
is the more interesting. First, the prompt is not the lever for the 7B's kept count, so the "next thing to try" that
D128 named has been tried and failed, and it should stop being described as the next thing. Second, **neither arm
copied a single line on this set**, so the copying D128 measured on the tuned and fresh sets is set-specific rather
than a property of the model at this prompt: on unseen prose from a corpus it has never written from, the 7B writes
every line it keeps.

**Caveat that stays with the number.** Fourteen rows give an interval of 0.39 to 0.84, so "identical" here means the
two arms agreed row for row on this set, not that a prompt difference is excluded in general. What is excluded is an
improvement large enough to see in fourteen rows.

**Two failures before the measurement, both operational, both fixed.** Version 4 died because the model in
`/kaggle/temp` is wiped when the session ends, so the notebook now downloads it explicitly with
`gpu_7b_row.py --download-only` (e498cd9). Version 5 was committed from a draft Kaggle had not synced, so the cell it
executed did not contain that download line; the fix is to wait for "Draft saved" and read the cell back before
committing. Neither failure wasted a measurement, and the second is a trap worth knowing: on Kaggle the editor state
and the committed draft are not the same thing.

**Evidence.** Summary imported byte-exact (`runs/strict-prompt-summary-7bq4.json`, sha `daf8e01c…`). The 28-row
detail file is `strict-prompt-7bq4.jsonl`, sha `c9e70f7a…`, stored in the Kaggle version output and not imported,
because the claim above is carried by the summary.

**The run reproduced itself, byte for byte.** A second run of the same notebook (version 6, 25 minutes 4 seconds
against the first's 25 minutes 30 seconds, 1144 s of generation against 1156 s) produced both files with identical
sha256 sums: `c9e70f7a…` for the 28 rows and `daf8e01c…` for the summary. Temperature 0 with a fixed seed should do
that, and now it is checked rather than assumed: the writer, the parser and the checker are deterministic on this
hardware, so a later difference between two runs is a difference in the code or the model, not in the sampling.

## D130. Every run paid 28% more wall clock than it needed to: eight threads on one vCPU (2026-12-30, round 107)

**Why it was never noticed.** `fixtures/environment.json` records one vCPU and 2.04 GB, and every measurement
script constructed its model with `n_threads=8`, which is four to eight times the number of cores. That number was
copied between scripts rather than chosen, and nothing in the pipeline reports wall clock as a result, so the cost
was invisible: each run simply took a little longer than it had to.

**Measured** (`scripts/measure_threads.py`, 1.5B Q4_K_M, the same 51-token generation at each thread count, the
model reloaded each time so load time is not hidden in the first run):

| Threads | Generate | Output |
| --- | --- | --- |
| 1 | 4.4 s | identical |
| 2 | 4.3 s | identical |
| 4 | 4.7 s | identical |
| 8 | 5.5 s | identical |

Eight threads is 1.28 times the fastest, and the generated text is byte-identical at every count (sha `7660df12…`).

**Changed.** All 13 scripts that hardcoded the count now use `n_threads=os.cpu_count() or 1`, so a run sizes itself
to the machine it is on: one thread here, four on the Kaggle box that ran the 7B rows.

**What this does not change.** No published number. The output is identical at every thread count, so the thread
count moves the clock and not the tokens; that is checked on one prompt, and it is the reason no row has to be
re-run. What it does change is every future local run: about a fifth off each row, which matters most for the 3B
head-to-head, where a row has never fitted inside one 112-second slice.

**The lesson, stated for the record.** A constant copied into thirteen files is not a configuration, it is a
rumour. The machine's own size was already written down in `fixtures/environment.json` and nothing read it.

## D131. A cut-short extract is not a copy: the copy rule stays exact (2026-12-30, round 108)

**What raised it.** Printing the 1.5B's copied share beside the 7B's on the fresh2 set turned up a wrong number in
D128 ("the 1.5B's 13/20 on the same rows with 7 copies"). 7 is that set's withheld count, not a copy count; the rule
the repo uses (a kept line is a copy when it equals its quote word for word) gives 0 of 13 for the 1.5B and 0 of 13
for the 7B on those rows. D128 is corrected in place.

**The measurement behind the 0.** Generation stops at 90 tokens (`max_tokens=90` in every writer arm), so a quote
longer than that returns cut short. On fresh2, 11 of the 1.5B's 13 kept lines are the excerpt cut short at that
limit and 0 are equal to their quote; the 7B's 13 are rewrites, with 0 exact copies, 0 prefixes and 0 substrings.
So on that set the 1.5B extracted and lost the tail, and the 7B wrote its lines. "Both kept 13, the 7B copied none"
stands, and the 1.5B did not write its lines either.

**The decision (owner, through the trusted channel, 2026-12-30).** Keep the exact-match rule. Do not count a
cut-short extract as a copy: it is not a written sentence, and counting it would overstate the 1.5B and move the 13
on the fresh set that the README sentence rests on. If the 90-token cut matters later, the honest route is a
separate column for truncated extracts, not a redefinition of copy.

**What the page says now.** `RESULTS.md` prints 1.5B kept, 1.5B copied, 7B kept and 7B copied side by side, with a
caveat under the table naming the 90-token cut, so a reader of the copied column cannot take it for a written-line
column. `scripts/make_results.py` generates it; the column is computed from the row files, never typed.

## D132. The 3B row is dropped at 11 of 20, and the size curve stays two points (2026-12-31, rounds 109-110)

**What was attempted.** D125 left three of the twenty fresh2 rows measured on Qwen2.5-3B-Instruct Q2_K and a note
that a row "costs more than a 112-second slice", so finishing it needed one row per run. D130's thread fix made each
row cheaper, so the row was resumed from `runs/answerable-fresh2-single-3bq2k.jsonl`, which the script appends to
and skips already-done rows in.

**What was measured before stopping.** Eleven of the twenty rows: 6 kept, 0 of them exact copies of their quote.
Eleven rows are not a result and none of them is published. The cost is the finding: 1.9 minutes per row on this
one-vCPU box, so the full twenty is about 40 minutes of this machine's CPU, not "more cores".

**The decision (owner, 2026-12-31).** Drop the row. A middle data point on a set that has already been used twice
does not change what an interviewer reads, and 40 minutes of this box is better spent keeping the repo airtight.
The eleven rows stay in `runs/answerable-fresh2-single-3bq2k.jsonl` under the partial label, so nobody re-derives
them, and nothing about the 3B enters RESULTS.md or the README. The published writer rows stay 1.5B (this box) and
7B (rented CPU), which is the comparison the page already makes.

**Where the time goes instead.** Clean-clone reproduction, README numbers matching the code, the live link, and the
weakest claim on the page made impossible to miss: the sixteen-prompt retrieval row. That row now carries its
sample provenance in the number cell itself ("16 prompts, of which 12 were authored after the first four-prompt
result was known"), the one-prompt margin over hybrid, the 16/16 any-page tie across all three modes, and the fact
that bge-m3 reproducing the table checks the index rather than a second corpus. SCORECARD and LOOP-STATE say the
same in their own words, so the caveat travels with the number wherever the number is quoted.

## D133. The README stopped stating a suite size, because the size moves (2027-01-01, round 111)

**The defect.** The quickstart said `python -m pytest -q  # 231 tests, no skips`. The suite is 236 at this head, so a
stranger who ran the command the README gave them saw a number the README disagreed with. Nothing measured it,
because the count is prose in a comment and no run file carries it; it drifted as tests were added for D128 to D132
and nothing noticed.

**The fix.** The comment now says "the whole suite, no skips; it prints its own count". The narrative in the
reproduction section keeps the historical fact it was making ("the suite was 231 tests at that run, not 52") and no
longer reads as a present-tense claim. This is D130's lesson in a different place: a number written into prose is a
rumour once something else owns it, and the thing that owns the suite's size is the test runner.

**What this is not.** Not a new guard. A test that asserted the README's number would have to run the suite inside
the suite, or count test functions by AST and get it wrong for the three parametrized files; neither is worth the
cost for a comment. If a later round wants the count on the page, the honest route is for `make_results.py` to print
it from a run of the suite, not for prose to remember it.

**The bar, re-measured at this head.** Fresh clone, `scripts/make_results.py --out` reproduces RESULTS.md byte for
byte, 236 tests pass, and the live link answers on /upload and /sample.

**Propagated, 2027-01-03 (round 112).** HANDOVER.md is the page a reader gives five minutes to, and its 7B bullet
still read "Fresh2 20: both kept 13, and the 7B copied none", which a reader can only take as the 1.5B having
written its lines there. It now says the 1.5B's 13 are not written lines either, 11 of them being its quote cut
short at the 90-token limit, and points at D131. The rule itself is unchanged: exact-match only, no truncated-extract
column.
