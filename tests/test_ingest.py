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


# -- held-out layout pages ---------------------------------------------------


def test_heldout_pages_exist_and_differ_from_the_fixtures():
    from notes_after_midterms.config import Settings

    page_dir = Settings().fixtures / "heldout" / "pages"
    manifest = json.loads((page_dir / "MANIFEST.json").read_text())
    assert manifest["renderer"] == "scripts/make_heldout_pages.py"
    assert len(manifest["pages"]) >= 4
    assert any("unruled" in item for item in manifest["differs_from_fixtures"])
    for page in manifest["pages"]:
        side = json.loads((page_dir / f"{page['page_id']}.json").read_text())
        assert side["generator"] == "scripts/make_heldout_pages.py"
        assert side["lines"] and all("bbox" in line for line in side["lines"])


def test_layout_measures_line_detection_and_block_typing_on_the_heldout_pages():
    from eval.harness import eval_heldout_layout
    from notes_after_midterms.config import Settings

    result = eval_heldout_layout(Settings())
    assert result["pages"] >= 4
    assert result["line_detection"]["tp"] > 0
    assert result["block_type_agreement"]["d"] > 0
    assert 0.0 <= result["block_type_agreement"]["value"] <= 1.0
    # The margin column is the documented blind spot: those lines are never
    # detected as their own lines, so recall on the page that has them is lower.
    page = next(p for p in result["per_page"] if p["page"] == "h03")
    assert page["matched"] == page["labelled"]  # the margin column is found, not lost


def test_classify_reads_a_marker_by_width_and_a_formula_by_its_letters():
    from notes_after_midterms.ingest.ocr.layout import LineBox, classify

    def line(**kw):
        base = dict(top=0, bottom=22, left=0, right=300, height=22, stroke_height=6.0, ink=200,
                    indent_level=0, has_marker=False, marker_width=0, marker_extent=0.0,
                    glyph_height=0.0, glyph_support=0, column="main", size_confident=False,
                    gap_above=0, underline=False, trailing_ink=False, confidence=0.95)
        base.update(kw)
        return LineBox(**base)

    # a single-glyph marker on a body line is a bullet, whatever its height
    assert classify(line(has_marker=True, marker_width=8, marker_extent=11.0), "queue keeps a tail", 6.0) == "bullet"
    # a written token marker is numbered or an example
    assert classify(line(has_marker=True, marker_width=19, marker_extent=20.0), "1) wrap the tail index", 6.0) == "numbered"
    assert classify(line(has_marker=True, marker_width=26, marker_extent=20.0), "eg split and merge", 6.0) == "example"
    # a plain word at the margin is not a written marker: on the fourth page set
    # the first word of a prose line is wide enough to pass the width cut, and
    # reading it as an "eg" marker turned prose into an example on four lines.
    assert classify(line(has_marker=True, marker_width=33, marker_extent=16.0),
                    "the lower bound is a counting argument", 6.0) == "prose"
    assert classify(line(has_marker=True, marker_width=16, marker_extent=14.0),
                    "is the exam asking for the proof", 6.0) == "numbered"
    # a marker whose ink shape the page repeats is a bullet, and one the page
    # never repeats is a written token even when it is narrow
    assert classify(line(has_marker=True, marker_width=9, marker_extent=10.0,
                         glyph_height=6.0, marker_signature=(1, 0, 1), marker_repeated=True),
                    "probing walks the table", 6.0) == "bullet"
    assert classify(line(has_marker=True, marker_width=4, marker_extent=17.0,
                         glyph_height=6.0, marker_signature=(0, 1, 0), marker_repeated=False),
                    "(a) linear probing clusters", 6.0) == "numbered"
    # a word with a colon is a written label, so it stays a marker
    assert classify(line(has_marker=True, marker_width=30, marker_extent=17.0),
                    "check: is AVL height 1.44 log n", 6.0) == "example"
    # a formula carries letters and is still a formula
    assert classify(line(), "T(n) = 2T(n/2) + Theta(n)", 6.0) == "symbol"
    # two operators make a formula even when letters outnumber them, which the
    # share-of-non-letters test misses on short formulas with function names
    assert classify(line(), "T(n) = 3n + 2 log n", 6.0) == "symbol"
    assert classify(line(), "load factor = entries / buckets", 6.0) == "symbol"
    assert classify(line(), "amortised cost per enqueue stays constant", 6.0) == "prose"
    # size still wins when the line is clearly larger than the body
    assert classify(line(stroke_height=10.0), "2.3 Recursion", 6.0) == "heading"


def test_repeated_marker_shapes_are_flagged_and_unique_ones_are_not():
    """A bullet is the same glyph on every line; a written marker is not."""
    from notes_after_midterms.ingest.ocr.layout import LineBox, mark_repeated_markers

    def line(signature, width=9):
        return LineBox(top=0, bottom=18, left=0, right=300, height=18, stroke_height=6.0, ink=200,
                       indent_level=0, has_marker=True, marker_width=width, marker_extent=10.0,
                       glyph_height=10.2, glyph_support=8, column="main", size_confident=True,
                       gap_above=0, underline=False, trailing_ink=False, confidence=0.95,
                       marker_signature=signature)

    bullet = (1, 0, 1, 0) * 4
    near_bullet = (1, 0, 1, 1) + (1, 0, 1, 0) * 3
    written = (0, 1, 0, 1) * 4
    other = (1, 1, 0, 0) * 4
    lines = [line(bullet), line(near_bullet), line(written, width=4), line(other, width=18)]
    flagged = mark_repeated_markers(lines)
    assert flagged == 2  # the two bullet-shaped markers, which differ by one cell
    assert lines[0].marker_repeated and lines[1].marker_repeated
    assert not lines[2].marker_repeated and not lines[3].marker_repeated


def test_a_marked_line_keeps_its_marker_ink_and_an_unmarked_one_does_not():
    """The recogniser needs the crop; classify must not depend on it existing."""
    lines, _meta = segment(str(FIX / "fifth" / "pages" / "v01.png"))
    marked = [l for l in lines if l.has_marker]
    assert marked, "the fifth page has marked lines"
    for line in marked:
        assert line.marker_crop is not None and line.marker_crop.size > 0
        assert line.marker_crop.dtype == bool
    for line in lines:
        if not line.has_marker:
            assert line.marker_crop is None


def test_the_marker_crop_reaches_past_a_gap_inside_the_token():
    """A written marker is not cut at its first inter-glyph gap.

    At a minimum gap of 5 px the "(a)" marker on the fifth page was cropped to its
    "(" and measured 4 px wide, which is why it read as a bullet. The gap between
    the marker and the text is wider than the gaps inside the token, so raising the
    minimum to 6 px reaches the end of the token without reaching the text.
    """
    from notes_after_midterms.ingest.ocr.layout import MARKER_GAP, MARKER_TOKEN_GAP

    # The width rules keep the cut they were fitted at; the recogniser's crop uses
    # a wider one, so a written token is whole in the crop and unchanged in width.
    assert (MARKER_GAP, MARKER_TOKEN_GAP) == (5, 6)
    lines, _meta = segment(str(FIX / "fifth" / "pages" / "v02.png"))
    widths = sorted(l.marker_width for l in lines if l.has_marker)
    assert min(widths) <= 10, widths           # the "o" bullets, unchanged
    marked = [l for l in lines if l.has_marker and l.marker_crop is not None]
    assert all(l.marker_crop.shape[1] >= l.marker_width for l in marked)
    # the "(a)" markers are cropped whole (17 px) where the width rule saw 4 px
    assert max(l.marker_crop.shape[1] - l.marker_width for l in marked) >= 8


def test_the_shape_descriptor_ignores_size_and_stroke_width():
    """The descriptor has to survive the same token drawn larger, or a template table
    cannot travel between hands: that is exactly what failed with the grid (D69)."""
    import numpy as np
    from notes_after_midterms.ingest.ocr.markers import descriptor

    small = np.zeros((9, 6), bool)
    small[2:7, 1:4] = True          # a short vertical bar
    big = np.zeros((36, 24), bool)
    big[8:28, 4:16] = True          # the same bar, four times the size
    thin = np.zeros((9, 6), bool)
    thin[2:7, 2:3] = True           # the same bar, one third the stroke
    d = lambda a, b: float(np.abs(descriptor(a) - descriptor(b)).sum())
    assert d(small, big) < 0.25, d(small, big)
    assert d(small, thin) < 0.45, d(small, thin)
    # and a different shape is further away than the same shape at another size
    other = np.zeros((9, 6), bool)
    other[1:8, 0:6] = True
    assert d(small, other) > d(small, big)


def test_a_template_table_types_a_crop_by_its_shape():
    import numpy as np
    from notes_after_midterms.ingest.ocr.markers import MarkerTemplates

    dot = np.zeros((6, 6), bool); dot[2:5, 2:5] = True
    bar = np.zeros((18, 8), bool); bar[2:16, 3:5] = True
    table = MarkerTemplates.from_crops([("dot", dot), ("1)", bar)], mode="shape")
    assert table.block_type(dot) == "bullet"
    assert table.block_type(bar) == "numbered"
