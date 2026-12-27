"""The pre-registered paraphrase family: the false-refusal half of the ledger (D112)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FAMILY = ROOT / "fixtures" / "probes" / "family_paraphrase1.json"
RUN = ROOT / "runs" / "family-paraphrase1-baseline.json"

sys.path.insert(0, str(ROOT / "src"))

from notes_after_midterms.agents.verifier import verify_claim  # noqa: E402
from notes_after_midterms.models import Claim, PageSpan  # noqa: E402


def test_the_generator_is_deterministic():
    before = json.loads(FAMILY.read_text())["hash"]
    subprocess.run([sys.executable, str(ROOT / "scripts" / "make_paraphrase_family.py")],
                   check=True, capture_output=True, text=True)
    payload = json.loads(FAMILY.read_text())
    assert payload["hash"] == before == "1e1ed7fa5cb1"
    assert len(payload["probes"]) == 24
    assert all(probe["expected"] == "supported" for probe in payload["probes"])


def test_the_false_refusal_rate_is_low_and_the_one_refusal_is_a_reordered_clause():
    """23 of 24 accepted. The refusal is in clause_front, which moves a subordinate clause to the front: the one
    transformation here that changes word order rather than a word. If a later rule moves this number, the
    decision in D112 has to be rewritten rather than left standing."""
    payload = json.loads(FAMILY.read_text())
    accepted = 0
    refused_kinds = []
    for probe in payload["probes"]:
        span = PageSpan("span-para", "doc-para", 0, 1, None, "s", ["para"], 0,
                        len(probe["quote"]), probe["quote"], 10)
        verdict = verify_claim(Claim("c", "b", probe["claim"], "span-para", probe["quote"]),
                               span, {"span-para"})
        if verdict.verdict == "supported":
            accepted += 1
        else:
            refused_kinds.append(probe["transformation"])
    assert accepted == 23
    assert refused_kinds == ["clause_front"]


def test_the_run_file_matches_the_recomputed_number():
    stored = json.loads(RUN.read_text())
    assert stored["hash"] == "1e1ed7fa5cb1"
    assert stored["overall"]["accepted"] == 23 and stored["overall"]["n"] == 24
