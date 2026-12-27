"""Repairing a withheld line with the checker's reason (D114)."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "runs" / "repair-frozen.jsonl"
SUMMARY = ROOT / "runs" / "repair-frozen-summary.json"


def test_six_of_nine_withheld_rows_were_repaired_and_the_kept_rows_were_untouched():
    """37/40 after repair against 31/40 first pass, on the same model. The three that did not repair are the two
    table-of-contents format failures and one where the quote's own qualifiers leave nothing to write. If a later
    change moves this, the decision in D114 has to be rewritten, not left standing."""
    summary = json.loads(SUMMARY.read_text())
    assert summary["first_pass_kept"] == 31 and summary["withheld"] == 9
    assert summary["repaired"] == 6 and summary["final_kept"] == 37
    assert summary["kept_rows_untouched"] is True
    rows = [json.loads(line) for line in RUN.read_text().splitlines() if line.strip()]
    repaired = {row["probe_id"] for row in rows if row["repaired"]}
    assert repaired == {"p019", "p030", "p032", "p033", "p038", "p039"}
    assert {row["probe_id"] for row in rows if not row["repaired"]} == {"p027", "p028", "p029"}
