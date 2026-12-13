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
