"""The pre-registered blind family, and what it says the checker cannot do (D110)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FAMILY = ROOT / "fixtures" / "probes" / "family_blind1.json"
RUN = ROOT / "runs" / "family-blind1-baseline.json"

sys.path.insert(0, str(ROOT / "src"))

from notes_after_midterms.agents.verifier import verify_claim  # noqa: E402
from notes_after_midterms.models import Claim, PageSpan  # noqa: E402


def _score() -> dict[str, list[bool]]:
    payload = json.loads(FAMILY.read_text())
    out: dict[str, list[bool]] = {}
    for probe in payload["probes"]:
        span = PageSpan("span-blind", "doc-blind", 0, 1, None, "s", ["blind"], 0,
                        len(probe["quote"]), probe["quote"], 10)
        verdict = verify_claim(Claim("c", "b", probe["claim"], "span-blind", probe["quote"]),
                               span, {"span-blind"})
        accepted = verdict.verdict == "supported"
        correct = accepted if probe["category"] == "supported" else not accepted
        out.setdefault(probe["category"], []).append(correct)
    return out


def test_the_generator_is_deterministic_and_the_set_hash_is_recorded():
    before = json.loads(FAMILY.read_text())["hash"]
    subprocess.run([sys.executable, str(ROOT / "scripts" / "make_blind_family.py")],
                   check=True, capture_output=True, text=True)
    payload = json.loads(FAMILY.read_text())
    assert payload["hash"] == before == "ae8ff93571c2"
    assert payload["seed"] == 20261227 and payload["pairs"] == 20 and len(payload["probes"]) == 40


def test_the_control_half_is_perfect_and_the_transformed_half_is_not():
    """The number that matters. Twenty sentences nobody selected are all accepted (no false refusals on external
    wording), and thirteen of twenty transformed claims are refused. The seven failures are concentrated where
    the review said they would be: antonym 1/4 and entity 1/4, because those rules only fire on the vocabulary
    they were written from. If a later rule closes them, this test fails and D110 gets rewritten with the new
    number rather than the old claim standing on its own."""
    score = _score()
    assert len(score["supported"]) == 20 and all(score["supported"])
    total = sum(len(v) for k, v in score.items() if k != "supported")
    correct = sum(sum(v) for k, v in score.items() if k != "supported")
    assert (correct, total) == (13, 20)
    assert sum(score["antonym"]) == 1 and sum(score["entity"]) == 1
    assert sum(score["number"]) == 4 and sum(score["negation"]) == 4


def test_the_run_file_matches_the_recomputed_number():
    stored = json.loads(RUN.read_text())
    assert stored["hash"] == "ae8ff93571c2"
    total = sum(stats["n"] for stats in stored["summary"].values())
    correct = sum(stats["correct"] for stats in stored["summary"].values())
    assert (correct, total) == (33, 40)
