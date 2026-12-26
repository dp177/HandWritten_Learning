#!/usr/bin/env bash
# Local-model refusal probe on a free Kaggle GPU: clone the repo, apply the
# local-model patch, serve Ollama, pull the models, run the probe.
set -uo pipefail
WORK=/kaggle/working
REPO=$WORK/hwl

echo "== gpu"
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader || true

if [ ! -d "$REPO/.git" ]; then
  git clone --depth 1 https://github.com/dp177/HandWritten_Learning.git "$REPO" || exit 1
fi
# The bundle is only needed when the run carries files that are not yet in the
# repository; once they are committed, the clone is enough.
if [ -f "$WORK/hwl_bundle.tgz" ]; then
  tar xzf "$WORK/hwl_bundle.tgz" -C "$REPO" && echo "== patch applied"
else
  echo "== no patch bundle, running the repository as cloned"
fi
ls -l "$REPO/eval/refusal_probe.py" "$REPO/src/notes_after_midterms/agents/ollama_writer.py"

pip -q install --no-input pypdf reportlab jinja2 2>&1 | tail -3

# The Kaggle image ships no zstd and Ollama's installer needs it to unpack.
if ! command -v zstd >/dev/null 2>&1; then
  (apt-get install -y zstd || (apt-get update -qq && apt-get install -y zstd)) >/tmp/apt-zstd.log 2>&1 || true
fi
curl -fsSL https://ollama.com/install.sh | sh 2>&1 | tail -3 || true
if ! command -v ollama >/dev/null 2>&1; then
  echo "== installer failed, unpacking the release tarball"
  curl -fL https://ollama.com/download/ollama-linux-amd64.tgz -o /tmp/ollama.tgz && tar xzf /tmp/ollama.tgz -C /usr/local
fi
nohup ollama serve > /tmp/ollama.log 2>&1 &
for i in $(seq 1 60); do curl -sf http://127.0.0.1:11434/api/tags >/dev/null 2>&1 && break; sleep 2; done
curl -s http://127.0.0.1:11434/api/version; echo
ollama pull qwen2.5:7b-instruct 2>&1 | tail -2
ollama pull bge-m3 2>&1 | tail -2
ollama list

cd "$REPO" || exit 1
export PYTHONPATH=src:.
# Four prompt variants, one thing changed at a time, on the same 60 probes.
# Retrieval is skipped: it does not depend on the prompt, and its numbers are
# already published from the previous run.
for variant in base answer_criteria refusal_last restate; do
  echo "== variant $variant"
  python3 -m eval.refusal_probe --model qwen2.5:7b-instruct --prompt-variant "$variant" --skip-retrieval
done
echo "== reports"
ls -la runs/ 2>/dev/null | tail -5
