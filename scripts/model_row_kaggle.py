"""Fill the model row of the probe set: ask a model for one word per claim.

This is the piece that cannot run in the sandbox the loop works in (D81) and can run in a
Kaggle notebook with a GPU. It reads `runs/probes-for-model.jsonl`, asks the model the
instruction carried in each line, and writes the verdicts in the shape
`scripts/import_model_verdicts.py` accepts.

Two backends, both free: an Ollama endpoint (what the project already uses for the writer) or
a transformers pipeline loading the same model. Nothing here needs a key.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

PROBES = Path("runs/probes-for-model.jsonl")
OUT = Path("verdicts.jsonl")
ALLOWED = ("SUPPORTED", "INSUFFICIENT", "CONTRADICTED")


def ask_ollama(model: str, prompt: str, url: str) -> str:
    import urllib.request

    body = json.dumps({"model": model, "prompt": prompt, "stream": False,
                       "options": {"temperature": 0}}).encode()
    request = urllib.request.Request(f"{url.rstrip('/')}/api/generate", data=body,
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=120) as handle:
        return json.loads(handle.read())["response"]


def ask_transformers(pipeline, prompt: str) -> str:
    out = pipeline(prompt, max_new_tokens=8, do_sample=False, return_full_text=False)
    return out[0]["generated_text"]


def normalise(text: str) -> str:
    upper = text.upper()
    for word in ALLOWED:
        if word in upper:
            return word
    # A one-word answer that is none of the three is recorded as INSUFFICIENT, which is the
    # refusal class: it keeps the model from being credited for a lucky SUPPORTED.
    return "INSUFFICIENT"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend", choices=["ollama", "transformers"], default="ollama")
    parser.add_argument("--model", default="qwen2.5:7b-instruct")
    parser.add_argument("--url", default="http://127.0.0.1:11434")
    parser.add_argument("--probes", default=str(PROBES))
    parser.add_argument("--out", default=str(OUT))
    args = parser.parse_args()

    lines = [json.loads(line) for line in Path(args.probes).read_text().splitlines() if line.strip()]
    pipe = None
    if args.backend == "transformers":
        from transformers import pipeline as hf_pipeline

        pipe = hf_pipeline("text-generation", model=args.model, device_map="auto")

    written = 0
    with Path(args.out).open("w") as handle:
        for row in lines:
            prompt = f"{row['instruction']}\n\nClaim: {row['claim']}\nQuote: {row['quote']}\nVerdict:"
            raw = ask_ollama(args.model, prompt, args.url) if pipe is None else ask_transformers(pipe, prompt)
            handle.write(json.dumps({"probe_id": row["probe_id"], "verdict": normalise(raw),
                                     "raw": raw.strip()[:40]}) + "\n")
            written += 1
            if written % 20 == 0:
                print(f"{written}/{len(lines)}", flush=True)
    print(f"wrote {written} verdicts to {args.out}")


if __name__ == "__main__":
    main()
