"""The marker shape measurement, on masks whose answer is known.

These are unit tests of the measurement, not of the classification: what the
component rule does to block-type agreement is measured on pages, in the
harness, and that result is negative and recorded in DECISIONS.
"""
from __future__ import annotations

import numpy as np

from notes_after_midterms.ingest.ocr.components import label, looks_like_bullet, marker_shape


def test_a_dot_is_one_component():
    mask = np.zeros((20, 12), dtype=bool)
    mask[8:11, 4:7] = True
    shape = marker_shape(mask)
    assert shape.components == 1
    assert shape.tallest == 3
    assert looks_like_bullet(shape, line_height=20, glyph_height=15)


def test_a_written_token_is_two_components():
    mask = np.zeros((22, 14), dtype=bool)
    mask[2:18, 2:4] = True   # the digit
    mask[18:20, 7:9] = True  # the full stop
    shape = marker_shape(mask)
    assert shape.components == 2
    assert not looks_like_bullet(shape, line_height=22, glyph_height=16)


def test_two_blobs_touching_diagonally_are_one_component():
    mask = np.zeros((10, 10), dtype=bool)
    mask[2:4, 2:4] = True
    mask[4:6, 4:6] = True
    _, count = label(mask)
    assert count == 1


def test_speckle_is_ignored():
    mask = np.zeros((20, 12), dtype=bool)
    mask[8:11, 4:7] = True
    mask[2, 10] = True  # one pixel of paper grain
    assert marker_shape(mask).components == 1


def test_empty_region_has_no_components():
    shape = marker_shape(np.zeros((10, 10), dtype=bool))
    assert shape.components == 0
    assert not looks_like_bullet(shape, line_height=10, glyph_height=10)


def _line(top: int, bottom: int, left: int, right: int):
    from notes_after_midterms.ingest.ocr.layout import LineBox

    return LineBox(
        top=top, bottom=bottom, left=left, right=right, height=bottom - top,
        stroke_height=6.0, ink=100, indent_level=0, has_marker=False, marker_width=0,
        marker_extent=0.0, glyph_height=12.0, glyph_support=5, column="main",
        size_confident=True, gap_above=0, underline=False, trailing_ink=False, confidence=0.95,
    )


def test_a_page_number_at_the_top_is_dropped():
    from notes_after_midterms.ingest.ocr.layout import drop_page_edge_lines

    lines = [
        _line(42, 51, 878, 936),      # "page 23", small, narrow, standing off the text
        _line(132, 165, 68, 453),
        _line(187, 208, 69, 667),
        _line(216, 237, 67, 685),
    ]
    kept, dropped = drop_page_edge_lines(lines, page_width=1000)
    assert dropped == 1
    assert [l.top for l in kept] == [132, 187, 216]


def test_a_short_heading_at_the_top_is_kept():
    from notes_after_midterms.ingest.ocr.layout import drop_page_edge_lines

    lines = [
        _line(120, 155, 68, 460),     # a heading: wide enough to be a line of notes
        _line(240, 262, 69, 667),
        _line(270, 292, 67, 685),
    ]
    kept, dropped = drop_page_edge_lines(lines, page_width=1000)
    assert dropped == 0
    assert len(kept) == 3


def test_a_tight_first_line_is_kept():
    from notes_after_midterms.ingest.ocr.layout import drop_page_edge_lines

    lines = [
        _line(150, 170, 70, 180),     # short and small, but hard against the next line
        _line(180, 200, 69, 667),
        _line(210, 230, 67, 685),
    ]
    kept, dropped = drop_page_edge_lines(lines, page_width=1000)
    assert dropped == 0
    assert len(kept) == 3
