# Notes After Midterms

My notes for this course stop at mid-terms. The teaching continued from a
textbook I own. This project reads the notes I actually wrote, works out the
shape they are written in and how much depth each topic got, and then writes the
second half from the textbook in that shape, with a page reference on every line.

It is a checkpoint, not a finished product. What runs, what is measured and what
is still missing are all listed below, including the numbers that are bad.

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

The depth signal is a measurement of what I wrote down. It is labelled "inferred
from your notes", never "exam-important".

## What runs right now

```
pip install -r requirements.txt      # or: pip install -e .

export PYTHONPATH=src
python -m notes_after_midterms ingest     # fixtures -> SQLite + vector index
python -m notes_after_midterms run --section 3.1
python -m notes_after_midterms eval       # the harness, writes runs/eval-<date>/
python -m notes_after_midterms serve      # HTTP service on 127.0.0.1:8000

python -m pytest -q                       # 26 tests
```

`run` produces a section of notes where every factual line carries a page
reference, plus the exact quoted sentence it came from and the character offsets
inside that page. `eval` produces a JSON, Markdown, HTML and CSV report.

Requires Python 3.10+, `numpy`, `Pillow`, `pypdf`, `reportlab`, `jinja2`,
`fastapi`, `uvicorn`, `pytest`. `sentence-transformers` is optional; without it
the embedder falls back and the run report names the encoder it actually used.

## Measured, 2026-12-13

All of this is on synthetic fixtures, not my notebook. Read the caveats.

| What | Number | Denominator | Caveat |
| --- | --- | --- | --- |
| Line detection | precision 1.00, recall 1.00 | 46 lines on 6 pages | Clean synthetic pages. Real pages will be worse. |
| Block-type agreement | 0.891 | 41/46 lines | The thresholds were fitted on these six pages, so this is an upper bound. |
| Character error rate | not measured | — | Characters come from the fixture sidecar. The metric itself is self-tested at 0.15 injected noise and returns 0.10–0.12. |
| Depth band, exact agreement | 0.50 | 6/12 labelled topics | Worse than the page-count-only baseline (0.667). See below. |
| Retrieval, single-page recall@6 | 1.00 | 20/20 prompts | Every mode ties; the fixture is too easy here. |
| Retrieval, cross-section all-pages recall@6 | dense 0.50, hybrid 0.75, graph 1.00 | 4/4 prompts | Four prompts. This is a hint, not a result. |
| Faithfulness, extractive writer | 16/16 supported on first pass | 16 claims | Extractive lines are built from the quote, so this is expected. |
| Faithfulness, deliberately bad writer | 13/16 supported on first pass | 16 claims | 3 caught and repaired. The harness can fail things. |
| Wrong-citation probe | 2/2 withheld | 2 cases | A quote from one span with another span's id is refused, not repaired. |
| Evidence checker vs hand labels | 12/12 | 12 pairs | I wrote both the checker and the labels in one session. Consistency, not validation. |
| Syllabus coverage | 0.40 | 4/10 second-half outcomes | Keyword-presence proxy. Weak. |
| Style rubric | 0.75 | 3 of 4 structural items | No human preference test has been run. |

### The depth result is a negative result

The depth model agrees with my own labels on 6 of 12 topics. Banding by page
count alone gets 8 of 12. On this fixture the feature model is worse than the
trivial baseline, which is what the design said to report rather than tune away.

The reason is visible in the data: several labels share one section, so every
topic in a section inherits the same band, and the four features are being asked
to make distinctions the fixture cannot support. Fixing this needs topic-level
note segments and more pages, not different weights.

## How it is put together

```
src/notes_after_midterms/
  ingest/ocr/layout.py   deskew, line boxes, markers, block type from pixels
  ingest/ocr/gemini.py   the cloud vision path, schema-constrained, gated off by default
  ingest/ocr/synthetic.py fixture characters, clearly labelled as such
  ingest/notes.py        page in, tagged blocks out, failures recorded
  ingest/book.py         PDF page by page, spans that never cross a page
  emphasis.py            what the earlier notes measured, and the transfer rule
  style.py               block grammar, not a voice clone
  graph.py               typed adjacency, confirmed edges only, one hop
  retrieve.py            dense, hybrid, graph, one budget
  agents/planner.py      what a section needs, and when to abstain
  agents/writer.py       extractive by default, plus a deliberately bad baseline
  agents/verifier.py     hard citation gate, then an evidence check
  orchestrator.py        the bounded controller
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

No page from my notebook is in this repository and none is sent anywhere. The
cloud vision path only runs with `NOTES_ALLOW_CLOUD=1` and a key, and it refuses
material not marked shareable.

## What is not built yet

* Real notebook pages have never been through this. The pixel layout code has
  only seen pages this repo drew.
* Character recognition on real handwriting: the cloud path is written but has
  not been run against a page, because that needs my approval and a key.
* Topic-level depth signals. Depth is currently measured per section, which is
  too coarse to answer the question that matters.
* The blind style preference test, and the classmate audit of claim/citation
  pairs. Both need people.
* The split-view review screen: the HTML run page exists, the React screen does
  not.
* A deploy. Nothing is deployed, published or pushed.
