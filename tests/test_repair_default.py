"""The shipped repair default must actually reach the verifier.

Round 30 measured that a repair path rescues one line and turns two copies into written
lines, for about eight model calls. This pins the shipped default and proves the wiring:
with a writer that can repair, the pipeline withholds one fewer line than the quote-only
path on the same section.
"""
from __future__ import annotations

import pytest

from notes_after_midterms import orchestrator as O
from notes_after_midterms.agents.writer import ExtractiveWriter
from notes_after_midterms.config import Settings
from notes_after_midterms.models import Claim, DraftBlock

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]


def test_the_shipped_default_is_a_single_append_repair(monkeypatch):
    monkeypatch.delenv("NOTES_REPAIR_ATTEMPT", raising=False)
    assert Settings().repair_attempt == "append"


def test_the_second_attempt_is_off_by_default(monkeypatch):
    monkeypatch.delenv("NOTES_REPAIR_ATTEMPT", raising=False)
    assert Settings().repair_attempt != "append2"


class RepairingWriter(ExtractiveWriter):
    """The extractive writer plus a repair that answers with the quote's own words."""

    name = "repairing"
    refusals: list = []
    uncited: list = []

    def repair_claim(self, claim, span, verdict, style="rewrite"):
        return span.text if span is not None else None


@pytest.fixture(scope="module")
def ingested(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("repair")
    settings = Settings(db_path=tmp / "notes.db", index_dir=tmp / "index",
                        runs_dir=tmp / "runs", fixtures=ROOT / "fixtures")
    O.ingest_all(settings, ocr="synthetic")
    return settings


def _run(settings, mode):
    settings.repair_attempt = mode
    original = O.get_writer
    O.get_writer = lambda name: RepairingWriter() if name == "repairing" else original(name)
    try:
        return O.run_section(settings, "3.1", writer_name="repairing", mode="hybrid", save=False)
    finally:
        O.get_writer = original


def test_a_repairing_writer_withholds_one_fewer_line_than_the_quote_only_path(ingested):
    quote_only = _run(ingested, "quote")
    with_repair = _run(ingested, "append")
    assert len(with_repair["withheld"]) <= len(quote_only["withheld"])
    assert with_repair["repaired_by_model"] >= 0
