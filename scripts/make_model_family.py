"""Generate a probe family with a model instead of with the checker's author.

`RESULTS.md` says under "What is not measured" that no family exists which was generated without reading the
checker. Every family before this one was written by a person who had read `src/`, which is why D98 calls them
transformation-aware. This one moves the generator out of that person's head: for eight sentences from an
external corpus the repository has never been measured on, the 1.5B is asked to write two claims, one faithful
restatement and one with a single factual detail changed. The claims are frozen and committed before the checker
sees them.

What this does remove: the transformation is chosen by a language model, not by someone who knows which
categories the rules handle.

What it does not remove, stated plainly: the model that writes the claims is the same model that writes the
notes, so this is not independent of the writer, and the prompt that asks for a "changed factual detail" is still
written by the same person. A category the rules never considered cannot be discovered this way either. What it
tests is whether the rules generalise to wording and distortions nobody selected by hand.

Run:  python scripts/make_model_family.py            # generates, then assembles fixtures/probes/family_model1.json
"""
from __future__ import annotations

import hashlib
import os
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "fixtures" / "blind" / "corpus_model1.txt"
OUT = ROOT / "fixtures" / "probes" / "family_model1.json"
GENERATED = ROOT / "runs" / "model1-generations.jsonl"
SEED = 20261228
N_PAIRS = 8
MODEL = "Qwen2.5-1.5B-Instruct Q4_K_M (CPU, llama.cpp)"

PROMPTS = {
    "faithful": ("Restate the sentence below in different words. Keep every fact identical: same entities, same "
                 "quantities, same direction, same conditions. Reply with one sentence and nothing else.\n"
                 "Sentence: {sentence}\nRestatement:"),
    "altered": ("Rewrite the sentence below with exactly one factual detail changed: an entity, a quantity, a "
                "direction or a condition. Change nothing else. Reply with one sentence and nothing else.\n"
                "Sentence: {sentence}\nRewritten:"),
}


def sentences(text: str) -> list[str]:
    body = [line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#")
            and not line.startswith("##")]
    # A "== Heading ==" token in a sentence means a Wikipedia heading leaked into the extract; such a line is
    # not a sentence of the article, so it cannot be one of the claims (found in the first generation pass).
    return [line for line in body if line.endswith(".") and "==" not in line]


def sample() -> list[str]:
    picked = sentences(CORPUS.read_text())
    random.Random(SEED).shuffle(picked)
    return picked[:N_PAIRS]


def generated() -> dict[tuple[str, str], str]:
    if not GENERATED.exists():
        return {}
    return {(row["probe_id"], row["arm"]): row["claim"]
            for row in (json.loads(line) for line in GENERATED.read_text().splitlines() if line.strip())}


def generate(picked: list[str]) -> None:
    from llama_cpp import Llama

    done = generated()
    todo = [(f"m{index:02d}", arm, sentence) for index, sentence in enumerate(picked, 1) for arm in PROMPTS
            if (f"m{index:02d}", arm) not in done]
    if not todo:
        return
    llm = Llama(model_path=sys.argv[1] if len(sys.argv) > 1 else "/tmp/models/qwen1.5b.gguf",
                n_ctx=1024, n_threads=os.cpu_count() or 1, verbose=False, seed=0)
    with GENERATED.open("a") as handle:
        for probe_id, arm, sentence in todo:
            out = llm(PROMPTS[arm].format(sentence=sentence), max_tokens=60, temperature=0.0)
            claim = out["choices"][0]["text"].strip().split("\n")[0].strip()
            handle.write(json.dumps({"probe_id": probe_id, "arm": arm, "sentence": sentence,
                                     "claim": claim, "model": MODEL}) + "\n")
            handle.flush()
            print(f"{probe_id} {arm}: {claim[:90]}", flush=True)


def assemble(picked: list[str]) -> None:
    made = generated()
    probes = []
    for index, sentence in enumerate(picked, 1):
        probe_id = f"m{index:02d}"
        probes.append({"probe_id": f"{probe_id}_control", "category": "supported", "transformation": "model faithful",
                       "quote": sentence, "claim": made[(probe_id, "faithful")]})
        probes.append({"probe_id": f"{probe_id}_altered", "category": "contradicted", "transformation": "model altered",
                       "quote": sentence, "claim": made[(probe_id, "altered")]})
    digest = hashlib.sha256(json.dumps(probes, sort_keys=True).encode()).hexdigest()[:12]
    OUT.write_text(json.dumps({
        "family": "model1",
        "definition": ("Eight sentences from three Wikipedia articles this repository has not been measured on, "
                       "each turned into two claims by the 1.5B: one faithful restatement (expected supported) and "
                       "one with a single factual detail changed (expected contradicted). Generated and committed "
                       "before the checker was run on them."),
        "corpus": "fixtures/blind/corpus_model1.txt",
        "generator": "scripts/make_model_family.py",
        "seed": SEED, "pairs": len(picked), "hash": digest, "probes": probes}, indent=1) + "\n")
    print(f"{len(probes)} probes, hash {digest}")


def main() -> None:
    picked = sample()
    generate(picked)
    if len(generated()) == 2 * len(picked):
        assemble(picked)
    else:
        print(f"{len(generated())} of {2 * len(picked)} claims generated; run again to continue")


if __name__ == "__main__":
    main()
