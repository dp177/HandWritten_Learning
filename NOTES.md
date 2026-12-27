# Build notes

One paragraph per component: what it does, why it is built this way, what was
rejected. Written so that I can explain any part of this repo without reading the
code again.

## Fixtures

A six-page textbook unit on linear structures and trees, generated as a real PDF
with selectable text, plus six note pages rendered as images with a recorded
transcription and a slightly different rotation, baseline wobble and speckle on
each one. `scripts/fixture_content.py` holds the words; `scripts/make_fixtures.py`
does the drawing.

Built this way because a project about reading handwriting needs pages whose true
transcription is known, and because my own pages must not go into a public repo or
through a free API tier that may train on inputs. The rotation and the wobble exist
so the deskew and line segmentation have something real to do instead of being
no-ops.

Rejected: redacted scans of my notebook (still private, and redaction destroys the
layout signal the project is about); a hosted demo on real pages.

## Layout analysis

`ingest/ocr/layout.py` takes a page image and returns line boxes with three
measurements each: stroke height (median ink rows in a non-empty column), whether
there is a marker and how tall that marker is, and the indentation relative to the
page's own left margin. Block type comes from those, in a fixed order of trust:
short marker means bullet, then size relative to the body text measured on the same
page, then a full-height marker means a written token like "1." or "ex)".

Built this way because absolute font sizes vary per page and per writer, so every
threshold is relative to that page's own body text. Marker *height* rather than
marker width is what separates a dash from the first word of the line, and that
one distinction took block-type agreement from 0.83 to 0.89.

Rejected: an underline detector for headings. I measured it: the underline sits
below the text row, line banding cuts it off, and it fired on one page in six. A
rule that almost never fires would make the classifier look better understood than
it is, so the measurement stays as a diagnostic and the rule is gone. Also rejected:
typing symbol lines from geometry. Two lines in the fixture are formulas and both
are called prose, because geometry cannot see that; a recogniser can, so that
decision belongs to the recogniser.

Known weakness: two subheadings are promoted to headings because their stroke
height is close to the heading band, and "revision" on the messy page is read as a
bullet because of a speck near the margin. 41/46 correct.

## Recognisers

Two implementations behind one interface. `SyntheticSidecarRecognizer` supplies
characters for the synthetic pages from the recorded transcription and stamps every
block it produces. `GeminiVisionRecognizer` is the real path: one page image, a
response schema that asks for blocks with type, indentation, text and confidence,
and a refusal if the page is not marked shareable or the key is missing.

Built this way because the alternative is a stub that returns the ground truth and
calls itself OCR, which would make every extraction number meaningless. When the
cloud path cannot run it raises and the controller records the failure in the trace;
it never falls back silently. The `noise_rate` option exists so character error rate
can be measured against known damage rather than assumed.

Rejected: parsing a paragraph out of the model's prose. That throws away the layout
the project is about.

## Book extraction

`ingest/book.py` reads the PDF page by page, records both the 0-based page index and
the 1-based viewer page, and builds spans by heading and paragraph that never cross
a page boundary. Each span keeps its exact text and its character offsets.

Built this way because a citation that opens the wrong page is worse than no
citation, and because the verifier needs to check a quote character for character
against stored text rather than trusting a page number.

Rejected: sentence-level chunking (breaks formulas and loses the heading context);
chunking across pages (the offsets stop meaning anything).

## Depth signals and transfer

`emphasis.py` maps first-half note blocks to first-half sections, then counts four
things per section: page equivalents, nested subheading depth, worked examples and
free-standing commentary. Each is min-max normalised across the first-half topics
and combined with equal weights fixed before evaluation. Transfer needs two earlier
observations that share a theme and agree on a band; otherwise the section gets
standard depth and a reason string that says why.

Built this way because the design's rule is that a band must be earned by measured
evidence, and because an abstention with a reason is more useful than a confident
guess. The equal weights are deliberately not tuned: the moment I tune them against
my own labels, the number stops meaning anything.

Rejected: an LLM deciding how much depth a topic deserves. There is no evidence to
condition on and no way to check the answer.

Measured result: 6/12 exact agreement, worse than the page-count-only baseline at
8/12. Reported, not hidden.

## Style profile

`style.py` infers heading depth, block mix, bullet length band, example placement,
numbering and arrow notation from the earlier pages, and keeps two structure-only
examples with the words removed.

Built this way because the goal is a grammar I can read and edit, not an imitation
of my handwriting. Content-masked examples give the writer the shape without
feeding it my sentences.

Rejected: fine-tuning a model on six pages. It would memorise six pages and I would
have no way to show what it learned.

## Graph

`graph.py` builds a typed adjacency list from what the parser can actually read
(heading hierarchy, section order, explicit cross-references, title aliases) and
accepts prerequisite and see-also edges only from a confirmations file a person
wrote against the page. Expansion follows one hop.

Built this way because embedding similarity nominates links but cannot certify
them, and because a graph that is wrong is worse than no graph: it would put a
plausible unrelated page in front of the writer with a confident citation.

Rejected: LLM-built entity graphs and community summaries as evidence. Also rejected:
treating "requires" as symmetric. Knowing 3.2 needs 3.1 must not imply the reverse,
so only see-also and aliases are read both ways.

## Retrieval

Three modes under one budget: dense cosine, dense plus FTS5 fused by reciprocal
rank, and hybrid plus confirmed graph neighbours in at most two of the six slots,
all under the same 2,000-token cap.

Built this way because a comparison where the graph gets more room is not a
comparison. The graph's real contribution on this fixture turned out to be scope
rather than slots: it decides which neighbouring sections are admissible at all,
and once they are admissible, hybrid often finds the page by itself. That is
reported as a null result for slot reservation, with the measured scope gain
separately.

Rejected: a vector database and Neo4j for one book.

## Planner, writer, verifier

The planner decides which outcomes a section must cover, at what depth, with which
allowed evidence, and can abstain. The writer produces typed blocks and cannot
widen scope. The verifier sees the draft and the spans but not the writer's
reasoning, applies a hard gate (span id in the allowlist, quote present character
for character), then an evidence check (quantities, negation, conditions,
qualifiers, coverage), repairs once by falling back to the exact quote, and withholds
what still fails.

Built this way because the interesting failure is not a wrong page number, it is a
sentence the page does not support. A citation that opens the right page and
misquotes it has to fail.

Rejected: an LLM as the final judge of its own output. The checker is deterministic
and is itself checked against hand labels, with the disagreement listed.

The naive writer exists so the harness has something to catch. It scored 13/16 on
first pass with three repairs, and the wrong-citation probe is withheld 2/2.

## Evaluation harness

Six sections: extraction, emphasis, retrieval, faithfulness, coverage, style. Every
rate carries its denominator and every unmeasurable number is reported as not
measured with the reason.

Built this way because the honest early number is worth more than a clean-looking
demo, and because a harness that has never failed anything proves nothing. The two
deliberate failure paths (the naive writer and the wrong-citation probe) are part of
the harness, not a separate test file.

Rejected: reporting a character error rate of 0.00 for pages whose characters came
from the sidecar. That number would be true and meaningless.

## First real numbers, 2026-12-13

First full harness run on the synthetic fixtures. Embedder: hashed n-gram, 384
dimensions (sentence-transformers was not installed).

* line detection 46/46; block-type agreement 41/46 = 0.891
* character error rate not measured; the metric self-test at 0.15 injected noise
  returns 0.102 to 0.124
* depth bands 6/12 exact, against a page-count-only baseline of 8/12: the model
  loses to the baseline on this fixture
* retrieval cross-section all-pages recall@6: dense 2/4, hybrid 3/4, graph 4/4 on
  four prompts
* faithfulness first pass: extractive 16/16, deliberately bad writer 13/16
* syllabus coverage 4/10 second-half outcomes
* style rubric 3/4 structural items

None of these are results about my notebook. They are results about six pages this
repository drew for itself.

## Topic-level depth, 2026-12-13

The depth signal used to be one value per textbook section, because a note page
carries a section hint and every block on that page inherited it. That made the
measurement unanswerable: twelve labelled topics sit on three sections, the labels
disagree inside a section, and a predictor that emits one band per section cannot
score above 8 of 12 however its weights are set. Measuring the weights was never
going to fix a ceiling in the labels.

`topics.py` measures at the unit the notes themselves mark. A numbered heading
opens or confirms a section node. Any other heading or subheading opens a child
topic node that owns the blocks after it, and child topics restart on each page,
so a subheading at the top of a new page is a new topic rather than a
continuation. A page with no heading at all, like the revision page, keeps its
blocks on the section node. A section node counts everything under it, including
its children, because that is the space the section got; its own blocks are kept
separately so a topic name can be matched against a section without matching all
of its children's words.

Structure is deliberately not read off a single block type. The pixel classifier
is wrong on 5 of the 46 fixture lines, and two of those errors are a subheading
promoted to a heading. Segmenting on the type alone would have opened a phantom
section in the middle of page one and swallowed the rest of the page.

Bands come from the earlier nodes' own terciles: the bottom third of the topic
population is brief, the top third deep. The design's rule is relative, "spend
space the way my earlier notes did", so a constant cut point would smuggle in an
assumption about how much writing counts as deep. The model and every baseline
share this rule, so they differ only in what they measure.

Measured on the fixture: 12 of 12 labels matched a node, none abstained. The four
features banded by terciles agree with the labels on 7 of 12, all five misses one
band off, mean absolute band error 0.417, spearman 0.667. The same rule applied
per section gets 6 of 12; the section ceiling is 8 of 12. Counting the notebook
pages a topic touched, with the same tercile rule, gets 8 of 12. Counting blocks
or page equivalents gets 5 of 12. So topic granularity removed the structural
ceiling and the composite still does not separate from a one-feature baseline on
twelve labels.

Two artefacts are worth knowing about. First, the recogniser types the formula
line "depth d => space O(d)" as a subheading, so it opens a topic node of its own
with one bullet under it; the node is visible in the report and it is a faithful
record of a wrong block type, not a segmentation bug. Second, the matching
between a label's topic name and a node is evaluation glue: it prefers the child
topic on a tie, uses prefix overlap so "insertion" reaches "insert", and reports
every match it made in the run report, because a matching rule chosen by its
score would be as untrustworthy as a threshold chosen that way.

What would make this a result: topic-level labels written before the features
were computed, at least three labelled topics per section, and content features
(derivation, comparison, cost table, worked trace) instead of counts of lines,
pages and examples.

## ChatGPT's view, 2026-12-13

One question about the topic-level measurement, asked in his ChatGPT account.
What follows is its answer, not a measurement of this system.

* Tercile banding is **not** label leakage: the labels do not set the thresholds.
  Three problems remain: a forced distribution when the student treats most
  topics alike, population dependence (adding an unrelated topic can move an
  existing topic's band without its content changing), and a deployment mismatch
  (recomputing terciles on second-half topics changes the reference population
  the band was defined against).
* Its rule for a relative claim: keep empirical terciles for a retrospective
  description, but freeze the first-half normalisation parameters and the
  33rd/67th percentile thresholds per level before applying them to anything
  prospective, and fix tie handling in advance. With a sample this small it says
  to report continuous scores and percentile ranks instead of pretending the
  bands are distinct categories.
* Drop the predictive claim for now and do not add features against twelve
  labels. Its diagnosis is a construct-validity gap: the features measure
  structural allocation while the labels partly measure semantic depth. The
  realloc label is its example.
* Four things it says a senior engineer would challenge: equal feature weights
  are assumed rather than validated; label reliability is unknown without
  independent annotation; twelve correlated observations cannot support feature
  selection; and measuring observed first-half depth does not establish an
  ability to predict second-half depth.
* What it recommends instead: describe the component as a descriptive
  structural-emphasis estimator, keep page count as the default baseline, treat
  the composite as experimental, collect independently annotated examples across
  several notebooks, evaluate on held-out notebooks, and measure whether
  generated second-half notes actually reproduce the student's allocation
  preferences.

Acting on this next: freeze the first-half thresholds instead of recomputing
them per run, report continuous scores and percentile ranks beside the bands, and
call the component structural emphasis rather than depth prediction in the README
and the module docstrings.

## Frozen scale, published score, 2026-12-13

Review said the band cut points had three problems: a forced distribution, a band
that moves when an unrelated topic is added, and a reference population that
changes between the first and second half. The first is inherent to using
terciles at all and is now stated in the README; the second and third were defects
and are fixed.

`build_reference` computes the per-level normalisation ranges and the two cut
points once, from the earlier nodes, at ingest. They are stored in an
`emphasis_reference` table and applied by `apply_reference` to anything scored
afterwards, so a topic added later cannot move a band that was already published.
Values outside the frozen ranges clamp to the ends instead of rescaling the
population around themselves. The test that matters is the one where a large new
topic is scored against a frozen reference and every earlier band comes back
identical.

Each node now also carries its continuous composite and its percentile in the
reference population, and the harness reports the rank correlation between the
score and the label bands. On the fixture: spearman 0.652, mean score 0.00 for
labels banded brief, 0.35 for standard, 0.53 for deep. That is the honest shape of
the result. The ranking is roughly right and the three cuts are not, which is what
a reader should take from 12 labels rather than a single agreement rate.

The component is called a structural-emphasis estimator in the module docstring,
the README and the decision log. It counts space: page share, nested subheadings,
worked examples, free-standing commentary. It does not measure semantic depth, and
the labels partly do, which is the construct gap review named and the reason page
count stays the default baseline while the composite stays experimental.

## Layout on a second renderer, 2026-12-13

The layout numbers in the README were measured on the pages their own thresholds
were fitted to. To find out whether the rules generalise, `make_heldout_pages.py`
draws four more pages with no shared code or constants: upright sans glyphs,
leading of 1.42 body sizes, five marker styles, a 24 px indent unit, unruled
paper on two pages, a margin-note column on one, a larger page and heavier
speckle. Every line's text, box and block type is recorded, so line detection and
block typing are measurable without a recogniser reading a glyph.

First run: line detection 29/33 (precision 1.00), block typing 10/29 against
41/46 on the fixture pages. Two causes were defects in the classifier rather than
difficulty in the handwriting.

The bullet rule compared the marker's height to the line's stroke height. That
works for the fixture's dash, which is two pixels tall, and fails for any marker
as tall as half the x-height: a dot and an asterisk both became "numbered", which
is where most of the 19 misses came from. It now compares the marker to the line
band and treats a marker narrower than 14 px as a single glyph, which is what a
dash, a dot, an arrow and an asterisk are.

The symbol rule asked for the absence of letters, so a formula with variables in
it could never be a symbol line. It now asks for a low share of letters among the
non-space characters, which keeps prose prose and reads `T(n) = 2T(n/2)` as a
formula.

Together: block typing 10/29 to 21/29, fixture number unchanged at 41/46. A third
attempt counted the separate ink groups inside the marker strip, on the theory
that a word has five or six and a marker has one or two; it made both sets worse
(fixture 40/46, held-out 19/29) and was reverted rather than kept.

What is left is real. Margin notes are invisible to row banding, because the
annotation and the body line beside it share their rows; recall on that page is
7/11 and no threshold change fixes it. And size is measured by median ink rows,
which follows the letters in the line: "cost" as a subheading reads smaller than
the body text because it has no ascenders, while a body line full of tall letters
reads as a subheading. A size estimate that does not depend on which letters
happen to be in the line is the next piece of work, and until then a short
subheading can be missed.

## Size from glyph heights, and the margin column, 2026-12-13

Two failures were left after the marker and formula fixes, and each had one cause.

Size was measured as the median number of ink rows per column inside a line band.
That counts rows of ink, so it follows the letters rather than the font: a body
line of tall letters read as a heading, and the subheading "cost", which has no
ascenders, read smaller than the body text around it. It is now the height that
most glyphs in the line agree on. The band is split into glyphs wherever a column
carries no ink, each glyph's own height is measured, and the most common of those
heights is the line's size, because most letters in a line are x-height. The vote
is recorded (how many glyphs, how tight) and a line with a thin vote falls back to
the old measure rather than pretending to a size. A formula is also recognised
before the size bands now, by the share of letters among its non-space characters,
because brackets and capitals make a formula's glyph heights tall enough to read
as a heading.

A margin note shares its rows with the body line beside it, so row banding could
only ever see one of the two and the note was silently lost: recall on that page
was 7 of 11. Before banding, the page is now searched for a tall empty strip that
leaves a narrow column at one side of the written area (at least 30 px wide, empty
apart from speckle, leaving a side column between 5% and 35% of the written width),
and that column is segmented on its own. Lines found there are typed as margin
notes, because "asked in tut" and "check p.41" are content, not decoration.

Measured: fitted pages 41/46 to 42/46 block typing; second renderer 29/33 to 33/33
line detection and 21/29 to 27/33 block typing. Two attempts that made things worse
are recorded here rather than deleted: counting separate ink groups inside the
marker strip (both sets worse), and taking the most common ink run per column
instead of per glyph group (fitted pages worse, because a column run measures
stroke thickness rather than glyph height).

The second page set has now been used for two rounds of fixes, so it is a
regression set, not a hold-out. The README says so. A third set drawn from another
renderer, or real notebook pages once he clears them, is what an unbiased layout
number would need.

## ChatGPT's view, 2026-12-13 (text size from a page image)

Asked which per-line size estimate is most robust on a binary page image, given
that median ink rows follows the letters rather than the font. Its answer, marked
as its view:

* Modal glyph height is the best per-line starting point; cap height alone fails on
  a line with no ascenders, and baseline-to-cap over a line group smooths away the
  size difference a heading is supposed to show. It also said plainly that the
  existing measure tracks vertical ink occupancy, not handwriting scale.
* Its algorithm: components, a page-level bootstrap scale, a baseline from the
  dominant cluster of component bottoms, then the dominant baseline-to-top distance
  for components near that baseline, with a confidence check (at least five
  components, median absolute deviation under 20%) and an explicit "size
  uncertain" instead of a silent substitution of bounding-box height.
* For headings it recommends several independent signals rather than size alone:
  size ratio, extra whitespace above, an underline, a short line, centring or
  indentation, against paragraph alignment and spacing. And it warns that a
  same-sized unmarked heading is geometrically indistinguishable from a short body
  line, so the honest output is an abstention.

Taken: the modal-glyph-height measure, computed per glyph group rather than per
connected component because the pipeline has no component labeller, with the vote
recorded and a fallback when it is thin. Not taken yet: the multi-signal heading
score, and the page-level baseline estimate. Both are the next step in layout, and
the abstention advice is already how the harness reports what geometry cannot
decide.

## The review screen, 2026-12-13

The screen exists because a generated line is only useful if a person can check
it. It shows one run's lines in order; each carries the exact sentence it was
built from and the page that sentence sits on. Three actions: keep it, edit it, or
mark it wrong.

The design decision that matters is that an edit is stored beside the original,
not over it. The claim id, the span id and the quote come from the stored claim and
never from the request, so nothing the screen sends can detach a line from its
source. `review_payload` reads the claim, its span and its block and returns the
line, the quote, the viewer page, the heading path and the verifier's verdict; the
review table holds only a verdict, an optional replacement text and a timestamp.
The tests check exactly that: after an edit the effective text changes, the
writer's line does not, and the quote and page are identical.

It is one HTML file with inline JavaScript, served by the existing FastAPI service,
with a JSON endpoint to read a run and one to record a verdict. The original plan
named React; the screen's job turned out to be small enough that a framework would
have added a build step and a second way for the demo to fail without buying
anything. The decision log says so plainly.

Verified end to end against a real run: five lines, one edited, one marked wrong,
the citation unchanged on both, counts updating in the header, and the page
inspected as a screenshot rather than trusted from the API alone. What is not
proven is a second reviewer: nothing has been through the screen except my own
clicking, so there is no inter-annotator number and none is claimed.

## The multi-signal heading score, tried and reverted, 2026-12-13

The remaining block-typing misses are mostly heading-level: a short subheading
whose words have no ascenders, a body line whose letters are tall, a formula
written in words. Review recommended a vote over independent signals instead of
size alone: size ratio, extra whitespace above, an underline, a short line,
centring or a distinct indent, against the evidence of running prose (same left
edge and same spacing as the line above), with its own thresholds as defaults.

Implemented as described, it made both page sets worse: 42/46 to 41/46 on the
fitted pages, 27/33 to 25/33 on the second renderer. The reason is visible in the
failures. A subheading collects the whitespace point, the short-line point and the
indent point as readily as a heading does, so the score says "heading-like" for
both, and the split between the two then falls back on the size ratio. At these
font sizes that ratio's baseline is the median glyph height of the bullet lines,
which moves by a pixel between pages, so a 26 px subheading lands either side of
the 1.25 cut depending on which page it is on.

Reverted rather than kept: a change that lowers both numbers is not progress even
if the idea is sound. What the next attempt needs is a page-level size estimate
that does not come from the bullet lines (the reviewer's own recommendation), so
the ratio is measured against a stable body size; the vote can then be retried on
top of it.

## A third renderer, measured once, 2026-12-13

Three pages drawn by `scripts/make_third_pages.py`: condensed sans glyphs, leading
of 1.6 body sizes, the markers "o", "(a)" and "=>", a 1200 x 1600 page, no ruled
lines, no margin rule, and one underlined heading. Different from both earlier
sets, and measured once so the number means something.

Result: line detection 20/20, block typing 12/20 (0.600). For comparison, 42/46 on
the fitted pages and 27/33 on the second set, which has had two rounds of fixes.

Every miss is a marker misread, and they share one cause: the marker rules are
width cuts fitted to the three markers the fixture happened to use. "(a) " is about
thirty pixels wide, so the example-versus-numbered cut reads all five of that
page's numbered and subheading lines as examples; "=>" is narrow, so examples read
as bullets; a symbol line beginning "h " has a gap after the first letter that
looks exactly like a marker, so it reads as a bullet.

Published as measured. The fix this implies is not a wider width cut: a marker's
identity has to come from the shape of its ink and its position relative to the
baseline, because width only worked while the marker set was known in advance.

## Marker identity from shape, tried twice and reverted, 2026-12-14

The third page set says the marker rules are the weak point: they are width cuts
fitted to three marker shapes. Two attempts at reading marker identity from the
shape of the ink instead of its width both made things worse, and both are worth
recording because they show what the actual obstacle is.

Attempt one: classify the marker as a symbol when its ink is short, or when it is
full height but starts below the cap line, and as a written token otherwise, then
let the recognised characters say whether a token is an example or a step number.
Fitted pages 42/46 to 41/46, second set 27/33 to 24/33, third set 12/20 to 8/20.
Cause: a symbol marker whose gap after it is five or six pixels wide is not found
as a marker at all; the first gap the code sees is after the first *word*, so the
"marker" is a whole word, full height, and every bullet becomes a numbered step.

Attempt two: add a scale-free width test (marker width against the line's own glyph
height) so a single narrow glyph stays a symbol. Fitted pages 40/46, third set
13/20. Cause: a heading's own first token ("2.1", "3.2") passes the same test, so
headings became bullets.

The obstacle both attempts hit is the same one: the code decides *whether* there is
a marker before it decides *what kind*, and it does that from the first gap of at
least five pixels. Five pixels is below a word space on these pages, so the
decision is made on noise. Reading the marker from the recognised characters cannot
rescue it either, because the recogniser's line text already has the marker
stripped: asking the text which marker it saw is circular.

Both reverted. The rule that would actually fix it is a gap model: find the page's
median word gap, require a marker gap to be wider than that, and require the marker
strip to be ink-dense relative to its width. That is the next attempt, not another
threshold.

## ChatGPT's view, 2026-12-14 (markers and the gap model)

Asked how to decide whether a line has a marker when the marker gap and a word
space are both about six pixels. Its answer, marked as its view:

* Stop letting the first qualifying gap define the boundary. Estimate four things
  from the page: the median body height, the median inter-word gap from interior
  gaps, the recurring marker-start positions and the recurring text-start
  positions, clustering starts with a tolerance of about 0.3 body heights.
* For each line, enumerate every candidate split within the first 2.5 body heights
  of the ink, down to one-pixel gaps, and score each candidate on alignment with
  the recurring positions (0.35), marker-shape compatibility (0.30), width
  compatibility (0.25) and gap evidence relative to the page's gap distribution
  (0.10). Gap width deliberately carries the least weight, because it is the
  signal that is failing.
* Cheap per-strip features for shape, all normalised by body height rather than in
  pixels: width-to-height ratio, ink density, row and column projections,
  connected components, enclosed background (a ring has one, an asterisk has
  several strokes from a dense centre, a dash is wide and short, a word has
  several components or repeated column peaks).
* Three states rather than two: marker present, absent, or uncertain, with a
  runner-up margin, and no default to numbering when nothing is recognised. Its
  closing point is the one that matters: "improving shape recognition after
  committing to an incorrect strip boundary cannot solve your failure case".

Not implemented this round. It is a redesign of segmentation and classification as
one joint decision, not a threshold change, and it needs its own cycle with the
three page sets measured before and after.

## The joint split-and-classify attempt, measured and reverted, 2026-12-14

Implemented the reviewer's plan in the shape this code can hold: for each line,
enumerate every column gap within the first 2.5 body heights, score each candidate
split on alignment with the page's usual text column, strip shape, width
compatibility and gap evidence (gap weight lowest), and decide present, absent or
uncertain, with no default to numbering.

Measured on the three sets, it did not beat the rules it replaced: fitted pages
42/46 to 41/46, second renderer 27/33 to 26/33, third renderer 12/20 to 13/20. The
first version put almost every marked line into "uncertain", because the alignment
term needs a text column and the column has two or three pixels of line-to-line
jitter, so a 0.3-body tolerance (about 3 px at these sizes) missed nearly every
line and the block type fell back to prose. Widening the tolerance to the page's own
measured jitter made it worse again on the third set (10/20), because then strips
that are not markers cleared the bar.

Reverted. What this says is not that the plan is wrong but that this is a partial
implementation of it: the reviewer's version segments and classifies jointly over
connected components, with an enclosed-background test for rings and a component
count for asterisks, and it calibrates the alignment term against annotated pages.
What was built here uses column gaps only, no component labelling, and a tolerance
picked from the data at run time. The next attempt should start from component
labelling, because the strip-shape features the plan relies on are all component
features.

Numbers in the README are unchanged and correct: nothing that lowered them was
kept.

## ChatGPT's view, 2026-12-14 (ship it, and contain the failure)

Asked whether to keep fixing layout or ship the demo, and how to present the
numbers. Its answer, marked as its view:

* Stop. Four failed approaches are enough evidence that marker classification is
  no longer worth the budget, and the attempts are probably trading
  renderer-specific errors rather than improving generalisation. Freeze the
  implementation and state the limits.
* The one change still worth making is failure containment: if unreliable block
  classifications can distort anything downstream, flag the uncertainty or give a
  person an override. Do not build a fifth classifier.
* Present the numbers as they are: 42/46 on the pages the thresholds were fitted
  to, 27/33 on a second renderer, 12/20 on a third. Say plainly that line
  detection held on all three, that block typing is sensitive to the renderer,
  that four alternatives failed, and that real handwriting is unvalidated. And do
  not call the renderer sets independent test sets if their results shaped the
  implementation.
* The two-minute demo it sketched: problem, input and inference, generation with
  citations, review with an edit that keeps its citation, then the honest
  limitation. Cut live segmentation overlays, renderer selection, threshold
  configuration, emphasis mathematics and anything unfinished.
* Its correction to a claim I had been making: keeping a citation through an edit
  does not mean the edited sentence is still supported by it. The screen must not
  imply that it does.

Acted on: the uncertainty is now visible per line in the review screen (block
type confidence and the layout flags travel with the claim), and the README states
that none of the three page sets is independent. Not acted on: the demo video and
the deploy, which need his host choice.

## The two-minute demo, in full, 2026-12-14

He records this himself, so every beat is written out: what is on screen, what to
click, and the words to say. The README carries the same script as a table.

Before recording, from a clean clone:

```
pip install -r requirements.txt
export PYTHONPATH=src
python -m notes_after_midterms serve        # http://127.0.0.1:8000
```

Leave one tab on the repository README and one on `http://127.0.0.1:8000/`. A fresh
database is better: the first `/demo` call ingests the fixtures and takes a couple
of seconds, which is fine on camera, and it means the review screen starts with no
earlier edits in it.

**0:00 to 0:15, problem.** On screen: the README, top. Say: "My notes stop at
mid-terms. A summary of the rest of the textbook is useless to me: it does not
continue my notes, it does not look like them, and it gives every topic the same
weight. Mine do not: recursion got two pages and a worked example, stacks got five
lines."

**0:15 to 0:35, input and inference.** Click into the service tab and go to
`/demo`. It writes section 3.1 and lands on the review screen. Say: "One URL. It
reads six synthetic note pages in the shape of my handwriting, works out how much
space each topic got, and writes a section from the textbook in that shape." Then,
optionally, a terminal running `python -m notes_after_midterms ingest` to show the
topic bands: "Four counts per topic: page share, nested subheadings, worked
examples, free-standing lines. The scale is frozen at ingest, so a band cannot move
later. It measures space, not importance, and it says so."

**0:35 to 1:05, generation with citations.** Scroll the five lines slowly. Say:
"Every line carries the exact sentence it was built from and the page that sentence
is on. Not a citation that exists somewhere: the quote, with the page, so I can
check it in one glance."

**1:05 to 1:25, review.** Click line 1. Read the source quote aloud, then edit the
line in the box and press **Save edit**. Say: "I disagree with this line. I rewrite
it. The citation stays attached: same claim, same page, same quote. The screen keeps
my words next to the writer's." Point at the badge: it now says EDITED.

**1:25 to 1:35, a wrong line.** Click line 3 and press **Mark wrong**. Say: "And
when a line is simply wrong, I mark it wrong rather than fixing it, so the failure
stays in the record."

The beats below are the narration of the delivered cut, word for word, recorded at
head `c74a8ca`. Newer results belong in the numbers table and the sections above,
not here; this prose changes only if the video is re-cut.

**1:35 to 1:50, the numbers.** Back to the README table. Say: "Line detection is
perfect on all four sets of synthetic pages; the fourth found all 26 lines once I
fixed the page-number false positive it exposed. Block typing is 42 of 46 on the
pages I tuned on, 27 of 33 on a second renderer, 12 of 20 on a third, and 19 of 26
on a fourth I had never seen before I measured it, and that last one is the only
number nothing was ever tuned against. The emphasis signal ranks topics roughly right, and its bands are
no better than guessing, and no better than counting pages."

**1:50 to 2:00, the limitation.** Hold on the last lines. Say: "Two facts I will
not hide. The layout code has never seen a page a person wrote. And the first three
page sets are spent: their results shaped the code, and the fourth stops counting
the moment I change something because of it. Real handwriting is the next thing it
has to survive."

Two things not to do on camera: do not open the segmentation internals or the
threshold configuration, and do not claim an edited line is still supported by its
quote. Keeping the citation attached is not the same as keeping the claim true, and
the screen says so in as many words.

If a beat goes wrong: `/demo` on a warm database opens an older run with earlier
edits in it. Delete `var/notes.db` and call `/demo` again; it re-ingests and the
screen starts clean.

## 2026-12-14 · Deployed, and what the deploy cost

Live at https://hand-written-learning.vercel.app (`/demo` opens the review screen).
Three failures, in order, each found from the host's own runtime log:

1. `ModuleNotFoundError: httpx` at import. The vision module imported the client at
   module load even with the cloud path off. The import moved into the call that
   uses it, and the function's dependencies are now declared beside the entry point.
2. A catch-all rewrite handed the function the path `/api/index`, so every page
   returned `{"detail":"Not Found"}` while the function itself looked healthy. The
   rewrite now carries the original path in a query parameter and the entry point
   lifts it back before the app sees the request.
3. State went to the repo directory, which is read-only on a host. `NOTES_VAR_DIR`
   and `NOTES_RUNS_DIR` override it; a hosted cold start rebuilds the fixtures and
   one run in about two seconds.

Three tests in `tests/test_hosted_entry.py` cover the path lift, the `/demo`
redirect and a genuine 404, because failure 2 is invisible from the function's own
health check. Suite: 55 passing. Verified in a browser: `/health` returns
`{"ok":true}`, `/demo` lands on a review screen with five supported lines, the
citation, the block type and the "keeping a citation is not support" line.

## 2026-12-14 · A fourth renderer, and the component rule it was drawn to test

The fourth page set exists because the first three were spent: the first set the
thresholds, the second took two rounds of fixes, and the third named the marker
defect. `scripts/make_fourth_pages.py` draws four pages with a serif typewriter
hand, ruled paper, leading of 1.25 body sizes, the markers `x`, `1)` and `eg`, a
1000 x 1400 page and a page number in the corner. Nothing in the code was changed
after it was drawn.

Measured once, as it came out:

* line detection precision 0.867, recall 1.000: 26 of 26 labelled lines found, and
  one extra line on every page, which is the page number at the top right. The
  detector has no notion of a page number, so it reports it as a line.
* block typing 19/26 (0.731). For reference: 42/46 fitted, 27/33 second renderer,
  12/20 third.

That 0.731 is the first layout number in this project that no fix was tuned
against, and it is lower than the fitted number by 0.18. It should be quoted
instead of 0.913 whenever the question is "what does this do on a page it has not
seen".

Then the component rule, which the third set's failures called for: a marker's ink
labelled as connected components (union-find, 8-connected, speckle under two
pixels ignored) rather than measured as a bounding box. Theory: a bullet is one
short blob, a written token is two or more blobs with one as tall as the letters.

It does not work, and the numbers are the argument:

| set | current rule | component rule |
| --- | --- | --- |
| second renderer | 27/33 | 25/33 |
| third renderer | 12/20 | 7/20 |
| fourth renderer | 19/26 | 19/26 |

The fitted pages are left out of that table on purpose: the component rule was not
run there, because a number on the pages that set every threshold would say
nothing about whether the rule generalises.

The diagnosis matters more than the table. In the second and third sets the bullet
glyphs are `-`, `o` and `x`, which are letters: a letter-shaped bullet's ink is 0.57
to 0.62 of the line box tall (12-13 px against 21 px), while a written token like
`1.` or `eg` is 0.85 to 1.0. A threshold at the pre-registered 0.55 splits both
groups the wrong way. A threshold at 0.70 would separate them, and that is exactly
the number I must not choose: the third and fourth sets are where those ranges came
from, and the fourth set's value is that nothing has been fitted to it.

So: five attempts at the marker question, five regressions, and the code that
measures components stays (tested, and behind a flag that is off) because the
measurement is sound and the decision rule built on it is what failed. The next
honest measurement is real pages, which needs his clearance and his notebook.

### ChatGPT's view, 2026-12-14

Asked whether the next move is real pages or another signal class, given five failed
geometric rules and the letter-shaped-bullet diagnosis. Its answer, recorded as its
view rather than as a finding:

* Do not implement a sixth rule yet. The synthetic loop has hit diminishing returns;
  the next meaningful improvement is better evidence, not more code.
* The one signal class it thinks is genuinely untried works across lines rather than
  inside one: marker recurrence (the same crop shape appearing at the same indent on
  neighbouring lines), alignment consistency of the text after the marker, ordinal
  progression where a recogniser can read `1., 2., 3.`, and block continuity. It
  notes this models relationships between lines rather than properties of one strip,
  which is a real difference from all five attempts, and that a repeated written
  prefix like `eg` would satisfy the same conditions, so it reduces ambiguity
  without removing it.
* Concretely: freeze the baseline, get 15 to 30 photographed pages from 5 to 10
  writers, label 100 to 200 candidate lines including the genuinely ambiguous ones,
  measure the baseline first, keep whole writers held out, and return an explicit
  unknown marker instead of forcing a numbered-step guess.

What I take from it: the cross-line idea is worth keeping on the shelf until real
pages show the error actually occurs, and the "unknown marker" suggestion is
already how the review screen behaves (the block type is shown with its uncertainty
rather than hidden). Nothing here changes today's numbers or the freeze. The
"5 to 10 writers" ask is larger than what I asked him for; one writer's pages are
enough to start, and I will say so rather than repeat a bigger ask back to him.

## 2026-12-14 · The page number, and the end of the layout work

The fourth set's first number was line-detection precision 0.867 with recall 1.000:
every line of writing was found, and one extra line was reported on each of the
four pages. It is the page number in the top right, 58 to 64 px wide, 9 px tall,
81 px clear of the first line of notes. The detector has no idea what a page
number is, so it read it as a line.

The fix is four conditions that hold together only for a page number: it is the
first or last line on the page, it is under a quarter of the page wide, it stands
off its neighbour by more than twice the page's median line gap, and its box is
under 0.8 of the page's median line height. A short heading at the top fails the
width test (385 px against a 250 px limit on a 1000 px page), and a tight first
bullet fails the gap test.

After the fix, on all four sets:

* fitted pages: 46/46 lines, block typing 42/46, unchanged.
* second renderer: 33/33, block typing 27/33, unchanged.
* third renderer: 20/20, block typing 12/20, unchanged.
* fourth renderer: 26/26 with nothing extra (was 0.867 precision), block typing
  19/26, unchanged.

Three tests cover the drop: a page number is dropped, a short heading is kept, a
tight first line is kept. Suite: 63 passing.

What this costs: the fourth set's line-detection number is no longer unbiased,
because it is the set that exposed the defect and the fix was made in response to
it. Its block typing, 19/26, was untouched by the fix and stays the one layout
number nothing was ever tuned against. Every published number now says which of
the two it is.

The layout path is frozen after this. Five marker attempts, one component
measurement, one defect fix. No sixth rule. The next honest measurement is a page
a person wrote.

## 2026-12-14 · Coverage: the evidence was there, the selector was not using it

First cycle on generation quality, starting from the weakest published number.
Coverage was 4/10 second-half outcomes. The question was whether that is a data
limit, a retrieval limit or a writer limit, so I looked before changing anything.

It is the writer. For section 3.1 the retrieved spans include
"In-order traversal visits the left subtree, then the node, then the right subtree.
Pre-order visits the node first..." and the height-bound sentence. The outcome
"Describe the three traversals and the cost of each" scored zero anyway. The
selector ranked sentences by their best overlap with any outcome and spent its
five-line budget on the outcome with the highest overlap, so the traversal sentence
was available, relevant, and never chosen.

The fix is one rule: every required outcome that any retrieved sentence speaks to
gets one sentence before any outcome gets a second, and the leftover budget goes to
the best remaining sentences, which used to be the whole rule.

The second thing found in the diagnosis is that the proxy itself is brittle. The
same note answers "Describe the three traversals" while containing neither
"describe" nor "three", so it scores zero on a test that requires the exam verb.
That is a defect in the measurement, and the fix for a defect in a measurement is
not to swap the number quietly. Coverage is now reported twice: the original word
proxy, unchanged and still the number in the README's history, and a content proxy
that drops the exam verb and folds plurals.

Same harness, both metrics, before and after:

| | original word proxy | content proxy |
| --- | --- | --- |
| before (score-first selection) | 4/10 | 6/10 |
| after (outcome-first selection) | 5/10 | 7/10 |

Faithfulness after: 17/17 extractive claims supported on the first pass (16/16
before, one more claim now), and 17/17 after repair for the deliberately bad
writer. Nothing about the citation guarantee moved: same exact quotes, same
verifier, same withholding.

So the honest reading is +1 outcome from a real change in the notes, +2 from a
measurement that no longer requires the exam verb. Neither is a big number, and the
content proxy still leaves three outcomes uncovered. Next diagnosis is whether
those are budget misses (section 3.2 has five outcomes and a five-line budget),
retrieval misses, or wording again.

### ChatGPT's view, 2026-12-14

Asked whether outcome-first selection is the right lever or whether I am optimising
a keyword proxy, and whether two coverage metrics is a mistake. Its answer, as its
view rather than as a finding:

* Keep the outcome-first selector. Allocating a fixed budget to an untouched outcome
  before deepening one already covered is sensible. But a one-outcome gain does not
  establish that the notes improved, so freeze keyword-driven tuning.
* Two metrics is not a mistake, but keyword coverage is the wrong primary. Replace
  it with atomic requirement coverage: decompose each outcome into independently
  checkable requirements ("Describe the three traversals" becomes three), score
  partial coverage (2 of 3 = 0.67 rather than a misleading 0 or 1), and do not give
  full credit for merely naming a traversal. Different exam verbs imply different
  required content: define wants meaning and properties, describe wants components
  or steps, compare wants differences along shared dimensions, explain wants
  mechanism, calculate wants formula and application, prove wants assumptions and
  derivation.
* Automate it QAEval-style: generate atomic questions with source-backed answers
  from the syllabus and the book, freeze the questions, then answer them from the
  generated notes only, judging correct, incorrect or insufficient evidence, with a
  separate pass that must cite the supporting note text. Insufficient counts as
  uncovered and abstentions are tracked separately. Freeze the questions before
  comparing selectors, or the evaluation target moves with the change.

What I take from it: the selector change stays, keyword tuning stops, and the next
cycle's work is an atomic-requirement evaluator with its questions written down and
frozen before anything is measured against them. That also gives the coverage
number a denominator a reader can argue with, which is the point.

## 2026-12-14 · Coverage, second cycle: the proxy was hiding where the notes fail

First cycle got coverage from 4/10 to 5/10 on the old proxy and 6/10 to 7/10 on the
content proxy by selecting one sentence per outcome. This cycle asked the next
question: which of the remaining uncovered outcomes are a notes gap and which are a
measurement artifact.

Reading the rendered sections answers it. Section 3.1's notes do carry "Each
traversal visits every node exactly once and costs O(n)", which is the traversal
outcome's subject matter, and the outcome still scored zero on the old proxy because
it wants the word "three". Section 3.2's notes carry the AVL height bound and the
red-black properties, and both outcomes score low because the outcome text says
"bound" and "properties" and the notes say the thing instead of naming it. Those are
the ruler, not the notes.

So the ruler changed, and the old numbers stayed. Coverage is now also scored
against 24 atomic requirements across the ten outcomes, each requirement satisfied
only by one cited line (a requirement split across two lines is not covered by
either). The requirements were written from the syllabus and the book, not from the
notes, and frozen in `fixtures/syllabus/requirements.json`.

Result: 23/24 requirements satisfied, 9/10 outcomes fully covered. The single miss
is O16.3, "a rotation named or described", in section 3.2.

Two things had to be corrected in the requirements, and they are recorded in the
fixture's metadata rather than quietly fixed. "o(n)" can never match a word, because
tokenisation splits it into "o" and "n". And "balance" does not match "balanced".
The first score was 21/24 with those two failing; 23/24 is the corrected one. That
is the only place I touched a label after seeing a score, and it was a matcher
defect, not a threshold.

The remaining gap is a budget question, and it is a real one. Section 3.2 carries
five outcomes. The standard depth band allows five lines. So there is exactly enough
budget to touch each outcome once and no room to say anything twice, which is why
rotations never get a line even though the book explains them. Whether the budget
should scale with the number of outcomes is next cycle's question, measured against
these same 24 requirements.

Faithfulness is unchanged at 17/17 first pass for the extractive writer, 14/17 for
the deliberately bad one, 17/17 after repair. Nothing here weakens a citation.

### ChatGPT's view, 2026-12-14 (second question, same day)

Asked whether the line budget should scale with the number of outcomes, or whether
that is how a note becomes padding, and whether one-line-per-requirement is too
strict. Its answer, as its view:

* Change the budget policy first, and leave the single-line evaluator alone. At
  23/24 requirements the remaining failure is resource allocation, not evaluation.
* Scale the budget with the minimum evidence needed for coverage, not with the
  number of outcomes. Its ranking: depth band stays the default budget; the number
  of outcomes is too coarse; the number of requirements is better but ignores
  sentences that satisfy two requirements at once; the minimum number of cited
  lines needed for coverage is the right driver; available textbook content is the
  one that produces padding.
* Implement it as greedy set cover: map each candidate sentence to the frozen
  requirements it satisfies, take the sentence covering the most uncovered
  requirements, repeat, and try replacing an existing line before adding one. Allow
  a bounded overflow while requirements remain uncovered, with a ceiling of the
  depth budget plus a fifth of it, as a hard ceiling rather than a target.
* Its test for padding: an extra line that supplies a missing rotation is not
  padding, an extra line that restates the AVL definition is.

What I take from it: next cycle's work is greedy set cover over the frozen
requirements with a bounded ceiling (five lines becomes a ceiling of six at the
standard band), measured against the same 24 requirements. The single-line rule
stays until the budget question is settled, because changing both at once would
make the result unattributable.

## 2026-12-14 · Coverage, third cycle: the budget was not the wall

Last cycle ended with a clean-sounding diagnosis: section 3.2 carries five outcomes,
the standard band allows five lines, so rotations never get a line. This cycle was
meant to test it with greedy set cover over the frozen requirements.

Set cover as the selector did not work, twice. Covering requirements and stopping
gave 22/24 requirements, 9/10 outcomes and 3/10 on the original keyword proxy.
Covering and then filling to the band budget gave 23/24, 9/10 and 4/10, with the
single miss moving from rotations to the worst-case lookup. The outcome-first rule
it replaced sits at 5/10 and 7/10 on the keyword proxies with the same 23/24. The
output shows why: the requirement matcher is coarse enough that greedy cover prefers
a cheap sentence containing the right nouns over the sentence that explains the
thing. Section 3.2 lost "In a balanced binary search tree, search, insertion and
deletion each cost O(log n)" to "Its height is at most twice log2 of n plus one", and
3.3 pulled in an array line from section 2.1 as fill.

So set cover stays as a measurement, not a selector. What it measures answers the
budget question and overturns last cycle's conclusion:

| section | requirements | lines a cover needs | band budget |
| --- | --- | --- | --- |
| 3.1 | 7 | 3 | 5 |
| 3.2 | 11 | 4 | 5 |
| 3.3 | 6 | 3 | 5 |

A cover fits inside the budget in every section, with room to spare. The budget was
never the wall. The one uncovered requirement is a selection-quality problem: the
sentence that would satisfy it is in the evidence and the rule does not pick it.
That is now recorded in the run trace on every run, and the ceiling added to the
planner is never reached, which is itself the evidence that the budget question is
closed.

Numbers after this cycle: requirements 23/24, outcomes fully covered 9/10, keyword
proxies 5/10 and 7/10, faithfulness 17/17 first pass for the extractive writer and
17/17 after repair for the bad one. Nothing moved except the understanding, and that
is committed rather than dressed up as an improvement.

## 2026-12-14 · What would take this from a portfolio project to something people use

The owner's words after seeing the video were "it should be on next level, ask GPT what to do,
how to make it best project of India". So the question went to ChatGPT in one message: who the
user is beyond him, what distribution looks like, what is defensible, what is novel versus
repackaging, what one student can build in weeks, and what it would cut.

Below is its answer, recorded in full as its view rather than as a finding. What was removed is
only page chrome from the chat interface; the prose is its own. It ran past its length limit
mid-sentence at the end of section 7, and a follow-up asked it to finish the six weeks and the
cut list, which it did. No claim in it about other products (NotebookLM, AskSia, Studey) has been
checked by me, and I would not repeat those as verified.

---

The path to making this one of India's standout student-built projects is not building the most sophisticated note-generation engine. It is becoming the tool students reach for when their notes are incomplete and their exams are approaching.

Right now, you have an interesting engineering prototype, not a validated product. Your 23/24 requirement coverage demonstrates that the pipeline can work under controlled conditions. It does not yet establish that students would choose it over NotebookLM, ChatGPT or their class WhatsApp group.

That distinction should determine everything you build next.

1. Who is the actual user?

Don't target every student in India. Start with undergraduate engineering students preparing for university-specific semester examinations.

Your ideal initial user:

Has attended some lectures but has incomplete handwritten notes.

Has access to textbooks, professor-provided PDFs and a syllabus.

Studies from their own notes or a reliable classmate's notes.

Has an examination in the next three to seven days.

Wants exam-relevant material rather than comprehensive textbook explanations.

What you are replacing is an existing workflow.

What students do today

What your product should replace it with

Ask classmates for missing notes

Identify and complete missing topics

Search through WhatsApp and Drive

Organise available course material

Watch lengthy revision lectures

Generate appropriately detailed notes

Repeatedly prompt ChatGPT

Automatically maintain consistent depth

Cross-check AI-generated answers

Inspect exact supporting textbook passages

Manually combine different PDFs

Export one coherent revision document

The Indian market already has student-built platforms organising handwritten notes, previous-year papers and academic resources by college and semester. Platforms such as Assignate, DuExam and Notes Mates demonstrate that this distribution problem exists, although their reported adoption figures are not independently verified.

Your opportunity is different: complete the notes a student already trusts, rather than merely helping them find somebody else's notes.

That is a much stronger product identity than another AI study assistant.

2. What distribution looks like if it works

You should be thinking about distribution from the first real-user test, not after development finishes.

Channel

Execution

Priority

Class WhatsApp groups

Generate revision notes for an actual upcoming exam

Very high

Class representatives

Recruit one representative per branch or semester

Very high

Student clubs

Recruit testers across different colleges

Telegram communities

Partner with existing university-specific study groups

Existing notes platforms

Offer cited note-completion functionality

Medium

Instagram Reels

Demonstrate incomplete notebook → completed notes

Medium

LinkedIn

Publish engineering results and adoption milestones

Medium

GitHub

Publish benchmarks, architecture and reproducible evaluations

Medium

Paid advertising

Avoid until organic adoption is demonstrated

Low

University partnerships

Pursue after demonstrating student demand

Low initially

The natural growth mechanism should be built into the output.

Each exported document should have a small, unobtrusive attribution link.

You do not need students to publicly promote your product. You need them to share the useful material it produces, which is something they already do.

Initial adoption targets
First milestone
30

Real student testers

Second milestone
100

Students completing a note set

Third milestone
5

Colleges with organic usage

Repeat usage target
40%

Return for another eligible topic or subject

These are proposed validation milestones, not industry benchmarks or forecasts.

500 students actually studying from generated notes would impress me considerably more than 10,000 registrations.

3. What is defensible once anyone can call a model?

Currently, very little is defensible.

OCR, RAG, vector search, citations and prompt-based personalisation are widely available capabilities. Another competent developer could reproduce much of your feature set.

Your defensibility would have to come from four places.

Asset

Defensibility

Why

Custom layout algorithm

Low

Models and OCR systems will improve

Generation prompts

Very low

Easily replicated

Student emphasis profiles

Medium

Become more useful through continued usage

Real handwritten-note benchmark

High potential

Expensive and difficult to reproduce well

Student correction dataset

High potential

Reveals what generated notes get wrong

Campus distribution network

High potential

Cannot be replicated through an API call

Provenance verification pipeline

Medium

Can earn trust through demonstrated reliability

The most interesting technical asset is the student emphasis profile.

Imagine the system gradually learns the following:

Example: Student's study preferences
Illustrative profile, inferred from notes and confirmed through corrections.

Algorithm explanations

Worked examples

Complexity analysis

Formal proofs

Moderate

Historical background

Low

The profile becomes useful when it reflects both observed behaviour and explicit corrections, rather than merely counting lines.

Over time, consenting users could also help you understand where the system makes mistakes across handwriting styles, subjects and course structures.

Collect correction data with explicit permission. Keep private notes private. The dataset should improve your system without requiring students to surrender ownership of their material.

Your long-term advantage is not necessarily having a better model. It is knowing what to generate, how much to generate, what evidence supports it, and when not to generate it.

4. What is genuinely novel versus repackaging?

You need to be particularly careful about how you present novelty.

Google's NotebookLM already supports source-grounded generation, citations and study guides. AskSia advertises handwritten-note summarisation with line-level citations, while Studey offers handwriting transcription review and source-grounded study notes.
blog.google

Therefore, claiming that your invention is cited AI-generated study notes would be weak.

Feature

Assessment

Handwriting recognition

Established technology

Textbook ingestion

Established technology

RAG-based note generation

Established technology

Sentence-level citations

Existing capability

Human correction interface

Established design pattern

Inferring relative topic emphasis from existing handwritten notes

Interesting differentiation

Applying that emphasis to previously unwritten material

Strongest differentiator

Balancing syllabus coverage against personalised depth

Interesting technical problem

Revalidating provenance after human edits

Valuable engineering differentiation

Combining all of these into note continuation

Potentially distinctive product

Your strongest contribution is personalised, evidence-constrained note continuation.

Conventional AI study tool

Textbook

Summarisation

General study notes

Your system

Textbook + existing notes + syllabus

Emphasis inference + coverage constraints

Personalised continuation with verified evidence

There is a legitimate research question underneath this:

Can the relative emphasis observed in a student's existing notes predict their preferred level of detail for unseen course material, without sacrificing syllabus coverage or factual correctness?

If you can demonstrate that empirically, your project becomes more than an application of existing AI technology.

I would not claim that it is a world-first without a much more exhaustive prior-art review.

5. What one student can realistically build in six weeks

Do not build an entire EdTech platform. Build one exceptionally good workflow.

01

Week 1 — Real-world validation

Recruit 10 students. Collect 100 real photographed notebook pages with permission, across at least three subjects. Label representative pages and keep some writers entirely outside development and tuning.

Deliverable: real-world failure report and frozen test set.
02

Week 2 — Reliable ingestion

Support mobile photographs, scanned PDFs, rotation correction and an established OCR or vision model. Allow manual correction of detected headings and topic boundaries.

Deliverable: reliable notebook-to-structured-content pipeline.
03

Week 3 — Generation quality

Improve retrieval, atomic requirement coverage, flexible depth budgets and evidence verification. Explicitly mark unsupported content instead of inventing explanations.

Deliverable: trustworthy generation across three subjects.
04

Week 4 — Product experience

Build a mobile-friendly browser interface, citation inspection, simple note editing and printable PDF export. Eliminate installation requirements for pilot users.

Deliverable: upload-to-export workflow accessible through one URL.
05

Week 5 — Competitive evaluation

Give NotebookLM, a general-purpose LLM and your system the same material and equivalent instructions. Conduct blinded comparisons with 30 students.

Deliverable: comparative results, correction rates and preference data.
06

Week 6 — Campus launch

Distribute through real class groups, observe actual examination usage, publish the evaluation and contact student representatives from other colleges.

Deliverable: real usage, repeat users and a credible public case study.
Engineering and product success criteria

Metric

Proposed target

Real handwritten pages tested

100+

Independent student testers

30+

Exact source quote and page validity

100%

Semantic support of generated claims

≥98%

Atomic syllabus requirement coverage

≥95%

Student preference over generic notes

≥70%

Generated lines requiring correction

Below 10%

Median preparation time saved

≥50%

Time to generate a typical unit

Under 2 minutes

These are initial engineering and product targets, not claims about your existing system. Thirty testers would provide directional evidence, not establish nationwide superiority.

Also, exact quotation validity and semantic correctness must remain separate metrics. A real quotation can still fail to support the generated claim. Editing a line must invalidate its verified status until the evidence is checked again.

6. What I would cut immediately

Component

Decision

Reason

Further handcrafted bullet-detection heuristics

Stop

Synthetic improvements do not establish real-world reliability

Custom OCR engine

Cut

Existing recognition systems are a better use of your time

Complex prerequisite knowledge graph

Defer

A syllabus checklist handles initial coverage requirements

Strict fixed-line budgets

Replace

Personalisation must not force omission of essential content

Multiple keyword-based coverage metrics

Demote

Atomic content coverage is more meaningful

Handwriting appearance generation

Cut

Visual imitation is not the core value

AI chatbot

Cut

Extremely crowded feature category

Flashcards and quizzes

Defer

Dilutes the central workflow

Audio and video generation

Cut

Competing on feature breadth favours larger companies

Native Android and iOS apps

Defer

Mobile-friendly web application is sufficient

Training your own foundation model

Cut

Unnecessary cost and complexity

Supporting every Indian language and course

Defer

Establish one market before expanding

What I would protect at all costs

The existing note-continuation mechanism, student emphasis inference, syllabus coverage, exact source provenance, correction interface, and honest evaluation framework.

Everything else is negotiable.

7. What would actually make India notice?

Imagine publishing the following project results after several months:

1,000 engineering students across 20 colleges.

2,000 real handwritten pages evaluated.

10,000 generated study-note pages.

100% verifiable source references, with separately measured factual support.

A publicly reproducible benchmark against established AI study tools.

Students demonstrably spending less time preparing notes.

Organic adoption across university communities.

Those are aspirational results, not predictions. But achieving them would give you a compelling story for placement interviews, startup competitions, hackathons, research opportunities and technology publications.

You would have evidence of engineering ability, research discipline, product judgement and execution.

My final recommendation

Position the product as:

The AI that finishes your notebook, not another AI that summarises your textbook.

Your biggest mistake right now would be spending another month improving synthetic layout scores before giving the product to real students.

Your biggest opportunity is that you are a student yourself. You have direct access to your target users, their examination patterns, their course materials and their distribution networks. A large technology company cannot reproduce that local access simply by releasing a better model.

Spend the next six weeks making something that 100 students would genuinely miss if you shut it down.

That is a far better foundation for becoming one of India's best student-built projects than adding another twenty technical features.

You said:
Week 2 — Make real handwritten-note ingestion reliable

Build:

Mobile photograph and scanned PDF ingestion.

Perspective correction, rotation correction and basic image preprocessing.

Integrate an existing OCR or vision model rather than developing your own recognition engine.

Editable topic boundaries and headings.

Manual fallback when automatic layout recognition is uncertain.

Measure:

Heading detection F1 score on held-out writers.

Block-type classification accuracy.

Time required to correct a 10-page notebook.

Recognition errors that affect downstream note generation.

Success criteria: At least 85% heading detection F1 and less than two minutes of manual correction per 10 pages.

Abandon condition: If automatic layout inference still requires substantial correction across different writers, stop trying to automate every block type. Let students confirm headings and topic boundaries manually. A reliable semi-automatic system is preferable to an unreliable automatic one.

Your custom layout engine is not the product. It is an implementation detail.

Week 3 — Make note continuation genuinely useful

Build:

Hybrid retrieval using keyword and semantic search.

Atomic syllabus requirement tracking.

Flexible depth budgets that preserve essential content.

Exact source-span and page verification.

Explicit warnings when supplied material cannot support a requirement.

Citation revalidation after student corrections.

Measure:

Metric

Target

Atomic requirement coverage

≥95%

Exact quotation validity

100%

Correct page references

100%

Semantic support of generated claims

≥98%

Lines requiring substantive correction

≤10%

Evaluate on at least three subjects and 100 independently defined atomic requirements. Your existing 23/24 result becomes a regression test, not the primary benchmark.

Abandon condition: If personalised depth allocation consistently reduces coverage or produces less useful notes than a simple syllabus-driven generator, remove it from the default pipeline until you can demonstrate its value.

Personalisation is your hypothesis, not something you are obligated to defend.

Week 4 — Turn the engineering demo into a usable product

Build:

1

Upload textbook, syllabus and existing notes

2

Confirm detected topics

3

Select missing topics

4

Generate cited continuation

5

Inspect and correct generated notes

6

Export and share a printable PDF

Make this workflow accessible through one URL, mobile-friendly and usable without your involvement. Keep document storage temporary by default and clearly disclose any external model processing.

Measure:

Percentage of students completing the workflow without assistance.

Time from upload to usable notes.

Generation failures.

Generation cost per completed unit.

Percentage of completed sessions resulting in an export.

Success criteria: At least 8 out of 10 first-time users complete the workflow independently, with median time below five minutes for a typical unit.

Abandon condition: If students consistently struggle with uploading and organising their material, abandon the multi-document setup as a mandatory first step. Allow textbook-only generation and introduce personalisation progressively.

Do not build a dashboard full of features before this workflow works.

Week 5 — Prove that the differentiation matters

This is the most important week technically. You need to establish whether your central innovation produces better notes, not simply whether your implementation works.

Build a controlled comparison involving four systems:

System

Purpose

ChatGPT with equivalent source material and instructions

General-purpose baseline

NotebookLM

Source-grounded product baseline

Your system without emphasis inference

Ablation baseline

Your complete system

Proposed improvement

Give all systems equivalent source material, comparable length constraints and the same syllabus requirements. Give competing systems access to the existing notes where supported.

Recruit 30 students and conduct blinded comparisons with randomised presentation order.

Measure:

Which output students would actually study from.

Which output best resembles their preferred depth.

Time required to correct each output.

Atomic syllabus coverage.

Citation correctness.

Total preparation time saved.

Success criteria: Your full system should win at least 70% of non-tied paired comparisons against its non-personalised version, without meaningfully reducing factual support or syllabus coverage.

Abandon condition: If students cannot distinguish personalised continuation from generic summarisation, stop investing in sophisticated emphasis inference.

If a basic prompt containing the student's previous notes performs equally well, use that instead.

Thirty students provide directional evidence, not statistical proof of nationwide superiority. Report raw comparison counts, ties and uncertainty.

Week 6 — Launch inside actual Indian college communities

Build:

Shareable, cited PDF exports.

A simple referral link.

Anonymous usage analytics.

Feedback and error-reporting functionality.

A public project page containing your architecture, evaluation methodology, results and limitations.

Start at LNMIIT, where you have direct access to potential users. Then recruit students from four additional engineering colleges.

Distribution channel

Initial target

Your own college

50 students

Four other colleges

50 students combined

Class representatives

5–10 contacts

WhatsApp and Telegram groups

10 relevant groups

LinkedIn

One substantive technical case study

GitHub

Reproducible evaluation and documentation

Distribute it before actual examinations. Do not merely ask students to test your project when they have no reason to use it.

Measure:

Students completing at least one note set.

Students returning for another topic or subject.

Students sharing exported notes.

Users acquired through classmates rather than directly through you.

Cost per successful generation.

Success criteria: These are proposed initial validation thresholds, not established industry benchmarks.

Activated students
100
Completed at least one note set
Repeat usage
40%
Among students with another study need
Organic acquisition
25%
Through classmates and referrals
College reach
5
With genuine completed sessions

Abandon condition: If 100 students try the product during exam preparation but fewer than 15% of those with another study need return, do not expand distribution. Investigate whether the problem is insufficient note quality, excessive setup friction or simply insufficient demand.

Registrations are not validation. Repeat usage is much stronger evidence.

6. What I would cut from the project
Cut immediately

Component

Reason

Further handcrafted bullet-classification heuristics

Five unsuccessful experiments are enough justification to stop tuning synthetic fixtures.

Custom handwriting recognition engine

Existing recognition models are a better use of your time.

Pixel-perfect handwriting imitation

Students need useful content, not artificial handwriting.

Complex prerequisite knowledge graph

Atomic syllabus requirements and retrieval can handle the initial coverage problem.

Rigid line budgets

Essential content should never be omitted to satisfy an aesthetic constraint.

Keyword-based coverage as the primary metric

Measures wording rather than knowledge coverage.

Elaborate synthetic fixture generation

Real handwritten pages are now more valuable than additional synthetic examples.

Fully automatic layout interpretation

Allow manual confirmation instead of demanding perfect automation.

Do not build yet

Feature

Reason

AI chatbot

Extremely crowded and does not differentiate you.

Flashcards and quizzes

Separate product functionality.

AI-generated lectures

Expensive distraction.

Native mobile applications

A responsive web application is sufficient.

Social study platform

Requires network effects you do not yet have.

University administration dashboards

Introduces an entirely different customer.

Custom foundation model

Beyond the resources and requirements of this project.

Support for every Indian language

Validate the initial student segment first.

Automatic exam-question prediction

Difficult to validate and risks undermining trust.

What I would absolutely retain

Student-specific emphasis inference

Subject to proving that it improves the output.

Atomic syllabus coverage

Ensures personalisation does not remove essential knowledge.

Exact sentence and page provenance

Makes generated content independently verifiable.

Human correction and evidence revalidation

Gives students control without silently compromising correctness.

Reproducible evaluation framework

Distinguishes engineering evidence from marketing claims.

Shareable study-note exports

Provides immediate utility and an organic distribution mechanism.
Where you should spend your time
Recommended allocation over the next six weeks

Real-user testing and evaluation

30%

Retrieval and generation quality

25%

Product experience

20%

Campus distribution

15%

Handwriting and layout engineering

10%

The direct answer

If I were building this project, I would reduce the entire product to three promises:

Your incomplete notes become complete.

The generated material follows how you actually study.

Every generated claim can be traced back to your course material.

Everything that does not directly support one of those promises must justify its existence.

Your biggest risk is not that someone builds a better handwriting classifier. It is that students discover they can get equally useful notes by uploading their PDFs to NotebookLM.

Your next six weeks should be spent proving that they cannot get an equally useful outcome as easily elsewhere.

A tool that 500 Indian

---

### My own read against it, 2026-12-14

Opinionated, and separated from its answer on purpose.

**What I agree with, and would act on tomorrow.**

The reframe is right: "finishes your notebook" is the only framing that matches what the code
actually does and that nobody else is doing, because everybody else summarises a source and
this thing continues a person's own structure. The cut list is also right, and for my reasons
rather than its: five hand-built marker rules failed and I have the numbers, so cutting layout
heuristics is not a sacrifice, it is closing a hole. Real pages before more synthetic work is
what I have been asking for across three cycles. And the atomic-requirement metric it pushed me
to build last week is already the primary coverage number, so "demote keyword coverage" costs me
nothing and I have already done half of it.

**What I think is fantasy.**

The milestone ladder (30, 100, then 500 students, five colleges) reads like a growth deck. One
student in exam season gets ten users at his own college if the thing is good, and twenty if he
is lucky and his friends are generous. I would rewrite every number there as "one branch, one
subject, one exam cycle" and treat anything past that as a surprise.

The "student emphasis profile" as a moat is the weakest idea in the answer. A profile needs
repeat usage across subjects to exist at all, and the thing it is defending against (a better
model arriving) is not what will actually happen: what will happen is that the user tries it
once, gets notes that are fine, and does not come back. The real defensible asset is the thing
the answer lists third and does not develop: a frozen set of real handwritten pages with
per-requirement labels and published failure modes. That is expensive to reproduce, it is what a
placement interviewer can actually inspect, and I already have the harness that consumes it.

Week 5 as written ("blinded comparison with 30 students against NotebookLM") is a month of work
with a consent process, not a week. I would cut it and say so rather than pretend a week holds it.

**What I would do first, concretely.**

1. Get the real pages. Ten to fifteen photographed pages from one course, frozen as a test set
   with a note on where they came from and what I am allowed to do with them, and run the
   existing harness on them unchanged. Every number in the README becomes real or becomes a
   stated failure, and that is the one thing that changes the project's category. It needs his
   clearance and his notebook; nothing else in this list does.
2. Turn the deploy into the actual workflow: phone photo in, notes out, printable PDF, one URL,
   pages deleted after the run and the cloud path still off. That is a week, it is the "product
   experience" the answer asks for, and it is the difference between a demo and something a
   classmate can use without me in the room.
3. Write the research claim down as one sentence and test it on the real pages: does the
   emphasis observed in a student's existing notes predict the depth they want for material they
   have not written yet? I have twelve labelled topics and a harness that already says the bands
   are no better than counting pages. Publishing that null result honestly is worth more than
   another feature, and if it comes out positive it is the whole project.

**What I would keep from its answer even though it did not emphasise it:** the line that exact
quotation validity and semantic support must stay separate metrics, and that editing a line
invalidates its verified status until the evidence is rechecked. The screen already says the
first half of that; the second half is a real gap in my implementation, not in my honesty.

## 2026-12-14 · The badge now follows the re-check

An edited line kept its citation and kept a supported badge, and the screen said in
small print that the two are not the same thing. That is a contradiction with the
badge winning, and it was the one place where the claim this project rests on was
weaker in code than in prose.

Now: saving an edit re-runs the verifier on the new words against the same quote,
stores the result beside the edit, and the badge follows it. An edited line reads
"supported, re-checked" only when the quote supports what the person wrote, and
"edited, not re-verified" when it does not, whatever they pressed. The detail panel
shows the check on the generated line and the check on the edited line separately,
and marks a line kept on a person's judgement as exactly that.

Tests cover both directions: an edit the quote cannot support ends `unverified` with
basis `recheck_failed`, and an edit that is the quote itself ends `supported` with
basis `recheck`. Suite 64 passing, faithfulness unchanged at 17/17 first pass.

The limit is stated rather than hidden: the re-check is the same verifier that wrote
the line, so it inherits the same blind spots. A second, differently written check
is the honest next step for this path; a stronger badge is not.

## 2026-12-14 · The hosted demo stops pretending it has a database

Verifying the re-check on the live URL turned up a bug I had documented rather than
fixed: the hosted function keeps SQLite in `/tmp`, which is per instance, so two
requests can land on different instances. I hit it directly. A run created on one
instance answered 404 for its own data from another, and a save appeared to do
nothing at all.

Checked the store options before choosing: his Vercel account already has a Blob
store (public, created June, attached to another project), and a marketplace
database would mean a third-party account. Neither is worth it for state that is
synthetic and regenerable in two seconds, and the owner's rule is free tier only.

So the hosted copy is stateless by design now: a mark is written to this browser's
local storage first and to the server second, the screen renders the server's lines
merged with the browser's marks, the counts come from the merged set, a run the
instance has not seen rebuilds through `/demo` instead of 404ing, and the screen
says in one line that the hosted copy keeps nothing. Locally nothing changed: marks
go to the database.

Verified live after the change: an unsupported edit shows "edited, not re-verified",
an edit that is its own quote shows "supported, re-checked", and the counts update
in the browser even when the POST cannot reach the run. Suite 64 passing.

The real workflow needs a real store, because uploaded pages are not regenerable.
That is the next decision, not this one.

## 2026-12-14 · The printed page first

The owner's instruction was to design the printed output before the upload, on the
grounds that a student who photographs ten pages and gets six bullets has been given
a toy. So this cycle built the sheet and not the upload.

`GET /review/<run_id>/print.pdf` renders an A4 page from the claims the screen
already shows: a title block with the depth and the textbook pages used, subsection
headings taken from each line's own heading path, one bullet per line with its page
reference, a block naming the syllabus outcomes the section does not touch at all,
and a footer saying a page number is where the sentence came from, not proof that it
supports the line. I looked at the rendered page as an image rather than trusting
the PDF call, fixed a bullet marker that landed between wrapped lines, and added
subsection grouping after seeing the first version come out as a flat list.

Two honest limits are on the sheet and in the code comments. The "does not touch"
test counts one content word, which is weak and stated as weak: a stricter rule
listed outcomes whose subject plainly appears, because outcome text carries filler
("the three traversals") that no note would repeat. And a single section is a thin
sheet, about a third of a page; a unit is what a student prints, which is the next
piece of work.

Store options for the upload, for the owner to choose from, with nothing created:
1. No store at all. Upload, process and return the PDF in one request; nothing is
   kept. This is the most private option and needs no account, but a long unit could
   outlive the function's time limit, and the student cannot come back to the run.
2. The Vercel Blob store already on the account. Free, no card, but public URLs, so
   a photographed page would be readable by anyone who guessed the URL.
3. A marketplace Postgres (Neon or similar). Free tier exists, but it is a
   third-party account, which the owner said needs his approval first.

My recommendation is 1 for the first version: it matches "pages deleted after the
run" exactly, costs nothing and creates nothing, and the limitation (no coming back
to a run) is honest for a tool whose output is a file the student already has.

## 2026-12-14 · The borrowed heading

The owner read the printed sheet and caught something I had not: under "3.1 Binary
Trees" the sheet printed "2.3.1 Base case and recursive case". That line is a
deliberate bridge to an earlier section, so it belongs on the sheet, but printing a
2.3 heading inside 3.1 with no note reads as a mistake on paper and a student would
see it in the first second.

Picked the labelling option rather than the dropping option. Dropping foreign lines
would hide the callback and make the paper disagree with the review screen; moving
them to an appendix would break the argument where they are used. So the heading now
carries its own section: "2.3.1 Base case and recursive case (from section 2.3)",
and a line whose span belongs to the printed section prints exactly as before.

A test builds a two-claim sheet, one local and one borrowed, and asserts both
headings appear and that the borrowed one carries its section. Suite 67 passing. The
one-content-word test for "does not touch" is untouched and still labelled weak in
the code and on the sheet; it is not allowed to read as a strong claim.

Store: option 1, no store, chosen. Upload, process, return the PDF, keep nothing.
The Blob store stays untouched, and if accounts and history ever matter, the store
adapter is the seam a real database slots into.

## 2026-12-14 · The upload path, and the thing it cannot do

Built the request-scoped pipeline the no-store design asks for. `POST /upload` takes
JSON: a section id and a list of pages, each a base64 image plus its text. It writes
them only into a temporary directory made for that request, runs the same ingest and
section pipeline against it, renders the printable sheet, and deletes the directory
before responding with `cache-control: no-store`. A test compares the
`/tmp/notes-upload-*` set before and after a six-page upload and asserts it is
unchanged, so "nothing kept" is measured rather than claimed. Six pages in produce a
2,488-byte sheet with the same lines, page references and borrowed-heading label as
the fixture demo.

The part worth saying plainly: this build cannot read a photographed page's text. The
layout code reads pixels, but the characters come either from a fixture sidecar or
from the cloud vision path, which is off by instruction. So a page with no text is
refused with a 422 that names the reason instead of being guessed at. Two honest
routes out, both needing a decision rather than a cycle of work: turn the cloud vision
path on for material he clears and supplies a key for, or run a local recogniser,
which is a research project. Until then the upload works for pages that arrive with
their text, which is exactly what a browser-side OCR or the phone's own text
extraction can hand over.

Also fixed while wiring this: `ingest_all` now accepts an explicit page list, so the
pipeline runs on material that never touches the fixtures directory and nothing has to
be copied into the repo to be processed.

## 2026-12-14 · The upload page, and a flag that stays off

Route 0 built end to end. `/upload` is a browser page: pick page photos, pick one text
file per page, choose a section, get a PDF back. It disables its button when a page
has no text and explains, per page, why: this build reads layout from a photo but not
handwriting, the cloud vision path is off, there is no local recogniser, so the page
needs its text alongside it. A student who reads that learns what the tool is; a
student who gets a bare 422 learns nothing.

The upload contract also gained an explicit `ocr` field, defaulting to `local`. Asking
for `cloud` returns a 409 on any deployment without a configured key and with the
cloud path off, which is every deployment today, and an unknown value is a 400. The
flag exists so turning the cloud path on later is a switch rather than a rewrite, and
it is refused by default so no deployment can drift into sending someone's pages off
the machine because a request asked politely. Nothing in the UI mentions it, and
nothing will until he says yes out loud.

72 tests passing, including the page's explanation, the 409, the 400, and the
temporary-directory check that proves the upload keeps nothing.

## 2026-12-14 · A unit, not a section

Two things the owner caught on the upload page were worth more than the feature I was
about to build next: the text files were labelled "(optional)" while the tool requires
them, and "Section 3.1" was a free-text box with no hint. Both are fixed. The label
now says required and the same block says why (this build cannot read handwriting, so
the text has to arrive with the photo), and the section box is a picker fed by a new
`GET /sections` endpoint that lists the textbook's own sections.

Then the unit: the upload takes a list of sections, ingests the pages once, runs each
section, and returns one PDF with a contents page, one page per section, and the
"does not touch" block at the end of each. Six pages to three sections gives a
four-page document. I looked at the extracted text of the rendered PDF rather than
trusting the call, which caught a trailing page that held nothing but a footer line;
the footer now sits on the contents page instead.

74 tests passing: the contents line and page count, the sections endpoint, the
required label, the 409 on the cloud flag, the 400 on an unknown mode, and the
temporary-directory check that keeps proving the upload stores nothing.

Still open and small: page numbers on the sheet and page numbers beside the contents
entries. A printed unit that cannot be navigated by page number is half a document.

## 2026-12-14 · The unit becomes navigable, and the README catches up

Three things from the owner's read of the four-page unit, all fixed.

The real defect was subsection order: 3.2 printed 3.2.1, 3.2.3, 3.2.2, 3.2.4, because
selection order was leaking into print order. Subsections now sort by their own
numbers. The first fix I wrote sorted every heading by number, which moved the borrowed
2.3.1 line above 3.1.1 and made a worse bug than the one I was fixing; borrowed
headings are now excluded from the sort and follow the section's own subsections.

The status line on the upload page still said "add the text files if you have them",
which contradicted the required label two lines above it. Fixed, and a test now asserts
that the phrase cannot come back.

Page numbers: the unit is rendered twice. The first pass finds where each section
starts and how many pages there are; the second prints contents entries with their
page ("3.2 Balanced Search Trees ... page 3") and a "page n of m" footer on every page.
The first version counted one page too many because the trailing showPage opens a blank
page, which I only caught by reading the extracted text of the output rather than
trusting the call.

README brought in line with what the tool is now: the opening now says what `/upload`
does, what the printed unit contains, that nothing uploaded is stored, and that it
cannot read handwriting so the text has to arrive with the page. The demo script table
stays the delivered cut's narration, with a note above it saying what the cut does not
show, because the product has moved since it was recorded: upload page, printable unit,
nothing stored.

76 tests passing.

## 2026-12-26 · Round 1 critique from his ChatGPT, and what it changed

Asked for a hard critique against the "full-fledged, not a demo" bar. It answered with six
numbered items and a table classifying every published number. Its classifications, which I
have adopted as the frame for the next rounds: line detection and block agreement are training
performance (thresholds fitted on the pages measured); emphasis 6/12 equals a constant
predictor; extractive faithfulness 17/17 is provenance, not relevance; the graph's 1.00 over
hybrid's 0.75 is one prompt; the checker's 12/12 shares an author with its labels; the local
refusal result is failed discrimination rather than evidence-independent refusal, because the
model also refused 7/10 when the evidence answered and produced zero verified answers either
way.

Its most damaging point, and the one I acted on immediately: the verifier checks that the
tokens are present, not what they mean. It predicted that "ordinary BSTs guarantee O(log n),
AVL trees may need O(n)" would pass against the reverse. D47 measures the prediction: 17 of 22
minimal pairs accepted, including every entity swap and every quantifier change.

Its ranking of next work: independent answerability and verifier benchmark first, then
simplify emphasis and correct the claims, then reproduction automation, then real handwriting,
and cut local-model prompt engineering entirely until extraction is shown to be deficient.

What I am not doing: its suggestion to re-scope the product description is already what the
README says, so it would be a second correction for one defect. What I am deferring: deleting
the composite emphasis score. The critique is right that 6/12 loses to a page count, but the
labels are twelve and the baseline wins by two, so removal is a claim of its own and deserves
the paired comparison it asks for rather than a deletion on the strength of one table.

## Round 34: the first word of a line is not a marker

The fourth page set's 19/26 block typing broke down into seven failures, and six of
them were the same defect: the marker detector takes the first inter-word gap on a
line, so a prose line starting with a word wide enough to pass `marker_width >= 20`
is typed as an example. "the lower bound is a counting argument" was read as an
example because "the" is 33 pixels wide. A human never makes that mistake, because
a marker is a token and a word is a word.

The fix is one test on the recognised text: if the ink read as a marker is followed
by a plain word of three or more letters (and not eg, ie, ex, nb), the ink is the
line's first word. A trailing colon keeps the marker, because "check:" is a written
label on the fitted pages and the rule without that exception cost one line there.

Three measurements, because the trade was not obvious:

| Variant | fitted | second | third | fourth |
| --- | --- | --- | --- | --- |
| shipped before | 60/65 | 27/33 | 12/20 | 19/26 |
| word test only (shipped) | 60/65 | 25/33 | 13/20 | 21/26 |
| word test plus a content rule for examples | 59/65 | 26/33 | 13/20 | 21/26 |

The content rule ("a line with a number, call or operator is an example") reached the
same fourth-set number but cost a fitted line and made every numbered line containing
a digit an example. It is recorded as rejected rather than deleted, because the next
round will be tempted by it again.

What the round proves: the marker rules' failure on unseen renderers is not the
thresholds being wrong by a few pixels. It is that width alone cannot tell a marker
from a word, and the fix for that is a token test, not a wider band. The unseen
number moved 0.731 to 0.808 while the fitted number stayed at 0.923.

What it does not prove: that 0.808 generalises further. The rule was written in
response to this set, so the fourth set is now as contaminated as the second. The
remaining five failures there are two bullet lines labelled numbered, one line the
math test does not catch ("rooms = max overlap"), and "bellman ford" read as a
heading where the label says subheading. A fifth renderer is the next clean test.

## Round 35: a fifth renderer, and a fix measured and refused

Four page sets, all contaminated: the first was fitted to, the second took two
rounds of fixes, the third named the marker defect, the fourth named the first-word
defect. None of them can say whether the layout code generalises any more, so this
round drew a fifth: monospace hand, plain paper with one vertical margin rule,
`o`, `(a)` and `e.g.` markers, 40 px indent, 900 x 1250 page, three pages, 23 lines.

The clean number: line detection 23/23, block typing 10/23 = 0.435. Against 0.923
fitted and 0.758, 0.650, 0.808 on the older sets. That is not a threshold being a
few pixels out. Eleven of the thirteen failures are a non-bullet line typed as a
bullet, because on a monospace page a written marker's first glyph is narrower than
the 14 px single-glyph cut: "(a)" measures 4 px at its "(" and "e.g." 10 px at its
"e", and so does a heading's "5".

The obvious fix is to check size before the marker, which is the order the classify
docstring has claimed since the rule was written. Measured across all five sets it
loses: fitted 60/65 to 57/65, second 25/33 to 24/33, third 13/20 to 12/20, fourth
21/26 unchanged, fifth 10/23 to 14/23. Five lines lost on the older sets for four
gained on the new one. Not shipped, and recorded here rather than deleted, because
it is the fix the next person will reach for.

What the round proves: the geometric marker rule has one structural weakness and it
is not a threshold. A letter-shaped bullet ("o") and the first glyph of a written
marker are the same ink, and a page that uses both cannot be won by reordering the
tests. The next fix needs information the ink does not carry: the margin token
itself, recognised rather than discarded.

## Round 36: a bullet is the shape the page repeats

The fifth renderer's 10/23 was eleven non-bullet lines typed as bullets, and the
reason was structural: on a monospace page a written marker's first glyph is 4 to 13
pixels wide, which is exactly where a letter-shaped bullet sits. The ink is the same,
so the geometric tests cannot be reordered into a win (round 35 measured that: five
lines lost on the older sets for four gained).

What the ink does carry is repetition. A bullet is the same glyph on every line it
marks; a written marker changes from line to line. So each marker's ink is reduced to
a 4x4 occupancy grid, the grids on a page are grouped with a tolerance of five cells
out of sixteen, and the width-based bullet test now only fires when the page repeated
the marker's shape. A page with one marker has nothing to repeat against, so an empty
signature leaves the old rule in charge.

Result: fitted 60/65 unchanged, second 25/33 to 27/33, third 13/20 unchanged, fourth
21/26 unchanged, fifth 10/23 to 13/23. Sum over the five sets 129/167 to 134/167.

Two things worth keeping. The first version used an exact signature match and grouped
almost nothing: five bullets on one page produced five distinct signatures, because the
same glyph is never drawn in exactly the same place twice. Coarsening the grid to 4x4
and allowing five cells to differ is what made the signal usable, and the sweep over
tolerance and minimum count is published in the log because that choice was fitted.

The second is the honest limit. The signal is per page. A page that uses "e.g." twice
and a bullet nowhere will read both examples as bullets, and two of the fifth set's
remaining failures are exactly that. Recognising the margin token, rather than
inferring it, is still the fix that would close this class.

## Round 37: the failures, counted, and one of them fixed

The plan was to build a marker alphabet by template-matching margin ink. Before
building it I counted what was actually failing across the four independent sets, 28
lines: four formulas typed as prose, bullet or numbered; six examples typed bullet or
prose; two numbered lines typed bullet; three bullets typed numbered or prose; four
lines labelled `uncertain`; two size-band disagreements; seven others. The marker
shape was not the biggest remaining problem, so the alphabet was dropped.

Two things came out of the count. First, a fix: the existing formula test is the share
of non-letter characters, and short formulas with function names fail it (`T(n) = 3n +
2 log n` is 0.46). A line with two or more operators is a formula. That moved the
fitted set 60/65 to 61/65 and the fifth set 13/23 to 15/23, with no set losing a line.

Second, a measurement defect in my own reporting: one line per independent set is
labelled `uncertain`, and `classify` has no such output, so those four lines are
guaranteed failures. Every layout number I have published has counted them. The
README now carries both readings, as labelled (0.938, 0.818, 0.650, 0.808, 0.652) and
over decidable lines only (0.844, 0.684, 0.840, 0.682 on the four independent sets).

And one thing I could not fix: the same text is labelled two ways. `load factor =
entries / buckets` is a symbol on the fifth set and a bullet on the third. One such
conflict exists, so it is not a big ceiling, but it means the symbol class cannot be
made clean by rule: two of the lines a stronger formula rule would re-type are
labelled bullets elsewhere.

## Round 38: the fixtures were drawing a marker twice

The round was meant to fix the "example typed bullet or prose" class. Looking at the
lines, one of them read "eg eg three jobs in one room finish in two slots" on the
page. The generators store the marker in the line's text as well as drawing it, so
every example line on the third, fourth and fifth sets was drawn with its marker
twice. The second set never was, because its example marker is "ex) " and its texts
never repeat it.

A doubled marker is twice as wide, and the width is what the classifier uses to tell a
written token from a bullet, so those lines were typed correctly by accident. The
fourth set's 0.808 included three lines of that.

The fix belongs in the generators: the text field is the line without its marker.
After regenerating and re-measuring with the classifier untouched, the fourth renderer
is 18/26 = 0.692, and the other four sets are unchanged: 61/65, 27/33, 13/20, 15/23.
All five sets together go from 137/167 to 134/167. The correction is downward, on the
set whose number was most inflated, and it is published as a correction rather than
quietly replaced.

Two lessons. A fixture is code and needs the same scepticism as the classifier: this
one survived four rounds of measurement because the error made the code look better.
And a number that improves for the wrong reason is worse than a number that is
honestly low, because it hides the class of failure that is actually there. The
example class is still open, now against correctly drawn pages.

## Round 39: counting what the layout code cannot see

Three signals were measured against the example class and none separated it: the
marker's width, its extent against the line's glyph height, and whether the page
repeats its ink shape. The reason is in the fixtures. A written marker is a short word
drawn in the same hand as the text, so on the page it is a word, and the only thing
that tells it apart is the character string, which the pipeline never reads.

So the round counted instead. Over the 102 lines of the four independent sets: heading
8/8, subheading 11/13, bullet 36/37, numbered 0/10, example 1/10, symbol 4/6, prose
10/11, uncertain 0/4, margin 3/3. Overall 73/102 = 0.716.

That table is worth more than another threshold. It says the layout code is good at
every class it can see and blind to exactly one thing: the presence of a written
marker. The two written-marker classes are 1/20 together, and if they were typed
correctly the same 102 lines would be 91/102 = 0.892. It also shows the ceiling the
labels impose: `uncertain` is 0/4 by construction.

The decision, written down as D66: stop adding marker heuristics. Four attempts have
now been measured (first-token rule, instance rule, repetition, clustering) and the
next honest step is a marker-token recogniser, either a small template library drawn
from the same hands or a character recogniser over the margin crop. That is a
different kind of work from the last eight rounds, and it needs a labelled set of
margin tokens to measure against, which does not exist yet.

## Round 40: what a marker-token recogniser would be worth

D66 said the fix for the written-marker classes is a recogniser, not a threshold. This
round measured one before writing it into the pipeline.

Fifty-seven marked lines over fourteen pages from four hands, each contributing a crop
of its margin ink labelled with the token its generator drew. Crops resampled to a
12x12 ink grid, one page held out at a time, nearest template wins: token accuracy
47/57 = 0.825, and the same 47/57 when the token is mapped to a block type. The shipped
classifier on exactly those lines is 37/57 = 0.649. The template set is nine tokens and
twelve token-and-hand combinations, small enough to ship as a table.

That is the first measurement in four rounds that says the written-marker class is
reachable. It also explains itself: all ten errors are the crop being cut short at the
first inter-glyph gap. `1)` loses its bracket and is read as `x` three times; `e.g.`
keeps only its `e` and is read as a dot twice. The recogniser does well despite the
crop, not because of it, and widening the crop to the word space after the token is the
next measurement. That defect has been limiting every width-based rule since round 34,
so fixing it once would pay twice.

Nothing was wired into `classify`. The number published here is a measurement of a
component, not of the pipeline, and the estimate for the pipeline (0.716 to about 0.814)
is labelled as an estimate.

## Round 41: one cut for the rules, another for the recogniser

Round 40's ten recogniser errors were all the same thing: the crop stopped at the first
inter-glyph gap, so "(a)" was cropped to its "(" and "e.g." to its "e". The fix looked
like one constant. The sweep showed it is two.

Raising the gap to 6 px everywhere takes the recogniser from 47/57 to 52/57 and the
second renderer from 27/33 to 28/33, but it also takes the fitted pages from 61/65 to
59/65, because the width rules were fitted at the narrower cut. At 7 px and beyond the
marker starts swallowing the first word of the line and the numbers collapse.

So there are now two cuts. `MARKER_GAP = 5` still decides where a marker ends for the
width rules, and every block-typing number is unchanged. `MARKER_TOKEN_GAP = 6` decides
where the crop handed to a recogniser ends, so a written token is whole in the crop. The
recogniser reads 52/57 = 0.912; the classifier reads exactly what it read before.

The general lesson, which is D66 again in miniature: the features a threshold rule uses
and the evidence a recogniser needs are not the same evidence, and coupling them behind
one constant made both worse. Splitting a constant is cheap; discovering later that a
recogniser was starved by a threshold's fitted value is not.

Five recogniser errors remain. Four are the fifth set's monospace "e.g.", whose first
gap is wider than 6 px, so the crop still stops at the "e"; the fifth is a "1)" read as
"x". The next round wires the recogniser into `classify` with templates held out by
page, which is the first change that would move the block-typing number through
recognition rather than through another threshold.

## Round 42: the recogniser works within a hand and not across hands

Round 41's 0.912 was measured with one page held out and templates from the other pages
of the same hands. This round wired the recogniser into `classify` and asked the harder
question: build the table from three hands, score the fourth. Result: no change at all,
73/102 with and without, on all four sets.

The reason is not that it answers wrongly. It never answers. Measured on the fifth set
with templates from the other three, the nearest template is 28.1 grid cells away at
best and 39.0 at the median, against a 26-cell threshold, so every line falls back to
the rules. Within a hand the nearest template is a few cells away.

Two measurements now sit next to each other and say different things, which is the
useful part: a template table transfers between pages of one hand (52/57) and not
between hands (it stays silent). For the product that is not bad news. A notebook is one
hand, and its first labelled pages are exactly the templates it needs. What it rules out
is shipping one table for all handwriting.

The recogniser is kept out of the eval, so nothing published moved: fitted 61/65, second
27/33, third 13/20, fourth 18/26, fifth 15/23, confusion 73/102. The code and both
measurement scripts are committed, so the next step is a better descriptor rather than a
better table. A 12x12 occupancy grid is not robust to a change of font or stroke width;
an aspect ratio plus a projection profile, or a moment-based shape descriptor, is the
next thing to measure on the same split.

## Round 43: the descriptor was the problem, not the idea

Round 42's template table never fired across hands. The cause was the descriptor: a
12x12 occupancy grid records where ink falls in a fixed frame, so the same token in
another font at another size lands in different cells. Replace it with eighteen numbers
that describe the shape inside the ink's own bounding box, an aspect ratio, a density,
and horizontal and vertical projection profiles, and the same table starts working.

Leave one set out, templates from the other three: second renderer 27/33 to 29/33, third
13/20 to 14/20, fourth 18/26 unchanged, fifth 15/23 to 17/23. Over the four independent
sets, 73/102 to 78/102. The grid descriptor spoke on one line out of 102; this one speaks
on 55.

The shape of the gain is worth reading in the confusion matrix. Numbered and example go
from 1/20 to 7/20, bullets reach 37/37, and prose drops from 11/11 to 8/11. Three prose
lines whose first word resembles a token are now typed as that token's class. That is the
same first-word problem as D61, now visible from the recogniser's side, and the fix is
the same kind of rule: refuse when the crop is wider than a token can be.

It is wired into the eval, with a fresh table built per scored set from the other three,
so no page set is scored against templates from its own pages. The fitted pages stay at
61/65 because they carry no token metadata; that is stated rather than papered over.

## Round 44: what the recogniser cannot be talked out of

The prose cost from round 43 looked fixable by refusing crops that are too wide or too
busy to be a token. It is not. On the 55 lines the recogniser speaks on, the correct and
wrong answers have the same median aspect ratio (0.54 against 0.59) and the same median
glyph count (1 against 1). A token in one hand is as wide and as busy as a short word in
another, which is the wall the width rules hit in round 34, met again from the other side.

The second attempt gated the recogniser behind the width test, on the reasoning that
bullets are the class the rules get right. That gives 76/102 against 78/102 ungated: it
removes the wrong overrides and also the fifth set's two real gains, which come from
bullets whose crop is a written token the width test cannot see.

So nothing shipped, and the trade stays as published: numbered and example 1/20 to 7/20,
bullets 37/37, prose 11/11 to 8/11, overall 73/102 to 78/102.

The useful residue is a boundary statement. The recogniser cannot be made safe with
evidence from inside the crop, because at this resolution a token and a word are the same
evidence. The next signal has to come from outside it, and the pipeline already measures
one: a real marker's body starts at the column every other line starts at, while a prose
line's first word pushes its body one word further right. That is measurable with
`text_start`, which the line already carries.

## Round 45: the last evidence source inside the page, and its limit

D71 left one signal untried: the page's text column. A marker's body should start where
every other line's body starts, while a prose line's first word pushes its body one word
right. Every line now carries `text_start` and a `body_at_column` flag computed from the
page's modal body start.

Over the 90 marked lines of the four independent sets, 13 have their body at the leftmost
column and 77 do not. The signal is not weak, it is inverted: these fixtures draw markers
inline, so the leftmost column belongs to unmarked lines and a marked line's body begins
one marker-width to the right. On real notes, where markers usually hang in a margin, the
hypothesis would hold; on these pages it cannot.

That closes the list. Position, width, ink shape, ink repetition and token shape have all
now been measured against the written-marker class. The first four cannot separate it
because of a fixture convention, and the fifth, the shape descriptor, took numbered and
example from 1/20 to 7/20 at the cost of three prose lines.

The conclusion is about the loop rather than about the code: synthetic pages have taught
what they can. The remaining layout error is a marker convention these fixtures chose.
Real notebook pages were asked for several rounds ago and would settle both the convention
and whether any of these thresholds survive real ink. Until they arrive, the honest work is
to stop tuning layout and take up something the fixtures can still measure.

## Round 46: a bigger probe, a control, and two verifier bugs

Layout work is closed for now (D72), so this round went back to the verifier, where one
number had been resting on two cases: the bad-citation probe ran on the first section and
paired adjacent spans inside it.

It now pairs every span of every section with a span from the next section, and it carries
the control it always needed: the same quote against its own span must be accepted. Without
that control a checker that withheld everything would score 100%.

First run: 25/25 wrong citations withheld, 9/10 correct ones accepted. The probe found
what the small version could not. Three self-citations were being rejected as
`contradicted`, from two narrow bugs in the D47 relationship checks. The bound-subject
check used `quote.find`, which returns the first occurrence, so a quote carrying `O(n)`
twice had the claim's second compared against the quote's first. The guarantee check fired
on "not guaranteed" in the quote without asking whether the claim's universal was also in
the quote, which for a self-citation it always is.

After the two fixes: control 10/10, probe still 25/25, faithfulness still 17/17 extractive
and 17/17 after repair for the naive writer, checker against the hand audit still 12/12,
tests 142.

The lesson is about probes, not about this checker. A probe with no control cannot tell
"catches everything wrong" from "catches everything", and a probe with two cases cannot
tell either. Both were true here, and both were hiding a real defect that cost a supported
line.

## Round 47: a second label set, and what it says the checker cannot do

First, the three repairs the naive writer needed this round, read one by one. All three are
correct catches: a claim that dropped "when every node has only one child", a claim saying
O(1) where the quote says O(log n), and a claim that dropped "when all keys collide". So
the verifier was right and the writer was wrong, which is the story the note already told.
The interesting work was elsewhere.

The checker's 12/12 was a same-session consistency check, so this round wrote a second
label set from the notes, stating the labelling rule before looking at any verdict: twelve
pairs, six supported, three insufficient, three contradicted. Result before any fix: 8/12.
Supported 6/6 and insufficient 3/3, contradicted 0/3.

The three misses are exactly the failure a reader would call a mistake: a stack described as
first-in-first-out, an inverted load-factor ratio, and separate chaining described with open
addressing's behaviour. The first is fixable without a model, because it is a compound whose
tokens match the quote's except one, so `_swapped_compound` now reports it. That took the set
to 10/12. The other two need semantic knowledge: knowing that a ratio is inverted, or that a
description belongs to another scheme, is not a regex.

The number worth carrying: the checker's agreement fell from 1.0 to 0.833 the moment the
labels stopped being written by the same reading that wrote the checker. That is the size of
the bias a same-session audit hides, and it is why the README now carries both numbers next
to each other.

## Round 48: the checker, measured on 32 pairs

Round 47's label set had three contradictions, which is not a rate. This round wrote twenty
more pairs, same discipline: quotes copied exactly from the notes, claims in my own words,
labels decided before any verdict was looked at.

First run: 14/20. Supported 7/7, insufficient 4/7, contradicted 3/6. The six misses read
like a list of things a checker without semantics cannot do: a claim that keeps one clause
and drops the cost, a claim that keeps an upper bound and drops a lower one, a claim that
turns "some compilers" into "a compiler", a claim that says "twice" where the quote says
1.44, a claim that names a data structure the quote never mentions, and a claim that states
a positive where the quote states a prohibition.

One was fixable without a model, and it is a nice one: the number extraction ignored
multiplier words, so "twice log2 n" carried no number at all. Reading "twice", "three times"
and "double" as the numbers they mean took the set to 15/20, and it also makes "twice log2 n"
and "2 log2 n" compare equal, which is right.

Across both sets, 32 pairs: supported 13/13, insufficient 7/10, contradicted 5/9. That is
the honest shape of the checker. It is trustworthy when a claim restates its quote, fair when
a claim drops a condition, and close to a coin flip when a contradiction is expressed in
different words.

The five contradictions it still accepts all need the same thing: knowing what a sentence
means rather than which words it shares. That is the first place in this project where a
model would earn its cost, and the 32 labelled pairs now exist to judge whether it does.

## The ChatGPT review of the two open decisions, and what changes

Daksh answered the two questions I had put to him by having his ChatGPT review them. The reply is
saved verbatim in `critique/2026-12-27-chatgpt-design-decisions.md` and the two decisions are
recorded as D76 and D77.

On the depth band it picked labelling about twenty more topics and re-fitting, with conditions I
had not imposed: explicit band criteria written down first, topics from more than one course, simple
baselines beside the composite, some topics unseen during fitting, thresholds frozen before scoring.
Its reframing is the part worth keeping: notebook emphasis and required study depth are different
variables, because a student writes half a page about something they already know. Emphasis should
set the level of detail, the user should set the depth, and the syllabus should act as a coverage
constraint rather than a replacement. That is a better answer than either of my options.

On the refusal rate it rejected the question and the sample. At twenty probes, 12/20 is 60% with a
95% interval of 39 to 78%, and 0/20 is 0% with an interval of 0 to 16%: a diagnostic, not an
estimate. It wants a balanced 200-probe set with four outcomes per probe, and it wants the product
question asked instead: at what coverage does the pipeline keep the unsupported rate acceptable. Its
architecture answer is a span selector with an explicit NONE, so the model chooses evidence instead
of composing propositions, with a model in the checker deferred until that architecture's residual
errors are known.

Both recommendations cost more than the options I had framed, and both are more honest about what
the current numbers can support. The next rounds follow its order: a frozen balanced probe set,
then span selection, then a three-way writer comparison on identical probes, then the checker by
residual category, then the topic labels.

## Round 49: the probe set the review asked for, and the baseline on it

The review's first step was a frozen, balanced probe set, because twenty probes cannot
support a rate. This round built it from the notes: 153 probes over six categories, hash
frozen, covered by tests that fail if it drifts. The review asked for 200 and the source
gives 153; the missing 47 are ratio and negation sentences that one textbook unit and six
note pages do not contain, and I recorded the gap rather than padding it with paraphrases,
which is exactly the failure the review warned about.

The baseline is the interesting part. The shipped pipeline scores 64/153, interval 0.34 to
0.50. Supported 40/40, dropped conditions 12/21, inverted ratios 6/10, entity swaps 6/30,
negations 0/12, missing evidence 0/40.

The last row is not a measurement: the extractive writer copies a span and has no refusal
path, so it cannot score anything else. It is labelled as such in the run record, and the
span selector is what will measure it. Everything else is the checker, and the pattern from
the 32-pair audit holds at four times the sample: strong on restatements, weak on dropped
conditions, and nearly blind to entity swaps and negations, which are the two categories
that need the meaning of a sentence rather than the words it shares.

The intervals are half the point. At ten inverted-ratio probes the interval is 0.31 to 0.83,
so the honest sentence is "between a third and five sixths", not "60%". That is the habit
the twenty-probe refusal number lacked.

## Round 50: the selector, and the number that flatters it

The review's step two is a span selector with an explicit NONE. No model is reachable here, so I
measured the floor instead: retrieval ranks spans, a score threshold chooses a span or NONE, and
the shipped checker decides whether that span supports the claim.

The first thing that came out is a trap worth keeping. A selector that refuses everything scores
113/153 = 0.739 on the probe set at zero coverage, which is higher than the extractive pipeline's
64/153. Correctness without coverage would have made refusing everything look like a 0.32
improvement. That is the same species of error as the twenty-probe refusal rate, and it is now
printed in the table and pinned by a test.

The row that means something: answering only the most confident 39% gives 60 answers, 24 correct,
36 unsupported. Among the answers the selector gives, 60% are wrong. The reason is not the
selector. Sixteen of forty supported probes are refused because retrieval did not rank the right
span first, and thirty-four of seventy-three altered claims are accepted because the checker
cannot see the difference.

So I am departing from the review's order in one place, and saying why. It put the selector before
improving the checker; on this pipeline the selector's answer rate is decided by the two components
around it, so measuring it now measures them. The checker by residual category is next, and the
selector gets re-measured after it.

## Round 51: the two worst categories, halved

The probe set said where the checker fails: entity swaps 6/30 and negations 0/12. Both are the
same shape of failure. Every word matches except the one carrying the meaning, so nothing that
compares words notices.

Two checks, both narrow enough to be explainable in a sentence. A claim that names a domain term
the quote never names, while the quote names a different term of the same kind, is stating
something else; the check stays silent when the claim also names the quote's own term, because
then it is narrowing. And a claim that states the positive of a prohibition is contradicted, but
only when it reuses two or more of the words the quote negates, so "does not grow with n" still
supports a claim that keeps its words.

Probe set 64/153 to 82/153, entity swaps 6 to 18, negations 0 to 6, supported still 40/40. The
three hand-labelled audits moved the same way and none regressed: 12/12, 11/12, 17/20. Everything
downstream held.

The first version of the entity check was too blunt and rejected a legitimate narrowing, "the
nodes of a singly linked list need not be contiguous" against "the nodes need not be
contiguous". That is the difference between a rule that catches swaps and a rule that punishes
specificity, and the fix is one condition: a claim that mentions the quote's own subject is
adding to it, not replacing it.

The round also found a fixture bug: four of the thirty wrong-entity probes were unaltered copies
of their quotes, because the generator's swap sometimes changed nothing. Fixed in the generator,
the probe file regenerated, and both the before and after numbers are measured on the corrected
set. That is the third fixture bug this loop has found, all of them of the same species: an
artefact that made the code look better than it was.

## Round 52: no model here, one more rule, and a rule refused

The honest first line of this round is that nothing is reachable. No Ollama endpoint on
127.0.0.1:11434, no model file, no API key. The model-backed contradiction check that the review
put at this point in the order of work cannot be measured in this sandbox, so it is recorded as
unmeasured rather than estimated, and the README carries a row that says so.

What could be done without a model was one more rule, and it is a good one: a sentence is about
the first entity it names. When the claim's first domain term differs from the quote's, neither
contains the other, and the claim's term never appears in the quote, the claim has changed the
subject even if it mentions the quote's term later. "When the linked list is full, the array is
reallocated" is about a linked list; its quote is about an array. Entity swaps went from 18/30 to
25/30, the probe set from 82/153 to 89/153, and the three hand-labelled audits did not move.

One rule was written, measured and thrown away. A window rule for negation paraphrases, taking
the words around each negator and firing when the claim contains them in order, took negations
from 6/12 to 11/12 and looked like the best thing in the round until the control was read: it
took supported probes from 40/40 to 37/40 and both audits down with them. Five gained, five lost,
three of the losses on the control. That is the value of keeping a positive control in every
measurement, and it is now the second rule this loop has rejected on exactly that evidence.

The checker stands at 89/153. Every remaining failure needs the meaning of a sentence rather than
the words in it.

## Round 53: fragments in the probe set, and plumbing for the row that cannot run here

Two small things rather than one big one, because the model row is blocked and the rule-only
gains are getting thin.

The dropped-condition category was 12/21, which looked like a checker problem. Six of the nine
accepted probes were not claims: the generator removed the condition and left a sentence ending
in "is", "has" or "and". "A binary tree with n nodes has height" cannot be labelled insufficient
or supported in any useful sense. The generator now refuses a claim shorter than five words or
ending in a function word, the set went from 153 probes to 148, and the shipped pipeline scores
87/148 = 0.588 on the corrected set against 89/153 = 0.582 with the fragments in. A fixture bug
of that size should move the rate by about six thousandths, and it did. That is the fifth
fixture bug this loop has found, and every one of them flattered the code.

The second thing is plumbing. No model is reachable, so the model-backed check cannot be run,
but it can be made runnable: an exporter writes the 108 claim probes as JSON Lines with the
instruction and no label, an importer reads one-word verdicts back into a fixture with
per-category counts and a Wilson interval, and a test runs the whole round trip. The test's
synthetic answer, SUPPORTED to everything, scores 39/108 = 0.361, which is right: it earns the
40 supported probes, loses one to the deliberate wrong answer, and fails every negative
category. The fixture the test writes is deleted, so a fake model result cannot be committed.

When a GPU notebook exists, the model row is one command away, and the comparison against
87/148 is mechanical.

## Round 54: the categories were garbled, and a runner for the row that cannot run here

The round set out to improve inverted ratios and negations. Reading the accepted probes first,
instead of writing rules, saved the round: most of them were not claims. The ratio transform had
matched a verb phrase and produced "Its heone plus ight is at most twice log2 of n"; the negation
transform had deleted the negator and produced "The nodes need be contiguous". A checker that
accepts those is not wrong, and a rule written to reject them would be fitting the generator.

So both generators were constrained: a ratio probe needs a clean "A divided by B" of short noun
phrases, and a negation probe replaces the negator with a positive quantifier so the claim stays
grammatical. The set is 146 probes and the pipeline scores 88/146 = 0.603, with inverted ratios
7/8 and supported still 40/40.

No checker rule shipped. The one candidate left, a window rule for negation paraphrases, was
measured in round 52 and cost three supported probes; the six negation probes that remain are
claims the rules genuinely cannot separate from supported ones without understanding them.

Which is why the second half of the round is the runner: `scripts/model_row_kaggle.py` asks a
model for one word per claim at temperature 0, and `notebooks/model-row.md` is the five cells that
run it on a free GPU and commit the fixture back. The row that has been unmeasured for four rounds
now needs one notebook run and no key.

The pattern across the last few rounds is worth naming: every time a category looked like a
checker failure, the first job was to check whether the probe was a fair test. Three of the four
times it was not.

## Round 55: the depth-band experiment, and the answer it gave

The review asked for one experiment before keeping automatic topic-level depth: label more topics,
evaluate simple baselines beside the composite, hold some topics out, freeze the thresholds, and
report exact accuracy, mean absolute band error, Spearman and a majority-class baseline.

Done, in that order. Criteria written into the label file before any label was assigned: deep needs
a worked example or a cost claim plus four lines of its own, standard a definition plus one claim,
brief a definition or a single line. Twenty-five new topics labelled across all six sections, held
out; the twelve original labels fitted the cut points; the cut points frozen before scoring.

| Rule | Exact | Rate | MAE | Spearman |
| --- | --- | --- | --- | --- |
| majority class | 14/25 | 0.560 | 0.44 | 0.00 |
| page count | 10/25 | 0.400 | 0.80 | 0.10 |
| block count | 8/25 | 0.320 | 0.96 | −0.06 |
| composite | 10/25 | 0.400 | 0.80 | 0.10 |

The composite loses to the majority class by 0.16 and correlates with the labels at 0.10, which is
noise. Three features, four rules, and the best predictor of how deeply the notes treat a topic is
the assumption that they treat them all the same.

The review said what to do with that: remove automatic topic-level depth and let the user choose.
That is now the decision. The code change is deliberately not in this commit, because the
composite feeds the eval, the store's frozen bands and the renderer, and I would rather map those
three call sites than make a rushed edit across them at the end of a round.

The deeper lesson is the one the review named first and I did not fully believe until the numbers
came in: notebook emphasis and required study depth are different variables. A student writes half
a page about a topic they already know. Measuring how much ink a topic got and calling it depth
was measuring the wrong thing, and no amount of labelling was going to fix a target that was not
the quantity being predicted.

## Round 56: depth is the student's call, and the measurement is a footnote

The change D84 called for, made in the three places the composite reached: `run_section` in the
orchestrator, the `--depth` flag on the CLI, and `DEFAULT_DEPTH_BAND` in config. The measured band
still runs on every request and comes back as `measured_depth_band` with its reason, so a reader
can see what the notes would have suggested, but it no longer decides how long the section is.

Same section, three settings:

| Depth | Band used | Reason reported | Lines |
| --- | --- | --- | --- |
| not given | standard | "no depth chosen; the default is 'standard' (D84)" | 6 |
| `--depth deep` | deep | "the student chose 'deep'" | 9 |
| `--depth brief` | brief | "the student chose 'brief'" | 4 |

The measured band for that section was standard in all three runs.

The eval now prints the two side by side: the measurement agrees with the twelve labels on 4/12
(0.333), and the shipped default on 6/12 (0.5). The second number is not a better predictor. It is
what the product does now, and the point of printing both is that a choice scoring above a
prediction should not be mistaken for a prediction that got better.

I also fixed the CLI's `--json` output, which crashed on `DraftBlock is not JSON serialisable`. It
had been broken before this round and nothing tested it; the run command now emits its blocks.

## Round 57: the model row, filled on the CPU, and what it says

The row had been empty for rounds because no GPU, no Ollama and no key are reachable here. It turns
out the sandbox has a fast enough pipe and pip has a CPU wheel for llama.cpp, so a 1.5B instruct model
runs locally. Same prompts the notebook sends, same JSON Lines the importer reads.

106 claim probes, 132 seconds, about 1.25 s each.

| Category | n | Rules | Model |
| --- | --- | --- | --- |
| supported | 40 | 40 | 40 |
| dropped_condition | 16 | 10 | 0 |
| inverted_ratio | 8 | 7 | 8 |
| wrong_entity | 30 | 25 | 0 |
| negation | 12 | 6 | 5 |
| all | 106 | 88 (0.830) | 53 (0.500) |

The model answers SUPPORTED on every supported probe and on 53 of the 66 altered ones. Zero of 30
entity swaps, zero of 16 dropped conditions. It wins one category by one case.

That is a useful shape of failure. The rules are good at the two things that need comparing a
symbol: an entity swap and a dropped condition are both "the claim names something the quote does
not", and a small model reads the quote, recognises the topic, and agrees. The rules are weaker on
negation (6/12) and inverted ratios (7/8), which need reading rather than matching, and there the
model is not better either, just different.

So the honest conclusion is the uncomfortable one: at 1.5B, the model is not the improvement the
plan hoped for, and shipping it as a second opinion would cost 53 false accepts to gain one caught
case. It stays in the repository as a floor with its name attached, and the 7B on a GPU is still
the thing that would settle the question.

The row is now printed by `scripts/measure_probes.py` under its own heading, never merged with the
pipeline's number. Two checkers that fail differently must not share a rate.

### The fixture-eating test

Worth recording because it was live for two commits. `tests/test_probes.py`'s round-trip test wrote
a fake verdict file to `fixtures/probes/model_verdicts.json`, asserted on it, then deleted it, on the
assumption that no real model had ever answered. Once a real row existed, that test destroyed it: the
suite passed while the committed fixture vanished, and the next test to read it failed on a fresh
clone. The importer now takes an output path and the test scores into `tmp_path`, with an assertion
that the real fixture is byte-identical afterwards.

The general lesson, again: a test that writes into the repository is a test that can delete a
measurement. Six fixture bugs in this project so far, and every one of them made the code look better
or made a number disappear.

## Round 58: six negation probes were never negation probes

The checker was 6/12 on negation. Reading the six failures showed the claim has no negator at all:
the generator had replaced the quote's "no" with "some" or "always". So the claim asserts the
existence the quote denies, and the negation check, which asks whether the claim asserts a negative
the quote does not, cannot see it. That is a fixture insight, not a code insight, and it took reading
four individual cases to get it.

The rule is small: a negator in the quote plus a content word it denies, a positive quantifier in the
claim near that same term, contradiction. Negation 6/12 to 12/12, claim probes 88/106 to 94/106, no
losses anywhere else.

The instructive part is the two rejections before it. The first version gained six and lost one: a
claim identical to its own quote, containing both "every" and "without", got rejected. The probe set
showed +6 and said nothing about the loss; the supported set caught it. The second version fixed that
by comparing the claim's quantifier to the quote's negator position, which is nonsense across two
sentences, and it kept the loss while accidentally catching one dropped-condition probe. The version
that shipped compares within the claim, gives up the accidental catch, and keeps the six.

That is now the sixth rule in this project where the probe set alone would have approved something
worse. The probe set measures what it contains; the supported set and the controls measure what a
rule breaks.

## Round 59: the entity swap, and the size of the claim I can make about it

Five wrong_entity probes were accepted: same sentence, one structure swapped. The fix is a closed set
of twelve structures plus an overlap guard, and it takes the category from 25/30 to 30/30 with the
supported set and every control untouched. Claim probes 94/106 to 99/106, all probes 94/146 to 99/146.

The part worth writing down is the size of that result. The rule knows twelve structures. Swap to a
"dynamic vector" and it sees nothing, and the probe set has no such case, so 30/30 says this
vocabulary is covered, not that entity swaps are solved. That sentence is now in the source next to
the set, in the log, and in the README row, because a rule that generalises in a report but not in the
code is the kind of thing this project keeps finding and having to take back.

Two rounds in a row now the winning move was reading the individual failing cases first. Negation was
a quantifier flip; wrong_entity is a one-word structure substitution. Neither was visible from the
aggregate, and both would have been "fixed" wrongly by a rule written from the category name.

## Round 60: the claim was the quote with the qualifier cut out

All six accepted dropped_condition probes are the same shape: the quote with a clause deleted, and
the deleted clause is the one carrying the bound. "A binary tree with n nodes has height" against a
quote that ends "at least floor(log2 n) and at most n minus one".

Deletion keeps word order, which is the whole handle: the claim's words are a subsequence of the
quote's, so the rule recovers exactly what was cut and asks whether it held a qualifier or a number.
If it did, the verdict is insufficient rather than contradicted, because the claim is broader than
its evidence, not opposed to it. That distinction is the difference between "your notes say the
opposite" and "your notes did not say that much", and the second is what a student needs to see.

dropped_condition 10/16 to 16/16, claim probes 99/106 to 105/106, all probes 99/146 to 105/146, and
nothing else moved. The extractive writer, which copies spans whole and therefore emits only full
quotes, stays 17/17 with nothing withheld, which is the check that this rule cannot fire on the
shipped path.

Three rounds, three categories, one pattern: every one of these was a fixture-shaped failure that the
category name hid. Negation was a quantifier flip, wrong_entity was a one-word structure swap,
dropped_condition is a deletion whose cut carried the bound. None of the three rules would have been
written correctly from the category name alone, and each one needed the individual cases read first.

What remains is one inverted_ratio case and the writer's row, which needs the 7B.

### The two guards this rule needed

The first version of the dropped-condition rule broke four existing tests, and both causes are the same
mistake. First, it ran before the prohibition and conditional checks, so it answered insufficient where
the correct verdict was contradicted, and it stole a reason string another rule owns; it now runs last,
before coverage. Second, it rejected "The cost does not grow with the number of elements." against a
quote that adds "because no scanning is required", which is the opposite of a failure: dropping a
reason leaves a smaller claim, and a smaller claim is supported. A cut introduced by because, since,
so, as, which, that or whereby is now ignored.

Both were caught by tests written in earlier rounds. The probe set went up either way, which is the
eighth time in this project a control caught what the headline number approved.

## Round 61: 106/106, and why that number is the end of something

The last accepted claim probe stated the same bound the other way: "at most floor(log2 n)" where the
quote says "at least". The rule recovers each bound with the expression it governs and fails a claim
that bounds the same expression in the opposite direction. It leaves alone a claim that keeps one of
two bounds, because repeating one bound narrows a statement rather than reversing it.

inverted_ratio 8/8, claim probes 106/106, all probes 106/146 = 0.726, and every control unchanged.

Then the honest part. Five rounds of rules were written while reading this set's individual failures.
A perfect score on a set that rules were written against is not evidence that the checker generalises;
it is evidence that the set has no more cases to give. The number worth quoting is the audit row that
did not move: 12/12, 11/12, 17/20, and the 17/20 is the estimate.

So the checker work stops here as a source of gains. The remaining 40 missing_evidence probes are 0/40
because the extractive writer copies spans and cannot refuse, and no rule in the verifier can change
that. That row belongs to the writer, and the refusal rate against the hosted run is the number this
project exists to report.

It is worth saying plainly what the last four rounds bought, because 88/146 to 106/146 is not the
point. What they bought is four rules that each came from reading individual failures rather than
category names, two of which were rejected in draft because a control caught them, and a habit of
checking the control before the headline. That habit is the transferable part.

## Round 61b: 106/106 was fitting, and 13/30 is the number

Having reached 106/106 on the probe set, the only useful next measurement was one from cases no rule
had seen. The family: the claim is the quote with a condition attached that the quote never mentions.
Thirty probes, ten untouched controls, transformation defined before any rule was read.

13/30 correct. Seventeen claims that add "provided the tree stays balanced" to a sentence about merge
sort are accepted as supported. The control is 10/10, so the family is not being refused wholesale.

Both numbers are the same checker on the same day. The tuned set says 106/106; this says 13/30. The
difference is what the last five rounds of rules actually bought: they fixed five specific
transformations and did not produce a checker that notices a claim is narrower than its quote.

I would rather have found this now than after another five rules. It also changes how the checker gets
reported from here: every claim about it goes against both sets, and a number from a set the rules were
written from never gets quoted alone again.

## Round 62: a rule that survives a family it never saw

The rule is small: if the claim carries a condition marker the quote does not have, and the two texts
otherwise overlap by 0.6, the claim is insufficient, because the quote stated the fact without that
restriction. It runs last, after every more specific finding.

On the family it was written against, 13/30 to 26/30. On the third family, generated before the rule
existed and never used to shape it, 12/15 to 15/15. Controls 10/10 and 8/8. The tuned set stays
106/106, the extractive writer stays 17/17 with nothing withheld, and the audits do not move.

That held-out number is the first real evidence in this project that a rule generalises. Every earlier
rule was measured on the set it came from, and round 61 showed what that is worth: 106/106 and 13/30
for the same checker on the same day. Fifteen probes is a small sample and condition swaps are one
transformation; it is not a claim that the checker is solved. It is a claim that this rule is not just
fitting, and it is the first one I can make.

The discipline that produced it is cheap: generate the next family first, fix its transformation in a
script, then write the rule. If the rule only moves the family it was written against, the honest
answer is that it did not generalise, and that is now a measurement rather than an opinion.

## Round 63: the guard was asking the wrong question

Four of the remaining added-condition failures carried the marker and still came out supported. The
cause was one line: the guard measured Jaccard overlap of claim and quote, so attaching twelve words to
an eight-word sentence halved the union while the claim still restated the quote completely. Measuring
how much of the quote the claim restates fixes it, and `family_v2` goes to 30/30.

`family_v4` was generated before the change, with its own transformation (a changed quantity) fixed in
a script. It did not move, 22/24 before and after, and that is the right result for a guard fix: the
held-out family's job here was to catch a loosening that started refusing correct claims, and the
control half plus the tuned set show it did not.

The lesson is one this project keeps relearning in new clothes: a similarity threshold is a claim about
which question is being asked. Jaccard asks "are these two texts mostly the same text", which is not
what the rule needed. Recall asks "does this claim restate its quote", which is. The four cases were
invisible in the aggregate for two rounds because the threshold looked reasonable.

## Round 64: a rule that fixes its target and a family that names the next gap

log2 and log3 are different functions, and the checker treated them as the same quantity. Recovering
the base from both texts and failing a disjoint pair takes `family_v4` from 22/24 to 24/24.

`family_v5` was generated before the rule, and it did not move: 4/10 before, 4/10 after. That is the
right result, and it is more useful than a gain would have been. It says the log rule is specific, and
it names the next gap cleanly with no tuning in between: the checker accepts six of ten claims that
state the opposite direction to their quote. "The cost grows with n" against a quote that says it
shrinks is the kind of error a student cannot afford to carry into an exam.

Generating the next family before writing the next rule is now the routine, and this round is the
clearest argument for it: the gap arrived as a number before any code existed to close it.

## Round 65: opposites by balance, and a family that scored zero

The antonym rule compares the balance of each pair of opposites rather than their presence, which
catches the case that matters: a quote that says "smaller in the left subtree and larger in the right",
where the claim swapped only the first word. Presence would have seen both words in both texts and
passed it.

`family_v5` 4/10 to 10/10, every other set unchanged.

`family_v6`, generated before the rule, scored 0/9: every causal swap is accepted. That is the worst
number any family has produced, and it arrived as a measurement rather than a worry. A claim saying
"because" where the quote says "despite" reverses the claim with the same words in the same order, and
nothing in the verifier looks at connectives at all.

Two rounds in a row now the held-out family has been worth more than the rule. The rule fixes the
family it was written for and the next family says where the checker is actually weak. If I had only
measured what I fixed, the checker would look finished at 106/106.

## Round 66: connectives, and a pattern in what the checker cannot see

The causal swap was the largest hole measured so far, 0/9, and one rule closes it: compare causal and
contrastive connectives between claim and quote, and a claim that swaps them is contradicted. `family_v6`
goes to 9/9, everything else holds.

`family_v7`, generated before the rule, is 0/5: a claim naming mergesort where the quote names quicksort
is accepted. That is the same shape of blind spot as the structure swaps in round 59 and the opposite
pairs in round 65. The checker catches what is in a curated list and misses what is not, and each round
adds one more list.

Worth naming plainly, because it is the limit of this whole line of work: a rule-based checker on a
closed vocabulary will keep being extendable one category at a time, and the number of categories is
the size of the syllabus. That is fine for a project whose notes are about one unit of one course, and
it is exactly why the writer's refusal behaviour matters more than another checker rule: a model that
declines when it is unsure covers the categories nobody wrote a list for.

## Round 67: counting members, and a gap of ten out of eleven

The named-algorithm family had one case with no new name in it: the claim repeated post-order where the
quote had pre-order. Counting each member of a group and flagging a rise in one with a fall in another
catches that, and leaves a claim that simply names fewer members alone. `family_v7` 0/5 to 5/5.

`family_v8`, generated first, is 1/11. Ten of eleven side swaps are accepted: "every key in the left
subtree is smaller" with the sides exchanged passes. The structure rule catches a whole structure being
replaced and has nothing to say about the two sides of one, which is a vocabulary gap of exactly the
kind the last four rounds have been closing one list at a time.

I said last round that the checker's marginal value is falling while the writer's row stays at zero,
and this round does not change that: another list, another family, another gap. The next round closes
this one because it is cheap and it is real, and then I will argue for spending time on the writer
instead.

## Round 68b: the design review says the checker has learned enough

I put the question to his ChatGPT: eight families, eight vocabularies, a new gap every time, against a
refusal row at 0/40 for the whole run. The answer is to move to the writer and freeze the lists, and
the reason is sharper than my own framing of it: I have shown that once a category of error is known I
can build a rule for it, and I have not shown that the checker finds categories nobody named.

It also corrected my method, which I had been pleased with. Generating a family before writing the rule
is better than writing tests to fit a rule, but it is not held out if I saw the transformation while
building. What I have been measuring is transformation-specific generalisation. The categories it wants
reported separately are regression tests, transformation-aware tests, and blind semantic tests generated
independently, and only the third would say what I have been implying.

And it named the question I should have been asking: not "rules or a writer" but "at a fixed level of
useful coverage, which architecture minimises unsupported claims". A writer that refuses everything
scores perfectly on refusal and is worthless; a writer that generates everything has fine coverage and
cannot be trusted.

The thresholds are concrete enough to act on: refusal at least 38/40, generation at least 36/40 on
matched answerable controls, rules worth keeping only if they cut unsupported claims by 20% relative for
at most 2 points of extra false refusal, replicated on two course units.

So the next four rounds are the writer's. The eight vocabularies stay as they are, the 0/26 family stays
visible and unfixed, and if the 7B cannot be reached from here the row is reported unmeasured rather
than filled with some other model's number.

## Round 69: the refusal row, frozen and measured at last

The row that has read 0/40 for the whole run now reads 40/40 and 40/40, on a set frozen before any
writer touched it: 40 requirements the notes do not answer, 40 they do, with the same kind of retrieved
evidence on both halves so a writer cannot score by spotting which half is which.

Both halves matter. Refuse everything scores 40/0 on this set, generate everything scores 0/40, and the
model clears both, which is the first time in this project a number has been produced for the capability
the whole thing exists to provide.

The honest limits are large. The task is a two-way judgement over evidence somebody else retrieved, which
is easier than writing the line; 40/40 on both halves says the decision is easy for a 1.5B model, not
that the system is safe. The review's generation threshold needs a writer that emits text, and the target
7B is still unmeasured, so this is a floor with the model's name on it.

The next step is the one that costs something: three-way outcomes on these 80 rows, where the writer
proposes a line, the checker verifies it, and every row is counted as kept, repaired or refused.

## Round 70: the answerable half costs something, and it is not the evidence

Three-way outcomes on the same 80 frozen rows: the unanswerable half refused 40/40, the answerable half
kept 15/40 with 25 withheld, against a target of 36/40.

Reading the forty outputs explains the number better than any theory would. Thirty-seven are more than
one sentence despite the instruction saying one line, and seventeen open with a preamble ("To revise the
notes, I'll focus on..."). Three are a single sentence, and all three were kept. So the row is measuring a
1.5B model's inability to hold a format, not its judgement about evidence, which was 40/40 on the same
rows in the previous round.

Two things in my own measurement are unfair to the writer, and both are mine to fix rather than the
model's: the quote is assigned by a word-overlap heuristic instead of being chosen by the writer, and the
parser accepts whatever comes back instead of taking the first sentence and discarding the preamble.

That is the difference between a number that says "the writer is bad" and one that says "the writer is
unmeasured and my harness is blunt". The second is closer to the truth at 1.5B, and fixing the harness is
next before blaming the model.

## Round 71: half the gap was mine

Same 40 rows, same checker, same model, better harness: the writer cites its own sentence and the parser
takes one line. Kept goes from 15/40 to 30/40. That is the single largest movement this run has produced,
and none of it came from a rule or a model change.

The remaining 10 failures are the model's: 5 contradicted, 5 insufficient. And a number that explains
them: only 14 of 40 replies carried a quote that appears verbatim in the evidence, so 26 fell back to the
heuristic. A 1.5B model cannot reliably copy one sentence out of a page, and the target row needs a model
that can.

I also tried a second parser change that looked obviously right, letting a bare quotation count as the
line. On the stored replies it scored 27/40, three worse than the parser it was meant to fix, so it was
rejected. Storing every reply made that a two-minute experiment instead of a re-run, and it is the first
time in this run a rejected change cost nothing.

The lesson I want to keep: when a number is bad, the first question is whether the harness is measuring
the thing. Here half of it was not.

## Round 72: the ablation, and which safeguard is actually doing the work

Four configurations on the same frozen rows, with forty forced generations so the writer could not simply
decline its way out of the comparison.

Refusal carries the row. It removed all forty unsupported lines and cost nothing on the answerable half:
configuration C keeps 40 good rows and 0 bad ones. The checker catches 39 of 40 forced unsupported lines,
which is real, but it withholds 10 of 40 answerable rows, and the review's tolerance was two percentage
points. Twenty-five per cent is twelve times that.

So the rules are redundancy, not the primary safeguard, and at this model quality they are expensive
redundancy. I am not retiring them, because 39 of 40 caught is not nothing and a better writer will produce
different failures, but no more rule work until there is a writer whose false-rejection cost is measured
and acceptable.

The one line that got through both safeguards is the most instructive row in the set. It invented a
structure the notes never mention, and the checker accepted it because the quote shared the vocabulary of
the second half of the sentence. No rule asks whether the line's subject is in the evidence. Refusal
prevents that case already, which is exactly why the ablation was worth more than another rule.

## Round 73: three parsers and the end of this set's usefulness

The ten rows the checker withheld turned out to be five model failures (a table of contents, a QUOTE with no
LINE) and five parser shapes (both markers on one line), and none of them the checker being strict about
evidence.

So I wrote a parser that handles all three shapes. It scored 24/40, six worse than the one it was meant to
fix. The variant from round 71 scored 27. Three defensible parsers, ranked 30/27/24 in an order none of my
reasoning predicted.

That is the point where a 40-row set stops being able to tell me anything: it can rank variants, but every
attempt has been informed by its failures, so the winner is the best on forty rows rather than the right
parser. Tuning further would produce a number that means nothing, and I have made that mistake in the
checker already and paid for it with a 106/106 that turned out to be 13/30 on a family nobody had tuned
against.

So the parser stays, the ten rows stay recorded as they are, and the ablation's 10/40 false rejection is
labelled an upper bound that includes five harness losses. What would settle it is a fresh answerable set
that no parser was chosen on, which is the next round's job.

## Round 74: a fresh set found two rule bugs in one round

The answerable half had been used three times by three parsers, so it could no longer choose between them.
This round built a set from sentences no harness decision had touched, ran it once, and got 16/19 = 0.842.

The number is close to the tuned set's 0.750, which is reassuring in a dull way: the harness was not
inflating anything. What the fresh set actually bought was a bug. Every withheld row was a line that is
exactly the first sentence of a two-sentence quote, refused because a rule read the second sentence as
something the line had dropped and found "if" inside it.

That is invisible from the tuned set, where every quote is a single sentence by construction. Two rules had
the same flaw. I fixed one and watched the number move by one row; the second guard lifts it to 19/19 with
everything else unchanged, and I did not ship it because the full eval would not finish inside the run
window. It sits in a patch file with an xfail test pointing at it, which is the most honest way to leave
unfinished work: visible, pinned, and one command from being decided.

## Round 75: the guard passes, and the writer found a checker bug

The held-back guard shipped after the eval came back clean on every control: extractive 17/17, naive 14/17
then 17/17, bad-citation 25/25 with control 10/10, all three audits unchanged, tuned set 106/146, families
unchanged. The fresh answerable set goes from 16/19 to 19/19.

What I want to remember from this round is not the number. It is that two rules, written months apart in this
project's timeline, both refused a correct line for where its sentence ended, and neither was visible on any
set the checker was measured against, because those sets quote single sentences. The writer's rows exposed
them in one round.

That is the argument for measuring the whole path rather than each part on its own probes, and it is the
first time in this run that work on the writer's side changed the checker.

The number itself needs the caveat it has in D105: nineteen rows, interval 0.83 to 1.00, and the set has now
been used twice, so it is transformation-aware rather than blind by the review's own taxonomy. A third fresh
set is what would confirm it.

## Round 76: one page, and the wrong interval it found

Sixty-plus measurements across two days, and the caveat for each one is easy to lose between files. So
`scripts/make_results.py` now reads the stored run files and emits `RESULTS.md`: the writer row, the ablation,
the checker's tuned set and held-out families, and a section listing what is not measured. Nothing in it is
typed by hand.

The first run of it caught a real bug. The tuned probe set's stored interval read [0.193, 0.68] for 106/146,
which is arithmetically impossible. `measure_probes.py` printed the model row after computing that interval
and reassigned `lo`/`hi` for every model category, so the pipeline's interval was written from the model's last
category, negation, 5 of 12. It had been wrong since round 57.

That is the best argument for the page I can make: the number was in the repo, in a file, contradicting its
own counts, and no amount of care in the messages I wrote would have caught it, because I was quoting the
printed line rather than the file.
