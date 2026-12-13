"""Layout analysis on the page image: deskew, line segmentation, marker and
indentation detection, and the block type that geometry alone can support.

This is the part of ingestion that genuinely reads pixels, and it is measured
directly by the harness (line detection and block-type agreement). No recogniser
is involved here.

Three signals do the work:
  * stroke height - the median number of ink rows in a non-empty column of the
    line. It tracks the font size far better than the bounding box, because a
    box grows with ascenders and descenders whether or not the text is larger.
  * the first real gap - the first column gap wide enough to separate a marker
    from the text that follows it.
  * marker extent - a dash or dot is short vertically; a numbered or "ex)" style
    marker is full height. That separates a bullet from a word that merely
    starts the line.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from PIL import Image

INDENT_UNIT = 30.0
MARKER_MAX_OFFSET = 42      # a marker must end within this many px of the line start
MARKER_MAX_WIDTH = 42
HEADING_RATIO = 1.50
SUBHEADING_RATIO = 1.15
TRAILING_GAP = 26
SYMBOL_MARKER_WIDTH = 14    # a marker narrower than this is one glyph, not a written token


@dataclass
class LineBox:
    top: int
    bottom: int
    left: int
    right: int
    height: int
    stroke_height: float
    ink: int
    indent_level: int
    has_marker: bool
    marker_width: int
    marker_extent: float
    underline: bool
    trailing_ink: bool
    confidence: float
    flags: list[str] = field(default_factory=list)

    @property
    def bbox(self) -> list[int]:
        return [self.left, self.top, self.right, self.bottom]


def _otsu(gray: np.ndarray) -> int:
    hist, _ = np.histogram(gray, bins=256, range=(0, 256))
    total = gray.size
    sum_all = float((np.arange(256) * hist).sum())
    sum_b = 0.0
    w_b = 0.0
    best_t, best_var = 128, -1.0
    for t in range(256):
        w_b += hist[t]
        if w_b == 0:
            continue
        w_f = total - w_b
        if w_f == 0:
            break
        sum_b += t * hist[t]
        m_b = sum_b / w_b
        m_f = (sum_all - sum_b) / w_f
        var = w_b * w_f * (m_b - m_f) ** 2
        if var > best_var:
            best_var, best_t = var, t
    return best_t


def _deskew(mask: np.ndarray) -> tuple[np.ndarray, float]:
    if not mask.any():
        return mask, 0.0
    img = Image.fromarray((mask * 255).astype(np.uint8))
    best_angle, best_score, best = 0.0, -1.0, mask
    for angle in [a / 2.0 for a in range(-12, 13)]:
        rot = np.asarray(img.rotate(angle, resample=Image.BILINEAR, fillcolor=0)) > 96
        rows = rot.sum(axis=1).astype(np.float64)
        score = float(np.var(np.diff(rows)))
        if score > best_score:
            best_score, best_angle, best = score, angle, rot
    return best, best_angle


def _bands(profile: np.ndarray, threshold: float, max_gap: int = 2) -> list[tuple[int, int]]:
    rows = np.where(profile > threshold)[0]
    if rows.size == 0:
        return []
    out: list[tuple[int, int]] = []
    start = prev = int(rows[0])
    for r in rows[1:]:
        r = int(r)
        if r - prev <= max_gap:
            prev = r
        else:
            out.append((start, prev))
            start = prev = r
    out.append((start, prev))
    return out


def _longest_continuous_run(row: np.ndarray) -> int:
    best = cur = 0
    for v in row:
        cur = cur + 1 if v else 0
        best = max(best, cur)
    return best


def _first_gap(col_counts: np.ndarray, min_gap: int = 5) -> tuple[int, int] | None:
    """Return (gap_start, gap_width) for the first ink gap of at least min_gap."""
    cols = np.where(col_counts > 0)[0]
    if cols.size < 2:
        return None
    start = int(cols[0])
    run_end = start
    for c in cols[1:]:
        c = int(c)
        if c - run_end >= min_gap:
            return run_end + 1, c - run_end - 1
        run_end = c
    return None


def segment(image_path: str) -> tuple[list[LineBox], dict]:
    gray = np.asarray(Image.open(image_path).convert("L"), dtype=np.uint8)
    height, width = gray.shape
    thresh = _otsu(gray)
    mask = gray < max(90, min(thresh - 8, 200))
    mask, angle = _deskew(mask)

    row_profile = mask.sum(axis=1)
    bands = [b for b in _bands(row_profile, max(3.0, 0.004 * width)) if b[1] - b[0] >= 6]

    raw: list[dict] = []
    for top, bottom in bands:
        band = mask[top : bottom + 1, :]
        col_counts = band.sum(axis=0)
        ink_cols = np.where(col_counts > 0)[0]
        if ink_cols.size == 0:
            continue
        stroke = float(np.median(col_counts[col_counts > 0]))
        gap = _first_gap(col_counts)
        marker_width = 0
        marker_extent = 0.0
        has_marker = False
        text_start = int(ink_cols[0])
        if gap is not None:
            gap_start, gap_w = gap
            offset = gap_start - int(ink_cols[0])
            if offset <= MARKER_MAX_OFFSET:
                seg = band[:, int(ink_cols[0]) : gap_start]
                rows_with_ink = np.where(seg.sum(axis=1) > 0)[0]
                extent = float(rows_with_ink[-1] - rows_with_ink[0] + 1) if rows_with_ink.size else 0.0
                if offset <= MARKER_MAX_WIDTH and extent > 0:
                    has_marker = True
                    marker_width = offset
                    marker_extent = extent
                    text_start = gap_start + gap_w + 1
        # A long thin horizontal run inside the band is an underline, which is how
        # a heading is marked in the notes. It is a convention, so it only fires
        # when the writer actually underlines.
        width_of_line = max(1, int(ink_cols[-1]) - int(ink_cols[0]))
        longest = max(_longest_continuous_run(row) for row in band.astype(bool))
        underline = bool(longest >= 0.70 * width_of_line)
        trailing = False
        after = np.where(col_counts[text_start:] > 0)[0]
        if after.size:
            body_right = text_start + int(after[-1])
            gaps_after = _first_gap(col_counts[text_start:], min_gap=TRAILING_GAP)
            if gaps_after is not None:
                g_start = text_start + gaps_after[0]
                if body_right - g_start > 12:  # ink continues well past the gap
                    trailing = True
        raw.append(
            {
                "top": top, "bottom": bottom, "left": int(ink_cols[0]), "right": int(ink_cols[-1]),
                "height": bottom - top, "stroke": stroke, "ink": int(band.sum()),
                "has_marker": has_marker, "marker_width": marker_width, "marker_extent": marker_extent,
                "text_start": text_start, "trailing": trailing, "underline": underline,
            }
        )

    if not raw:
        return [], {"angle": angle, "threshold": int(thresh), "lines": 0, "width": width, "height": height}

    base_text = float(np.percentile([r["text_start"] for r in raw], 5))
    lines: list[LineBox] = []
    for r in raw:
        indent = int(max(0, min(3, round((r["text_start"] - base_text) / INDENT_UNIT))))
        confidence = 0.95
        flags: list[str] = []
        if r["trailing"]:
            confidence -= 0.25
            flags.append("trailing_ink")
        if r["ink"] < 25:
            confidence -= 0.2
            flags.append("sparse_ink")
        lines.append(
            LineBox(
                top=r["top"], bottom=r["bottom"], left=r["left"], right=r["right"], height=r["height"],
                stroke_height=round(r["stroke"], 2), ink=r["ink"], indent_level=indent,
                has_marker=r["has_marker"], marker_width=r["marker_width"],
                marker_extent=round(r["marker_extent"], 2),
                underline=r["underline"], trailing_ink=r["trailing"],
                confidence=max(0.05, round(confidence, 2)), flags=flags,
            )
        )
    meta = {"angle": angle, "threshold": int(thresh), "lines": len(lines), "width": width, "height": height}
    return lines, meta


def classify(line: LineBox, text: str, body_stroke: float) -> str:
    """Block type from geometry first, then from the characters inside.

    Order of evidence, strongest first:

    1. A marker shorter than the line's stroke height is a dash or a dot, so the
       line is a bullet. This is the most reliable signal on the page.
    2. Size relative to the body text measured on the same page. A line set
       larger than the body is a heading or a subheading, whatever ink happens
       to sit to its left: written markers like "1." or "ex)" belong to body
       lines, so a large line with a marker-sized blob is a heading whose first
       word was mistaken for a marker.
    3. A full-height marker on a body-size line is a written token: "ex)" style
       for an example, "1." style for a numbered step.
    4. Otherwise prose, or a symbol line when there are no letters at all.

    Uncertainty is not decided here: a recogniser that cannot read a mark reports
    it, and that report wins.
    """
    if line.has_marker and (
        line.marker_width <= SYMBOL_MARKER_WIDTH
        or line.marker_extent <= 0.55 * max(1.0, float(line.height))
    ):
        return "bullet"
    ratio = line.stroke_height / max(0.1, body_stroke)
    if ratio >= 1.50:
        return "heading"
    if ratio >= 1.15:
        return "subheading"
    if text and _math_share(text) >= 0.5:
        return "symbol"
    if line.has_marker:
        return "example" if line.marker_width >= 20 else "numbered"
    return "prose"


def _math_share(text: str) -> float:
    """How much of a line is operators and digits rather than words.

    A formula can carry letters (T(n) = 2T(n/2)) and still be a formula, so the
    test is the share of non-space characters that are letters, not the presence
    of any letter at all. A prose line sits near 1.0; an equation sits below 0.5.
    """
    packed = [ch for ch in text if not ch.isspace()]
    if not packed:
        return 0.0
    letters = sum(1 for ch in packed if ch.isalpha())
    return 1.0 - letters / len(packed)


def body_reference(lines: list[LineBox]) -> float:
    """Median stroke height of the bullet lines, which are always body text."""
    bullets = [
        l.stroke_height for l in lines
        if l.has_marker and (l.marker_width <= SYMBOL_MARKER_WIDTH
                             or l.marker_extent <= 0.55 * max(1.0, float(l.height)))
    ]
    if bullets:
        return float(np.median(bullets))
    return float(np.median([l.stroke_height for l in lines])) if lines else 1.0
