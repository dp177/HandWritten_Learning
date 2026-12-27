"""A marker-token recogniser: nearest template over the margin crop.

The layout rules cannot tell a written marker from a bullet, because a written marker
is a short word drawn in the same hand as the text (D66). The information that
separates them is the token itself, which the pipeline never reads. This module reads
it by comparison instead of by character recognition: a crop of the margin ink is
compared against a small table of templates, each labelled with the token it shows.

Templates are data. `scripts/build_marker_templates.py` writes them from one page set,
so any other set can be scored against templates it did not contribute to.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

GRID = 12
DEFAULT_TEMPLATES = Path(__file__).with_name("marker_templates.json")

# What a token means for block typing. A recogniser names the token; this table is
# the only place that decides which block type a token implies.
TOKEN_TYPES = {
    "dot": "bullet", "o": "bullet", "x": "bullet", "dash": "bullet",
    "1)": "numbered", "(a)": "numbered",
    "ex)": "example", "eg": "example", "e.g.": "example", "=>": "example",
}


def normalise(crop) -> np.ndarray:
    """Resample a boolean crop onto a fixed grid of ink occupancy."""
    if crop is None or getattr(crop, "size", 0) == 0:
        return np.zeros((GRID, GRID), dtype=float)
    rows, cols = crop.shape
    row_idx = ((np.arange(GRID) + 0.5) * rows / GRID).astype(int).clip(0, rows - 1)
    col_idx = ((np.arange(GRID) + 0.5) * cols / GRID).astype(int).clip(0, cols - 1)
    return crop[np.ix_(row_idx, col_idx)].astype(float)


class MarkerTemplates:
    """A table of labelled token templates, matched by absolute difference."""

    def __init__(self, entries: list[tuple[str, np.ndarray]]):
        self.entries = entries

    def __len__(self) -> int:
        return len(self.entries)

    @classmethod
    def load(cls, path: Path | str = DEFAULT_TEMPLATES) -> "MarkerTemplates":
        payload = json.loads(Path(path).read_text())
        return cls([(item["token"], np.array(item["grid"], dtype=float)) for item in payload["templates"]])

    def match(self, crop) -> tuple[str | None, float]:
        """The nearest template's token and its distance, or (None, inf)."""
        if not self.entries or crop is None:
            return None, float("inf")
        grid = normalise(crop)
        best_token, best_distance = None, float("inf")
        for token, template in self.entries:
            distance = float(np.abs(template - grid).sum())
            if distance < best_distance:
                best_token, best_distance = token, distance
        return best_token, best_distance

    def block_type(self, crop, max_distance: float = 26.0) -> str | None:
        """The block type the crop implies, or None when no template is close.

        A None answer is not a failure: it means the caller should fall back to the
        geometric rules, which is what makes the recogniser safe to add.
        """
        token, distance = self.match(crop)
        if token is None or distance > max_distance:
            return None
        return TOKEN_TYPES.get(token)
