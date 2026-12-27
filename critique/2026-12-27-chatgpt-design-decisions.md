# ChatGPT review, 2026-12-27: the depth band and the refusal rate

Asked by Daksh's instruction ("Ask gpt and work tirelessly"). Conversation: https://chatgpt.com/c/6b30c263-caf4-83e9-a21f-5e9abf614f23 (his account, 6.2 Sol High).
Recorded verbatim, including the formatting artefacts of the transcript export. Nothing is edited below the line.

---


My recommendations

Decision

	

Pick

	

Reason

Depth band

	

(b) Label more topics and re-fit

	

Preserve the intended personalization, but test whether structural emphasis is actually predictable.

Refusal rate

	

(b) Build a span-selection task

	

Reduce the opportunity to generate unsupported claims rather than relying on a checker to catch them afterward.

Both questions are partially misframed, particularly the first.

1. Depth band: choose (b), with conditions

A result of 4/12 is not sufficient evidence that the composite captures topic depth. With three depth bands, uniformly random classification would also have an expected accuracy of 33.3%.

That does not prove the composite is useless, but you have not demonstrated its usefulness.

Why not the other options?

(a) Keep the composite: You would be shipping a personalization mechanism without credible evidence that it personalizes correctly.

(c) Use syllabus requirements: This measures curriculum importance rather than student emphasis. It changes the product's intended behavior instead of fixing the measurement problem.

What I would do

Label another 20 topics, but do not simply optimize weights against all 32.

Define explicit criteria for exam-ready, working and deep.

Collect topics from different notebooks or courses.

Evaluate simple baselines alongside the composite.

Keep some topics completely unseen during fitting.

Freeze the thresholds before evaluating those unseen topics.

Measure:

Metric

	

Purpose

Exact band accuracy

	

Correct depth classification

Mean absolute band error

	

Severity of classification mistakes

Spearman correlation

	

Whether the system correctly orders topics by depth

Majority-class baseline

	

Whether the composite adds predictive value

Twenty additional topics are enough for an exploratory experiment, not enough to establish generalization confidently.

Are you asking the wrong question?

Partially. You are treating structural emphasis and required study depth as the same variable.

A student might devote half a page to AVL rotations because they already understand them, even though several lines are necessary to explain them adequately.

I would separate the two:

Notebook emphasis

Extract count, formula density, diagram count

Determines preferred level of detail

Target depth band

Exam-ready / Working / Deep

Syllabus coverage constraint

Minimum content needed to satisfy required learning outcomes

Final note budget

Personalized depth without sacrificing essential coverage

This makes the syllabus a coverage constraint, not a replacement for personalization.

If the composite still cannot consistently outperform simple baselines after the next experiment, remove automatic topic-level depth prediction and use an explicit user-selected depth instead.

2. Refusal rate: choose (b)

Your fundamental problem is not that the model refuses too infrequently. It is that a correct citation does not necessarily establish a correct claim.

Your checker results demonstrate this clearly:

Restatements

13/13 (100%)

Dropped conditions

7/10 (70%)

Contradictions

5/9 (56%)

Overall

25/32 (78%)

Adding a model-based checker might improve semantic verification, but you would introduce another probabilistic component before establishing whether unconstrained composition is necessary.

Instead, constrain the writer's output space.

Recommended architecture
Learning requirement
Retrieve candidate source spans

7B model: span selector

Select span ID or NONE

Valid span

Render extract with citation

NONE

Explicitly mark insufficient evidence

This prevents the model from freely generating new propositions. It does not guarantee that the selected span is relevant, sufficient, or correctly attributed to the topic. Those remain evaluation problems.

I would consider option (c) only after measuring the residual errors of this constrained architecture.

3. Do 20 refusal probes mean anything?

Yes, as a diagnostic experiment. No, as a reliable estimate of production behavior.

Using approximate 95% Wilson confidence intervals:

Observation

	

Observed rate
