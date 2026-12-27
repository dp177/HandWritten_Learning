# Filling the model row on a free GPU

The rule-only checker scores 88/146 on the frozen probe set. The model-backed row cannot be
measured in the sandbox the loop runs in (D81), because no model is reachable there. This is the
one notebook run that fills it, and it needs no API key.

## Cells

1. Install and start Ollama, then pull the model the writer uses:

   ```bash
   !curl -fsSL https://ollama.com/install.sh | sh
   !nohup ollama serve > /tmp/ollama.log 2>&1 &
   !sleep 5 && ollama pull qwen2.5:7b-instruct
   ```

2. Upload `runs/probes-for-model.jsonl` from the repo, or clone the repo:

   ```bash
   !git clone https://github.com/dp177/HandWritten_Learning.git hwl
   ```

3. Ask the model for one word per claim. Temperature 0, so the answers are reproducible:

   ```bash
   !cd hwl && python scripts/model_row_kaggle.py --backend ollama --model qwen2.5:7b-instruct --out verdicts.jsonl
   ```

4. Import the verdicts and read the table. This is the step that turns a notebook run into a
   fixture rather than a claim in a message:

   ```bash
   !cd hwl && python scripts/import_model_verdicts.py verdicts.jsonl qwen2.5-7b-instruct
   ```

5. Commit `fixtures/probes/model_verdicts.json` back to the repo, and the row is filled with
   per-category counts and a Wilson interval beside the rule-only numbers.

## What to expect, and what would falsify the review's advice

The rules get 40/40 on supported claims and 25/30 on entity swaps. If the model beats the rules
on the negative categories without losing supported claims, the review's recommendation to put a
model in the checker is confirmed on this pipeline. If it does not, the rule-only checker stays
and the model row is published as measured.
