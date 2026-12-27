"""The heavy-rewrite paraphrase family: structure changes, meaning does not (D113)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FAMILY = ROOT / "fixtures" / "probes" / "family_paraphrase_heavy.json"
RUN = ROOT / "runs" / "family-paraphrase-heavy-baseline.json"

sys.path.insert(0, str(ROOT / "src"))

from notes_after_midterms.agents.verifier import verify_claim  # noqa: E402
from notes_after_midterms.models import Claim, PageSpan  # noqa: E402


def test_the_generator_is_deterministic():
    before = json.loads(FAMILY.read_text())["hash"]
    subprocess.run([sys.executable, str(ROOT / "scripts" / "make_paraphrase_heavy.py")],
                   check=True, capture_output=True, text=True)
    payload = json.loads(FAMILY.read_text())
    assert payload["hash"] == before == "ffe523e6aebf"
    assert len(payload["probes"]) == 21
    assert all(probe["expected"] == "supported" for probe in payload["probes"])


def test_every_structural_rewrite_is_accepted():
    """21 of 21. Together with the light set (23/24) this is the finding D113 records: the checker's failures are
    not about how far the wording moves, they are about whether the relation between the words changed. If a later
    rule starts refusing rewrites, this test fails and the claim in README and RESULTS.md has to be rewritten."""
    payload = json.loads(FAMILY.read_text())
    refused = []
    for probe in payload["probes"]:
        span = PageSpan("span-heavy", "doc-heavy", 0, 1, None, "s", ["heavy"], 0,
                        len(probe["quote"]), probe["quote"], 10)
        verdict = verify_claim(Claim("c", "b", probe["claim"], "span-heavy", probe["quote"]),
                               span, {"span-heavy"})
        if verdict.verdict != "supported":
            refused.append((probe["probe_id"], probe["transformation"]))
    assert refused == []


def test_the_run_file_matches_the_recomputed_number():
    stored = json.loads(RUN.read_text())
    assert stored["hash"] == "ffe523e6aebf"
    assert stored["overall"]["accepted"] == 21 and stored["overall"]["n"] == 21
