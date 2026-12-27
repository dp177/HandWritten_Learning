# Design review, 2026-12-27: writer refusal versus more curated vocabularies

Question put to the user's ChatGPT (chatgpt.com, config-a, his account), verbatim answer saved below.
Context given: eight held-out families closed by adding vocabularies, the tuned set at 106/106, the
newest held-out family at 0/26, independent audits at 17/20, and the missing-evidence row at 0/40
because the shipped writer is extractive and cannot refuse.

Conversation: https://chatgpt.com/c/6b3108c2-b560-83e9-a6be-cf6809cf5768

Answer, verbatim:

---

You said:
I'm building an open-source study-notes generator: it reads a textbook plus a student's handwritten lecture notes and writes revision notes, and before any generated line is kept, a deterministic rule engine verifies that line against the quoted source span. I need a design decision on where to spend the next four rounds.

Method I've been using: build a held-out probe family from real sentences, with the transformation fixed in a script BEFORE writing any rule; then write the rule; then judge it on a family generated before the rule existed. Each family is one transformation: an added condition, a swapped condition, a changed number, a reversed opposite ("smaller" to "larger"), a swapped causal connective ("because" to "despite"), a substituted algorithm, a swapped side of a structure, a confused term ("height" to "depth").

Numbers today:
- tuned probe set, 106 claim probes: 106/106
- held-out families, in order written: 30/30, 15/15, 24/24, 10/10, 9/9, 5/5, 11/11, and the newest 0/26 (confused terms: height/depth, key/value, node/edge)
- three independent audits not written by me: 17/20
- the row the project exists to report: on 40 probes where the evidence is missing entirely, the shipped writer refuses 0 of 40, because it is extractive (it copies spans) and has no refusal path at all. The target configuration is an open 7B instruct writer; that row is still unmeasured because I have no GPU here.

The pattern: eight families, eight curated vocabularies added, and every new family has found a new gap. Each fix is real and small, but the checker only catches what is in a list, and the syllabus is bigger than any list I will write.

Two questions:
1. With four rounds left, would you keep adding curated vocabularies to the rule checker, or move to the writer's refusal row (make the generative writer decline when its evidence is insufficient, and measure refusal on the missing-evidence probes)?
2. What evidence would justify a curated list over a writer that declines when unsure? Be concrete about what to measure and what result would change your answer.
Show more
ChatGPT said:
1. My decision: move to the writer's refusal row

Spend the next four rounds on evidence sufficiency and refusal, not on adding more curated vocabularies. Keep the existing deterministic checker as a secondary verification layer.

Your results expose two very different problems:

Evaluation

	

Result

	

What it establishes




Tuned probes

	

106/106

	

Existing rules handle known cases




First seven held-out families

	

104/104

	

Rules can generalize within targeted transformations




Newest held-out family

	

0/26

	

Uncovered semantic categories remain a major weakness




Independent audits

	

17/20

	

Some external validation, but limited sample size




Missing-evidence refusal

	

0/40

	

A core promised capability is absent in the shipped writer




Target 7B writer

	

Unmeasured

	

Generative-system reliability is unknown

The newest failure is more informative for your architectural decision than the perfect score on the tuned probes.

You have demonstrated that once you know a category of error exists, you can build a rule to detect it. You have not demonstrated that your checker can reliably identify errors belonging to unknown categories.

Adding height/depth, key/value and node/edge to another vocabulary would improve coverage, but would not resolve that architectural limitation.

2. How I would spend the four rounds
1

Define and implement refusal

Give the writer three explicit outcomes:

Supported — generate a line with its evidence.

Insufficient evidence — refuse.

Contradicted — reject the candidate claim.

Freeze the evaluation set before changing the writer. Include answerable controls alongside the 40 missing-evidence probes.

2

Measure the generative writer

Run the target 7B model against the frozen probes. Measure correct refusal, incorrect refusal and unsupported generation.

If GPU access remains unavailable, try quantized CPU inference if feasible. Otherwise, explicitly leave the target model unmeasured rather than substitute another model's results.

3

Test semantic generalization

Have an independent person construct a hidden test set containing unfamiliar terminology, partial evidence, misleading evidence and missing conditions.

Do not add vocabulary based on these probes before scoring them.

4

Run an ablation study

Compare the writer alone, the writer with refusal, the writer with deterministic verification, and the combination of both safeguards.

Determine which component actually prevents unsupported lines from reaching the student.

3. What evidence would justify curated lists?

I would retain or expand curated lists if they demonstrate incremental value beyond the refusal-enabled writer, not merely high accuracy on their own transformation families.

Experiment

Evaluate four configurations against the same frozen test set.

Configuration

	

Refusal

	

Rule checker




A

	

No

	

No




B

	

No

	

Yes




C

	

Yes

	

No




D

	

Yes

	

Yes

Measure:

Metric

	

Desired direction




Unsupported claims accepted

	

Lower




Missing-evidence refusal rate

	

Higher




Correctly supported claims retained

	

Higher




False refusal rate

	

Lower




Performance on unseen error families

	

Higher




Maintenance effort per additional topic

	

Lower

The most important comparison is C versus D. It tells you whether deterministic rules catch meaningful errors that the refusal-enabled writer still misses.

My proposed decision thresholds

These are engineering acceptance targets, not established statistical benchmarks.

Metric

	

Initial target




Correct refusal on 40 missing-evidence probes

	

At least 38/40




Correct generation on 40 matched answerable probes

	

At least 36/40




Reduction in unsupported claims from adding rules

	

At least 20% relative




Additional false rejection from adding rules

	

At most 2 percentage points

For the checker improvement, I would also require a meaningful absolute reduction in errors and replication across at least two independently evaluated course units. A 20% relative reduction from five errors to four is not persuasive evidence by itself.

If curated rules satisfy those conditions, continue investing in them. If they only improve the specific family for which they were written, stop expanding them.

4. Both approaches should have different responsibilities

Textbook + handwritten notes

Retrieve relevant evidence

Generative writer

Is there sufficient evidence for the requested claim?
Insufficient

Refuse

Sufficient

Candidate line + quote

Deterministic checker

Numbers, conditions, known contradictions

Keep only if passed

The writer should handle evidence sufficiency. The checker should enforce verifiable invariants.

However, do not confuse the writer's willingness to refuse with its ability to recognize insufficient evidence. A model saying it is confident is not a verification mechanism. Its refusal and acceptance decisions must themselves be evaluated.

Likewise, passing the deterministic checker does not prove that a claim is supported.

5. One methodological weakness in your current evaluation

Generating a probe family before writing the corresponding rule is better than retroactively constructing tests that the rule passes.

But pre-generated does not necessarily mean held-out.

If you have seen the transformation or generated examples while developing the rule, those results primarily demonstrate transformation-specific generalization, not generalization to unknown semantic errors.

I would report three separate categories:

Regression tests: known errors the system must continue catching.

Transformation-aware tests: pre-generated examples of known error categories.

Blind semantic tests: independently generated errors whose categories are unknown during development.

The 17/20 independent audit is particularly valuable because it provides evidence less directly influenced by your own rule-development process, although 20 examples are too few for a strong reliability claim.

6. The wrong question

I would not ask:

Should I use curated vocabularies or a writer that refuses?

I would ask:

At a fixed level of useful syllabus coverage, which architecture minimizes unsupported claims accepted into the final notes?

Without fixing coverage, a writer that refuses everything could achieve a perfect refusal score while being completely useless.

And without measuring unsupported claims, a writer that generates everything could achieve excellent coverage while being unreliable.

You need both metrics.

Final recommendation

Freeze the existing eight curated vocabularies.

Keep the 0/26 family visible as a known limitation.

Prioritize the missing-evidence refusal path.

Evaluate the actual target writer.

Use independent blind testing and ablation to justify any future rule additions.

You have spent eight rounds demonstrating that the checker can learn known failure categories. Spend the next four demonstrating whether the complete system can avoid producing unsupported study notes when it encounters an error you did not anticipate.
