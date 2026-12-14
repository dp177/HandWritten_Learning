"""Connected-component labelling of the marker region of a line.

Why this exists: the block-type decision turns on one question, whether the ink
to the left of a line is a bullet or a written token like "1." or "ex)". The
first four attempts answered it from the bounding box of that ink, and a box
cannot tell a full stop from a digit: both are short, both are narrow, and a
stray speck of paper grain stretches the box until a bullet looks full height.

A connected component does not have that failure. A bullet is one small round
blob. A written token is two or more blobs, and at least one of them is as tall
as the line's letters. Counting blobs and measuring the tallest one is a
different measurement from measuring their bounding box, which is the point.

No third-party library: a two-pass union-find over the mask is enough for the
few dozen pixels a marker occupies.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class MarkerShape:
    components: int
    tallest: int          # pixel height of the tallest component
    widest: int
    ink: int

    def as_dict(self) -> dict:
        return {"components": self.components, "tallest": self.tallest,
                "widest": self.widest, "ink": self.ink}


def label(mask: np.ndarray) -> tuple[np.ndarray, int]:
    """8-connected labelling of a boolean mask. Returns (labels, count)."""
    mask = np.asarray(mask, dtype=bool)
    height, width = mask.shape
    labels = np.zeros((height, width), dtype=np.int32)
    parent: list[int] = [0]

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    for y in range(height):
        row = mask[y]
        for x in range(width):
            if not row[x]:
                continue
            neighbours = []
            for dy, dx in ((-1, -1), (-1, 0), (-1, 1), (0, -1)):
                ny, nx = y + dy, x + dx
                if 0 <= ny < height and 0 <= nx < width and labels[ny, nx]:
                    neighbours.append(labels[ny, nx])
            if not neighbours:
                parent.append(len(parent))
                labels[y, x] = len(parent) - 1
            else:
                smallest = min(neighbours)
                labels[y, x] = smallest
                for other in neighbours:
                    union(smallest, other)

    count = 0
    remap: dict[int, int] = {}
    for y in range(height):
        for x in range(width):
            if labels[y, x]:
                root = find(labels[y, x])
                if root not in remap:
                    count += 1
                    remap[root] = count
                labels[y, x] = remap[root]
    return labels, count


def marker_shape(region: np.ndarray, min_ink: int = 2) -> MarkerShape:
    """Components, tallest and widest of the ink in a marker region.

    Speckle below ``min_ink`` pixels is ignored, because one stray dot of paper
    grain should not turn a bullet into a written token.
    """
    labels, count = label(region)
    tallest = widest = ink = 0
    kept = 0
    for index in range(1, count + 1):
        ys, xs = np.where(labels == index)
        size = ys.size
        if size < min_ink:
            continue
        kept += 1
        ink += int(size)
        tallest = max(tallest, int(ys.max() - ys.min() + 1))
        widest = max(widest, int(xs.max() - xs.min() + 1))
    return MarkerShape(components=kept, tallest=tallest, widest=widest, ink=ink)


def looks_like_bullet(shape: MarkerShape, line_height: float, glyph_height: float) -> bool:
    """One blob, well short of the line's letters.

    Two blobs is already a written token ("1.", "ex)", "(a)"). One blob as tall
    as the glyphs is a single written character such as "1" or a letter. Only a
    single short blob is a bullet or a dash.
    """
    # Reference is the line box, not the modal glyph height: the bullet glyphs in
    # these sets are letters ("o", "x"), so a bullet's ink is a full x-height tall
    # and only looks short against a box that includes ascenders and descenders.
    reference = max(1.0, float(line_height))
    return shape.components == 1 and shape.tallest <= 0.55 * reference
