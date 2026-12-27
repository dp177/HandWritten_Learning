"""The shipped repair prompt on the sixteen withheld rows (D117)."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "runs" / "shipped-repair.jsonl"
SUMMARY = ROOT / "runs" / "shipped-repair-summary.json"


def test_the_shipped_repair_keeps_every_row_by_falling_back_to_the_quote():
    """0 model repairs, 16 quote fallbacks, 0 withheld. The kept count is perfect and the copied share rises by
    exactly the number of withheld rows, which is why "kept 40/40" is not a better product result than "kept 31/40
    with nine withheld". If a later change makes the shipped prompt produce rewrites, this test fails and D117
    needs rewriting with the new number."""
    summary = json.loads(SUMMARY.read_text())
    assert summary["frozen"]["n_withheld"] == 9 and summary["fresh2"]["n_withheld"] == 7
    for kind in ("frozen", "fresh2"):
        assert summary[kind]["repaired_by_model"] == 0
        assert summary[kind]["still_withheld"] == 0
        assert summary[kind]["repaired_by_quote"] == summary[kind]["n_withheld"]
    rows = [json.loads(line) for line in RUN.read_text().splitlines() if line.strip()]
    assert len(rows) == 16 and all(row["method"] == "quote" for row in rows)


def test_the_chat_template_does_not_rescue_the_shipped_prompt():
    """D118: with Qwen2.5's ChatML template the shipped prompt still repairs 2 of 16 by the model, and both of
    those are the model echoing code text rather than editing a line. If this moves, D118 has to be rewritten."""
    summary = json.loads((ROOT / "runs" / "shipped-repair-chatml-oldprompt-summary.json").read_text())
    assert summary["frozen"]["repaired_by_model"] == 2
    assert summary["fresh2"]["repaired_by_model"] == 0
    assert summary["frozen"]["repaired_by_quote"] == 7 and summary["fresh2"]["repaired_by_quote"] == 7
    assert summary["frozen"]["still_withheld"] == 0 and summary["fresh2"]["still_withheld"] == 0


def test_the_new_repair_prompt_produces_written_lines_not_copies():
    """D119: 5 of 9 and 7 of 7 repaired by the model, 4 quote fallbacks in total, against 2 and 0 with the old
    prompt. The kept count does not move because the fallback always rescues the row; the copied share does."""
    summary = json.loads((ROOT / "runs" / "shipped-repair-chatml-summary.json").read_text())
    assert summary["frozen"]["repaired_by_model"] == 5 and summary["frozen"]["repaired_by_quote"] == 4
    assert summary["fresh2"]["repaired_by_model"] == 7 and summary["fresh2"]["repaired_by_quote"] == 0
    assert summary["frozen"]["still_withheld"] == 0 and summary["fresh2"]["still_withheld"] == 0
