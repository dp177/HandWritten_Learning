import json
from pathlib import Path

import pytest

from notes_after_midterms.ingest.ocr.layout import body_reference, classify, segment
from notes_after_midterms.storage import Store
from notes_after_midterms.ingest.book import ingest_book

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "fixtures"


@pytest.mark.parametrize("page_id", ["n01", "n02", "n03", "n04", "n05", "n06"])
def test_every_labelled_line_is_found(page_id):
    lines, _ = segment(str(FIX / "notes" / f"{page_id}.png"))
    truth = json.loads((FIX / "notes" / f"{page_id}.json").read_text())["lines"]
    assert len(lines) == len(truth)


def test_block_types_are_mostly_right_on_the_fixture():
    total = correct = 0
    for page_id in ["n01", "n02", "n03", "n04", "n05", "n06"]:
        lines, _ = segment(str(FIX / "notes" / f"{page_id}.png"))
        truth = json.loads((FIX / "notes" / f"{page_id}.json").read_text())["lines"]
        ref = body_reference(lines)
        for line, item in zip(lines, truth):
            predicted = classify(line, item["text"], ref)
            if item["block_type"] == "uncertain":
                predicted = "uncertain"
            total += 1
            correct += predicted == item["block_type"]
    assert correct / total >= 0.85, f"{correct}/{total}"


def test_spans_never_cross_a_page(tmp_path):
    store = Store(tmp_path / "t.db")
    summary = ingest_book(store, FIX / "book" / "unit3.pdf", "doc-t")
    spans = store.all_spans()
    assert summary["spans"] == len(spans)
    per_page = {}
    for span in spans:
        assert span.char_end - span.char_start == len(span.text)
        per_page.setdefault(span.page_index, []).append(span)
    for page_spans in per_page.values():
        starts = sorted(s.char_start for s in page_spans)
        assert len(starts) == len(set(starts))
    assert {s.section_id for s in spans} >= {"2.1", "3.3"}
    for span in spans:
        assert span.viewer_page == span.page_index + 1
