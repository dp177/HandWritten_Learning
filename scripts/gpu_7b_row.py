"""Produce the 7B row of every writer measurement on a machine with a GPU.

Why this exists. Every writer number in this project was produced by a 1.5B on one vCPU, because that is
what the loop's box has (D81, D125). The 7B Q4_K_M is 4.68 GB and cannot load there, so the best number
the project does not have is behind hardware rather than behind code. This script is the whole path on the
other side of that line: download the model, run the same three frozen writer measurements through the same
harness with the same prompts, regenerate RESULTS.md, and print the new row beside the old one on the same
rows.

What it needs, in full:

* disk: 6 GB free. The GGUF is 4.68 GB in two shards, plus the repo and its virtualenv.
* memory: 8 GB of GPU VRAM (model plus 2048-token context), or 8 GB of system RAM to run on the CPU.
* time: about 15 minutes on a free T4. Roughly a minute to load the model, then about 4 seconds per row for
  100 rows of at most 90 generated tokens. On a CPU it is hours, which is why the row is unmeasured here.

If a run is cut off. The last attempt on a Kaggle GPU died on a session timeout. Run this again with the same
arguments: every row is flushed to `runs/` as it finishes, each measurement skips the rows already stored, and
`--only` runs one measurement at a time so a single 30-minute session finishes it with room to spare.

What is and is not GPU-specific here: only the download and the install line. `--model PATH` points the whole
path at any GGUF already on disk, which is how every part of this script was tested locally with the 1.5B
standing in for the 7B (round 100, D126).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"
HF = "https://huggingface.co/Qwen/Qwen2.5-7B-Instruct-GGUF/resolve/main/"
SHARDS = ["qwen2.5-7b-instruct-q4_k_m-00001-of-00002.gguf",
          "qwen2.5-7b-instruct-q4_k_m-00002-of-00002.gguf"]
BYTES = 4683073632  # the size this project prices the 7B at in fixtures/environment.json
LABEL = "Qwen2.5-7B-Instruct Q4_K_M (GPU, llama.cpp)"
TAG = "7bq4"

# name -> (script, the run file the 1.5B wrote, the run file the 7B writes)
MEASUREMENTS = {
    "tuned": ("measure_outcomes_v2.py", "refusal-outcomes-v2.jsonl", f"refusal-outcomes-v2-{TAG}.jsonl"),
    "fresh": ("measure_writer_fresh.py", "writer-fresh.jsonl", f"writer-fresh-{TAG}.jsonl"),
    "fresh2": ("measure_repair_fresh2.py", "answerable-fresh2-single.jsonl",
               f"answerable-fresh2-single-{TAG}.jsonl"),
}
INSTALL = 'CMAKE_ARGS="-DGGML_CUDA=on" pip install llama-cpp-python==0.3.38'


def free_gb(path: Path) -> float:
    return shutil.disk_usage(path).free / 1e9


def have_gpu() -> str:
    if not shutil.which("nvidia-smi"):
        return "no nvidia-smi on PATH"
    out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                         capture_output=True, text=True)
    return out.stdout.strip() or out.stderr.strip() or "nvidia-smi returned nothing"


def report_check() -> int:
    print("== what this run needs")
    print(f"  disk   {BYTES / 1e9:.2f} GB for the model, 6 GB free to be safe; here: {free_gb(ROOT):.1f} GB free")
    try:
        ram = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1e9
        print(f"  memory 8 GB; here: {ram:.1f} GB of system RAM")
    except (ValueError, OSError):
        print("  memory 8 GB; here: not readable")
    print(f"  gpu    {have_gpu()}")
    try:
        import llama_cpp  # noqa: F401
        print(f"  llama-cpp-python {llama_cpp.__version__} is importable")
    except ImportError:
        print(f"  llama-cpp-python is not installed; install it with: {INSTALL}")
    print("  time   about 15 minutes on a T4: ~1 minute to load, ~4 s per row for 100 rows")
    return 0


def download(models: Path) -> Path:
    models.mkdir(parents=True, exist_ok=True)
    for name in SHARDS:
        dest = models / name
        if dest.exists() and dest.stat().st_size > 1_000_000_000:
            print(f"  have {name} ({dest.stat().st_size / 1e9:.2f} GB)")
            continue
        part = dest.with_suffix(".part")
        start = part.stat().st_size if part.exists() else 0
        request = urllib.request.Request(HF + name, headers={"Range": f"bytes={start}-"} if start else {})
        print(f"  fetching {name}" + (f" from {start / 1e9:.2f} GB" if start else ""))
        with urllib.request.urlopen(request, timeout=120) as response, part.open("ab") as handle:
            while True:
                chunk = response.read(1 << 22)
                if not chunk:
                    break
                handle.write(chunk)
        part.rename(dest)
    total = sum((models / name).stat().st_size for name in SHARDS)
    if total < BYTES * 0.95:
        raise SystemExit(f"downloaded {total} bytes, expected about {BYTES}; delete {models} and retry")
    print(f"  model ready: {total / 1e9:.2f} GB")
    return models / SHARDS[0]


def run(script: str, model: Path, label: str, tag: str, limit: int) -> int:
    command = [sys.executable, str(ROOT / "scripts" / script), str(model), label]
    if limit and script == "measure_outcomes_v2.py":
        command.append(str(limit))
    command += ["--tag", tag]
    print(f"== {script} {' '.join(command[2:])}", flush=True)
    started = time.time()
    code = subprocess.run(command, cwd=ROOT).returncode
    print(f"== {script} exit {code} in {time.time() - started:.0f}s", flush=True)
    return code


def _rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def _kept(rows: list[dict], key: str = "outcome") -> int:
    return sum(1 for row in rows if row.get(key) == "kept")


def _copied(rows: list[dict]) -> int:
    """Kept lines that are their own quote word for word, which is a copy rather than a written sentence."""
    return sum(1 for row in rows
               if row.get("outcome") == "kept" and row.get("line") and row.get("quote")
               and " ".join(row["line"].split()) == " ".join(row["quote"].split()))


def compare() -> None:
    print("\n== the same rows, two models")
    for name, (_, small_file, big_file) in MEASUREMENTS.items():
        small, big = _rows(RUNS / small_file), _rows(RUNS / big_file)
        if not big:
            print(f"  {name:6s} not run on the 7B yet")
            continue
        model = big[0].get("model", "?")
        print(f"  {name:6s} 1.5B kept {_kept(small)}/{len(small)}   "
              f"7B kept {_kept(big)}/{len(big)} with {_copied(big)} copied verbatim   [{model}]")
    print("  A kept line passed the deterministic checks; it is not claimed semantically correct.")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="print what the run needs and what is present")
    parser.add_argument("--download-only", action="store_true",
                        help="fetch the model and stop, for a notebook that runs its own measurement next")
    parser.add_argument("--model", type=Path, help="a GGUF already on disk; skips the download")
    parser.add_argument("--models", type=Path, default=Path("/tmp/models"), help="where the download goes")
    parser.add_argument("--label", default=LABEL)
    parser.add_argument("--tag", default=TAG)
    parser.add_argument("--only", choices=sorted(MEASUREMENTS), action="append", help="one measurement, repeatable")
    parser.add_argument("--limit", type=int, default=0, help="tuned row only: run at most N rows in this invocation, then stop (resume runs the next N)")
    parser.add_argument("--no-page", action="store_true", help="skip regenerating RESULTS.md")
    args = parser.parse_args(argv[1:])

    if args.check:
        return report_check()

    model = args.model if args.model else download(args.models)
    if args.download_only:
        print(f"== model ready at {model}; stopping as asked (--download-only)")
        return 0
    if not model.exists():
        raise SystemExit(f"{model} is not there")
    print(f"== model {model} ({model.stat().st_size / 1e9:.2f} GB)")

    codes = []
    for name in (args.only or list(MEASUREMENTS)):
        script = MEASUREMENTS[name][0]
        codes.append(run(script, model, args.label, args.tag, args.limit))

    if not args.no_page:
        print("== regenerating RESULTS.md from the stored run files")
        subprocess.run([sys.executable, str(ROOT / "scripts" / "make_results.py")], cwd=ROOT)
    compare()
    failed = [name for name, code in zip(args.only or list(MEASUREMENTS), codes) if code != 0]
    if failed:
        print(f"\n{len(failed)} measurement(s) exited non-zero: {', '.join(failed)}. "
              "Run again with the same arguments to continue from the rows already stored.")
        return 1
    print("\nRow complete. Commit runs/ additions that the project commits, plus the regenerated RESULTS.md.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
