# Design review, 2026-12-27: the blind family's vocabulary limit, and what to do about it

Question put to the user's ChatGPT (chatgpt.com, config-a, his account), answer saved below verbatim.
Context given: the pre-registered blind family (four Wikipedia articles, fixed schedule, seed 20261227,
committed as a75c3d0 before any measurement) at 33/40, with control 20/20, number 4/4, negation 4/4,
condition 3/4, antonym 1/4, entity 1/4; the earlier review's freeze on new curated vocabulary; the sandbox
at 2 GB RAM and one vCPU; and three options (keep and disclose, a mechanically derived polarity dictionary,
or a small local model as a second-opinion checker).

Conversation: https://chatgpt.com/c/6b314717-f944-83e8-9196-81cbcaf4208b

Answer, verbatim:

---

My pick: (a) — keep the rules and publish the measured limitation.

Do not replace the two list-driven rules yet, expand their vocabularies, or introduce a model into the verification path.

You now have evidence that distinguishes generalizable rule behavior from vocabulary-dependent rule behavior. That is more valuable than another round of improvements fitted to a known failure set.

1. What your blind evaluation actually establishes

Category

	

Result

	

Detection rate




Verbatim controls

	

20/20

	

100%




Number changed

	

4/4

	

100%




Negation inserted

	

4/4

	

100%




Condition added

	

3/4

	

75%




Antonym flipped

	

1/4

	

25%




Entity swapped

	

1/4

	

25%

Overall accuracy

33/40 (82.5%)

Incorrect claim detection

13/20 (65%)

Number and negation detection

8/8 (100%)

Antonym and entity detection

2/8 (25%)

I would not headline only the 82.5% overall accuracy. The 65% incorrect-claim detection rate is arguably more important for a verification system.

Also, 20/20 verbatim controls establish zero observed false refusals on exact restatements, not on valid paraphrases generally.

2. Why I reject option (b)

A mechanically derived polarity dictionary is still a vocabulary-dependent mechanism. You have changed how the vocabulary is constructed, not removed the underlying limitation.

There are three problems:

Antonymy is contextual. Word co-occurrence does not establish whether two words are opposites.

Entity substitution requires semantic grounding. Lexical differences alone cannot reliably distinguish an incorrect substitution from a legitimate paraphrase.

Evaluation contamination. Deriving the dictionary from the four Wikipedia articles would compromise their status as a blind evaluation corpus for the resulting checker.

A deterministic, source-aligned token-difference check could be worth investigating independently. However, it would be a conservative mismatch detector, not a general contradiction detector. It would also need to be evaluated against valid paraphrases.

Option (b) currently changes the mechanism without demonstrating that it solves the underlying problem.

3. Why I reject option (c) for production

A small local model could be useful as a separate research baseline, but I would not put it into the production verification path.

Your current architectural advantage is:

Deterministic execution.

Inspectable rejection rules.

Low computational requirements.

No dependency on model judgment.

A model introduces a new class of semantic decision errors that your Python rules do not have, even if its inference is configured deterministically.

Testing a model separately is scientifically useful. Integrating it is a different architectural decision.

4. The strongest argument against my own pick

You are knowingly retaining a verifier that misses 75% of the tested antonym and entity contradictions.

For an ordinary text-processing tool, this might be acceptable. For a study-notes verifier, these are consequential failures: a student could learn an incorrect definition, property, or algorithmic relationship while the system marks it as verified.

Publishing limitations does not prevent those incorrect claims from reaching the student.

That is the strongest objection to option (a). I would therefore distinguish between these two outcomes:

Passed deterministic checks

Verified semantically correct

Your system can currently claim the former, but not reliably the latter.

5. What I would do next

Freeze the current checker and its blind benchmark results.

Spend the next evaluation round on valid paraphrases from unseen sources, rather than another contradiction family. You need to establish how much semantic variation the checker accepts without incorrectly refusing supported claims before designing a more conservative replacement.

One minor reporting correction: you mention eight closed held-out families, but list only seven closed-family scores.

Final decision

Option

	

Decision




(a) Retain rules and disclose limitations

	

Choose




(b) Mechanically derived lexical dictionary

	

Do not pursue yet




(c) Small local model

	

Optional experimental baseline only

The blind benchmark has identified a boundary of the current architecture. Treat that boundary as a research result, not automatically as a bug that requires another rule.
