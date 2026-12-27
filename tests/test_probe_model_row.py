"""The model row: a fixture from a separate run, scored beside the rules, never merged with them."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "fixtures" / "probes" / "model_verdicts.json"


def test_the_model_row_is_a_complete_answer_over_the_same_probes():
    payload = json.loads(FIXTURE.read_text())
    assert payload["n"] == 106
    assert payload["missing"] == [] and payload["rejected_rows"] == []
    assert payload["probe_hash"] == json.loads((ROOT / "fixtures" / "probes" / "probes_v1.json").read_text())["hash"]
    assert payload["model"], "a row without its model name cannot be compared with anything"


def test_the_rule_beats_the_model_on_entity_swaps_and_the_model_beats_it_on_one_category():
    """The decision this row supports: a 1.5B model is not a better checker, and the one category it
    wins is a single case. If a later model reverses this, the numbers move and this test says so."""
    model = json.loads(FIXTURE.read_text())["per_category"]
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "measure_probes.py")],
                         check=True, capture_output=True, text=True)
    baseline = json.loads((ROOT / "runs" / "probes-baseline.json").read_text())
    rule = baseline["summary"]
    assert rule["wrong_entity"]["correct"] > model["wrong_entity"]["correct"]
    assert rule["dropped_condition"]["correct"] > model["dropped_condition"]["correct"]
    assert model["inverted_ratio"]["correct"] >= rule["inverted_ratio"]["correct"]
    assert "model row:" in out.stdout and "not the pipeline" in out.stdout
    assert baseline["model_row"]["n"] == 106


def test_the_stored_interval_belongs_to_the_whole_set_not_the_model_row():
    """Round 76: printing the model row reassigned the lo/hi used for the stored interval, so the file
    carried the model's last category (negation, 5/12) as the pipeline's 95% interval for 106/146."""
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    baseline = json.loads((root / "runs" / "probes-baseline.json").read_text())
    lo, hi = baseline["overall"]["interval"]
    correct, total = baseline["overall"]["correct"], baseline["overall"]["n"]
    assert 0.60 < lo < 0.70 and 0.74 < hi < 0.84, (lo, hi, correct, total)
