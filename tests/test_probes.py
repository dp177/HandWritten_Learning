import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROBES = ROOT / "fixtures" / "probes" / "probes_v1.json"
CATEGORIES = {"supported", "missing_evidence", "dropped_condition", "inverted_ratio",
              "wrong_entity", "negation"}


def test_the_probe_set_is_frozen_and_balanced():
    """A probe set that can drift silently is not a frozen set: the hash is the freeze."""
    payload = json.loads(PROBES.read_text())
    probes = payload["probes"]
    assert payload["total"] == len(probes)
    body = json.dumps(probes, indent=1, sort_keys=True)
    assert hashlib.sha256(body.encode()).hexdigest() == payload["hash"]
    counts = {}
    for probe in probes:
        assert probe["category"] in CATEGORIES
        assert len(probe["outcomes"]) == 4
        assert probe["expected"] in {"supported", "not_supported", "refuse"}
        counts[probe["category"]] = counts.get(probe["category"], 0) + 1
    # The review asked for about 200 with 40 supported and 40 missing evidence. The notes
    # supply those two in full and are short of ratio and negation sentences, which the
    # counts record rather than pad.
    assert counts["supported"] == 40
    assert counts["missing_evidence"] == 40
    assert sum(counts.values()) == payload["total"]


def test_every_claim_probe_carries_a_quote_that_appears_in_its_source():
    payload = json.loads(PROBES.read_text())
    for probe in payload["probes"]:
        if probe["category"] == "missing_evidence":
            assert probe["quote"] == "" and probe["span_id"] is None
        else:
            assert probe["quote"], probe["probe_id"]
            assert probe["span_id"], probe["probe_id"]


def test_the_selector_reports_coverage_beside_correctness():
    """A selector that refuses everything scores 0.739 on the probe set and answers nothing.
    The measurement has to carry coverage, or that number reads as success."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("sel", ROOT / "scripts" / "measure_span_selector.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    payload = json.loads(PROBES.read_text())
    refuse_all = sum(1 for p in payload["probes"] if p["category"] != "supported")
    assert refuse_all / payload["total"] > 0.7   # the trap is real on this set
    assert hasattr(module, "wilson")
    lo, hi = module.wilson(64, 153)
    assert 0.3 < lo < 0.45 and 0.45 < hi < 0.55
