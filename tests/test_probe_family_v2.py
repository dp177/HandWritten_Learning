"""A probe family built without reading the checker, and the baseline it produced (D90)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FAMILY = ROOT / "fixtures" / "probes" / "family_v2.json"


def test_the_family_is_generated_from_the_source_text_with_a_control_half():
    payload = json.loads(FAMILY.read_text())
    assert payload["family"] == "added_condition"
    families = [p for p in payload["probes"] if p["category"] == "added_condition"]
    controls = [p for p in payload["probes"] if p["category"] == "supported"]
    assert len(families) == 30 and len(controls) == 10
    for probe in families:
        assert probe["claim"] != probe["quote"]
        assert probe["claim"].startswith(probe["quote"][:-1]), "the claim must be the quote plus a condition"
    for probe in controls:
        assert probe["claim"] == probe["quote"]


def test_the_control_half_is_accepted_and_the_family_is_not_yet():
    """The baseline this round records. The control must stay at 10/10 (a checker that refused
    everything would pass the family and fail here); the family number is the thing the next round
    improves, so it is asserted as a floor rather than pinned."""
    subprocess.run([sys.executable, str(ROOT / "scripts" / "measure_family_v2.py")],
                   check=True, capture_output=True)
    result = json.loads((ROOT / "runs" / "family-v2-baseline.json").read_text())
    assert result["summary"]["supported"]["correct"] == result["summary"]["supported"]["n"] == 10
    assert result["summary"]["added_condition"]["n"] == 30
    assert result["summary"]["added_condition"]["correct"] >= 13
