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
