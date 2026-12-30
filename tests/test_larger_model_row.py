"""The 7B row's two states: absent is a stated fact, present is a table with the copied share beside it.

`scripts/gpu_7b_row.py` produces the row on a GPU, which this machine is not, so the page has to be honest in
both directions: when the tagged run files are absent it says the row was not run here and why, and when they
are present it prints the row beside the 1.5B on the same rows with the copied count in the same row (round 100).
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _page(runs: Path, out: Path) -> str:
    result = subprocess.run([sys.executable, str(ROOT / "scripts" / "make_results.py"),
                             "--runs", str(runs), "--out", str(out)], capture_output=True, text=True)
    # The generator exits 2 when a required run file is absent, and still writes the page. A temp runs
    # directory is absent by construction, so 0 and 2 are both fine here; anything else is a real failure.
    assert result.returncode in (0, 2), result.stderr[-2000:]
    assert out.exists(), "the generator did not write the page"
    return out.read_text()


def test_absent_row_is_stated_not_skipped(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    runs.mkdir()
    page = _page(runs, tmp_path / "RESULTS.md")
    assert "the same rows on a 7B Q4: *not run here*" in page
    assert "scripts/gpu_7b_row.py" in page
    assert "The same rows on a larger model" not in page


def test_present_row_prints_kept_and_copied(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    runs.mkdir()
    small = [{"probe_id": f"p{n}", "line": "a written line", "quote": "the source sentence",
              "outcome": "kept" if n < 3 else "withheld"} for n in range(4)]
    big = [{"probe_id": "p0", "line": "a written line", "quote": "the source sentence", "outcome": "kept"},
           {"probe_id": "p1", "line": "the source sentence", "quote": "the source sentence", "outcome": "kept"},
           {"probe_id": "p2", "line": "", "quote": "", "outcome": "withheld"},
           {"probe_id": "p3", "line": "", "quote": "", "outcome": "withheld"}]
    for row in big:  # a real run labels every row with the model that wrote it
        row["model"] = "a 7B that ran elsewhere"
    (runs / "writer-fresh.jsonl").write_text("".join(json.dumps(row) + "\n" for row in small))
    (runs / "writer-fresh-7bq4.jsonl").write_text("".join(json.dumps(row) + "\n" for row in big))
    page = _page(runs, tmp_path / "RESULTS.md")
    assert "The same rows on a larger model (a 7B that ran elsewhere)" in page
    # 3 of 4 kept on the small model with none of them a copy, 2 of 4 on the 7B, and one of those two is the
    # quote word for word. The small model's copy count is printed beside its kept count so the pair reads together.
    assert "| fresh set (4 rows) | 3/4 | 0 | 2/4 | 1 |" in page
    assert "not claimed semantically correct" in page
    # a quote longer than the 90-token limit comes back cut short, and a cut-short extract is not a copy
    assert "cut short" in page
