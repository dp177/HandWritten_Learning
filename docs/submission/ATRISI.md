# ATRISI Amplify Builder Challenge: submission pack

Status: **prepared, nothing submitted or published.** Everything here needs his OK before it leaves this repo.
The deploy URL and the repo already exist and are his; the video and the answers below are the parts that were
never finished.

What the challenge asks for, as recorded in `/memory/workstreams/active/handwritten-learning-build.md`: a public
GitHub repo with a README covering the problem, what was tried and how to run it; a live deploy URL; a demo video
of two minutes or less; and a short written answer on what was learned and what would be improved. The form showed
for him signed in after Wave 1 was listed as closed; whether it accepts a submission is still unconfirmed.

## 1. What exists, and what it is

| Item | State | Evidence |
| --- | --- | --- |
| Public repo | live, current | https://github.com/dp177/HandWritten_Learning |
| README for a five-minute reader | done | problem, pipeline, three caveats above the fold, two tables of numbers with the command that reproduces each |
| Live deploy | live, checked 2026-12-28 | https://hand-written-learning.vercel.app/ returns the upload page; `/health` returns `{"ok": true}`; `/sample` builds a real PDF from the repo's synthetic pages |
| Demo video | **missing in current form** | a 2:31 synthetic-voice video exists from 2026-12-14, recorded before the repair path, the held-out families and the 7B work. A new two-minute recording is the gap |
| Written answers | **drafted below** | needs his voice check |
| Submission form | unconfirmed | the page said Wave 1 closed; it rendered for him signed in |

What the live build does and does not do, because the demo has to say it out loud: it reads page *layout* from a
photo and needs a `.txt` sidecar per page with one line of text per printed line, since this build cannot read
handwriting. Nothing uploaded is stored; the PDF is the only thing that survives the request. Photos are scaled to
a 2000-pixel long edge in the browser before they are sent, and a HEIC becomes a JPEG there.

## 2. Two-minute demo script

Recorded on the live site, with the repo's own synthetic pages, which the sheet itself says are synthetic. Every
number spoken is read from `RESULTS.md`; none is rounded up.

Two paths, because the live page has no pages loaded until you give it some. **Zero-prep path (recommended for a
first take):** open the sample unit link, which builds the whole sheet server-side with nothing to upload. **Full
path, if the video should show an upload:** upload `fixtures/notes/n01.png` to `n03.png` from the repo with their
`.json` sidecars, pick sections 2.1 to 2.3, then press Make the sheet.

Checked on the live site on 2026-12-28, so the take does not meet a surprise: the sample unit returns a four-page
PDF with a contents line (3.1 page 2, 3.2 page 3, 3.3 page 4) and a first-page statement that no page of anyone's
notebook is in the document, in about six seconds from cold.

| Time | On screen | Spoken |
| --- | --- | --- |
| 0:00–0:12 | The upload page | "This takes the first half of a course's notes and writes the second half in the same shape, from the textbook, with a citation on every line, and it will refuse to write a line the notes do not support." |
| 0:12–0:30 | Press the sample unit link, or upload three fixture pages with their sidecars and press Make the sheet | "It reads the layout from the photo and takes the text alongside it, because this build does not read handwriting. I would rather say that than pretend." |
| 0:30–0:55 | The returned PDF, scrolling to the contents line and then to one line and its cited sentence | "Every factual line ends with the sentence it came from. A line is only kept if a deterministic checker can trace it to that sentence: word overlap, direction of comparison, the number and the unit." |
| 0:55–1:20 | Terminal: `python scripts/measure_probes.py` then the RESULTS.md table | "On 106 deliberately corrupted claims it catches all 106, across six categories, each with a control. That is a structural check, not a semantic one, and the README says so in its first line." |
| 1:20–1:40 | The refusal row and the ablation table | "On 80 frozen requirements, 40 that the notes answer and 40 they do not, the refusal decision is right on all 80. With the writer alone, all 40 unsupported lines reach the page. With the checker they do not." |
| 1:40–1:55 | The held-out family table | "Held out from wording it has never seen, it catches 33 of 40 corruptions and accepts 23 of 24 paraphrases. The limit is vocabulary: change a word it does not know and it can miss the change. That is measured and disclosed, not hidden." |
| 1:55–2:00 | Repo URL on screen | "The whole thing runs on one vCPU with a 1.5B model, and every number here reproduces from the repo." |

Recording notes: one take per segment is fine; keep the mouse movements slow enough to read; do not speed up the
PDF build; its ten to fifteen seconds on a cold start is part of the demonstration. Do not show a real notebook page: there is
none in the repo and none has been measured.

## 3. Short written answers

**What did you build?** A tool that continues a student's own notes. You give it photographs of the first half of
a course's notebook pages, the text for those pages, and the textbook sections for the lectures you missed. It
reads the layout and the shape of your notes, writes revision lines from the textbook in that shape, and attaches
the source sentence to every line. The part that matters is the refusal: a line the textbook does not support is
withheld, and the tool says why rather than inventing something plausible.

**What did you try, and what did the numbers say?** Four retrieval configurations, four prompt shapes, and a
repair pass that re-asks once with the checker's reason. The retrieval choice barely moved the result; the
refusal path and the checker carry it. The writer alone keeps all 40 unsupported lines; with the refusal decision
that drops to 0 of 40, and the checker adds the guarantee that a kept line is traceable to a sentence. The
checker costs a 22% false-rejection rate on answerable rows, which is the honest price of that guarantee. A repair
pass took a fresh 20-row set from 13 to 18 kept. Held out, the checker catches 33 of 40 corruptions and accepts 23
of 24 paraphrases; its limit is vocabulary, and it is written down.

**What did you learn?** That the honest version of this product is a refusal engine with a writer attached, not a
writer with a filter. Three specific lessons: a copied sentence is not a written one, so every kept count has to
be reported next to how many of those lines were copied verbatim; a comparison is worthless if its two arms are
scored by different rules, which I shipped once and had to withdraw; and a measurement that does not come from a
stored run file is a story, so the results page is generated from the files and refuses to print a number it
cannot read.

**What would you improve?** Three things, in order. Real notebook pages: every fixture here is synthetic, written
by the same person who wrote the checker, so the next step is a page a student actually owns. A prompt a larger
model follows: everything published is a 1.5B on one vCPU, which is a floor, and the 7B measured on a rented CPU
kept 31 of 40 on the tuned set with 28 of them copied against the 1.5B's 21, kept 15 of 19 on one fresh set with
every kept line copied against the 1.5B's 19, and on a second fresh set both kept 13 with the 7B copying none and the 1.5B's 13 there being its own quote cut short at the generation limit rather than written lines. The failure is the prompt skeleton, not the model, so the next attempt is the
prompt rather than more rows. And the vocabulary limit itself: the checker is frozen by design review, so the honest route is
disclosure plus the refusal path, and the dishonest route, adding a curated word list until the tests pass, is the
one this project deliberately did not take.

## 4. What he has to decide

1. Whether to record the two-minute video from this script, or to have the existing 2:31 cut stand.
2. Whether the written answers go in as they are or in his own words.
3. Whether the submission form is actually open for him, and if it is, whether to submit.
