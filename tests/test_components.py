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
