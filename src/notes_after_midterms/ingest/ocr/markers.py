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
# Which token each synthetic page generator draws. This is fixture metadata: it is how
# the eval knows the label of a margin crop without reading characters. A real notebook
# would supply the same knowledge from its first labelled pages.
FIXTURE_TOKENS = {
    "heldout/pages": {"bullet": "dot", "numbered": "1)", "example": "ex)"},
    "third/pages": {"bullet": "o", "numbered": "(a)", "example": "=>"},
    "fourth/pages": {"bullet": "x", "numbered": "1)", "example": "eg"},
    "fifth/pages": {"bullet": "o", "numbered": "(a)", "example": "e.g."},
}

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


def descriptor(crop, bins: int = 8) -> np.ndarray:
    """A shape descriptor that ignores how wide the pen is and how big the glyph is.

    The crop is reduced to its ink bounding box, then described by its aspect ratio,
    its ink density, and its horizontal and vertical projection profiles. Those four
    things survive a change of font, size and stroke width, which a fixed occupancy
    grid does not: the same token drawn in another hand lands in different cells but
    keeps the same silhouette and the same mass distribution.
    """
    if crop is None or getattr(crop, "size", 0) == 0 or not crop.any():
        return np.zeros(2 + 2 * bins, dtype=float)
    rows = np.where(crop.any(axis=1))[0]
    cols = np.where(crop.any(axis=0))[0]
    ink = crop[rows[0] : rows[-1] + 1, cols[0] : cols[-1] + 1].astype(float)
    height, width = ink.shape
    aspect = width / max(1.0, float(height))
    density = float(ink.mean())
    vertical = ink.sum(axis=0)  # one value per column
    horizontal = ink.sum(axis=1)  # one value per row
    v_profile = np.interp(np.linspace(0, width - 1, bins), np.arange(width), vertical)
    h_profile = np.interp(np.linspace(0, height - 1, bins), np.arange(height), horizontal)
    v_profile = v_profile / max(1e-6, v_profile.sum())
    h_profile = h_profile / max(1e-6, h_profile.sum())
    return np.concatenate([[aspect, density], v_profile, h_profile])


class MarkerTemplates:
    """A table of labelled token templates, matched by absolute difference."""

    def __init__(self, entries: list[tuple[str, np.ndarray]], mode: str = "grid"):
        self.entries = entries
        self.mode = mode

    def __len__(self) -> int:
        return len(self.entries)

    @classmethod
    def load(cls, path: Path | str = DEFAULT_TEMPLATES) -> "MarkerTemplates":
        payload = json.loads(Path(path).read_text())
        return cls([(item["token"], np.array(item["grid"], dtype=float)) for item in payload["templates"]])

    @classmethod
    def from_crops(cls, labelled: list[tuple[str, object]], mode: str = "grid") -> "MarkerTemplates":
        """Build a table from labelled crops, in either descriptor mode."""
        groups: dict[str, list[np.ndarray]] = {}
        for token, crop in labelled:
            if crop is None:
                continue
            vector = descriptor(crop) if mode == "shape" else normalise(crop).ravel()
            groups.setdefault(token, []).append(vector)
        return cls([(token, np.mean(vectors, axis=0)) for token, vectors in groups.items()], mode=mode)

    def match(self, crop) -> tuple[str | None, float]:
        """The nearest template's token and its distance, or (None, inf)."""
        if not self.entries or crop is None:
            return None, float("inf")
        vector = (descriptor(crop) if self.mode == "shape" else normalise(crop).ravel())
        best_token, best_distance = None, float("inf")
        for token, template in self.entries:
            distance = float(np.abs(template - vector).sum())
            if distance < best_distance:
                best_token, best_distance = token, distance
        return best_token, best_distance

    def block_type(self, crop, max_distance: float | None = None) -> str | None:
        """The block type the crop implies, or None when no template is close.

        A None answer is not a failure: it means the caller should fall back to the
        geometric rules, which is what makes the recogniser safe to add.
        """
        token, distance = self.match(crop)
        if max_distance is None:
            max_distance = 26.0 if self.mode == "grid" else 1.2
        if token is None or distance > max_distance:
            return None
        return TOKEN_TYPES.get(token)
