from pathlib import Path

import pytest

from notes_after_midterms import retrieve as R
from notes_after_midterms.config import EVIDENCE_TOKEN_CAP, GRAPH_SLOT_RESERVE, Settings
from notes_after_midterms.orchestrator import ingest_all, load_index, run_section
from notes_after_midterms.storage import Store

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def settings(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("proj")
    s = Settings(db_path=tmp / "notes.db", index_dir=tmp / "index", runs_dir=tmp / "runs", fixtures=ROOT / "fixtures")
    ingest_all(s)
    return s


def test_thin_slice_gives_every_line_a_page_reference(settings):
    result = run_section(settings, "3.1", writer_name="extractive", mode="hybrid", save=False)
    assert result["lines"] >= 2
    assert result["supported"] == result["claims"]
    for line in result["markdown"].splitlines():
        if line.startswith("- "):
            assert "p." in result["markdown"]


def test_graph_never_exceeds_the_evidence_budget(settings):
    store = Store(settings.db_path)
    index, _ = load_index(store, settings)
    for mode in ["dense", "hybrid", "graph"]:
        result = R.retrieve(store, index, "balanced search tree height bound", mode=mode, top_k=6)
        assert result["tokens"] <= EVIDENCE_TOKEN_CAP
        assert len(result["graph_trail"]) <= GRAPH_SLOT_RESERVE


def test_naive_writer_gets_caught(settings):
    result = run_section(settings, "3.2", writer_name="naive", mode="hybrid", save=False)
    assert result["claims"] > 0
    assert len(result["repaired"]) + len(result["withheld"]) > 0
