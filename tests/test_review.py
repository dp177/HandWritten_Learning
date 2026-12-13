"""Tests for the review screen's data: citation, edit and verdict."""
from __future__ import annotations

import pytest

from notes_after_midterms.config import Settings
from notes_after_midterms.orchestrator import ingest_all, run_section
from notes_after_midterms.review import record_review, review_payload
from notes_after_midterms.storage import Store


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("review")
    settings = Settings(db_path=root / "notes.db", index_dir=root / "index", runs_dir=root / "runs")
    ingest_all(settings)
    result = run_section(settings, "3.1")
    store = Store(settings.db_path)
    yield store, result["run_id"]
    store.close()


def test_every_line_carries_its_quote_and_page(run):
    store, run_id = run
    payload = review_payload(store, run_id)
    assert payload["found"]
    assert payload["lines"]
    for line in payload["lines"]:
        assert line["quote"].strip()
        assert line["page"]["viewer_page"] is not None
        assert line["span_id"]
        assert line["review_verdict"] in {"supported", "wrong", "edited"}
    assert payload["counts"]["lines"] == len(payload["lines"])


def test_an_edit_keeps_the_citation_and_records_the_verdict(run):
    store, run_id = run
    first = review_payload(store, run_id)["lines"][0]
    result = record_review(store, run_id, first["claim_id"], "edited", "  a corrected line  ", None)
    assert result["kept_citation"] and result["span_id"] == first["span_id"]
    assert result["quote"] == first["quote"]
    assert result["edited_text"] == "a corrected line"

    after = next(l for l in review_payload(store, run_id)["lines"] if l["claim_id"] == first["claim_id"])
    assert after["effective_text"] == "a corrected line"
    assert after["text"] == first["text"]          # the writer's line is untouched
    assert after["edited"] is True
    assert after["review_verdict"] == "edited"
    assert after["quote"] == first["quote"]
    assert after["page"]["viewer_page"] == first["page"]["viewer_page"]


def test_marking_a_line_wrong_does_not_rewrite_it(run):
    store, run_id = run
    line = review_payload(store, run_id)["lines"][1]
    record_review(store, run_id, line["claim_id"], "wrong", None, "the condition is dropped")
    after = next(l for l in review_payload(store, run_id)["lines"] if l["claim_id"] == line["claim_id"])
    assert after["review_verdict"] == "wrong"
    assert after["review_note"] == "the condition is dropped"
    assert after["effective_text"] == line["text"]
    assert after["reviewed_at"]


def test_unknown_claim_and_unknown_verdict_are_refused(run):
    store, run_id = run
    with pytest.raises(KeyError):
        record_review(store, run_id, "clm-not-real", "supported", None, None)
    line = review_payload(store, run_id)["lines"][0]
    with pytest.raises(ValueError):
        record_review(store, run_id, line["claim_id"], "maybe", None, None)


def test_a_run_with_no_claims_is_reported_as_not_found(run):
    store, _ = run
    payload = review_payload(store, "run-that-does-not-exist")
    assert payload["found"] is False and payload["lines"] == []
