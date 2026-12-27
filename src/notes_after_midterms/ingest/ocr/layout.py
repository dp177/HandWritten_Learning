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

from .components import looks_like_bullet, marker_shape

INDENT_UNIT = 30.0
MARKER_MAX_OFFSET = 42      # a marker must end within this many px of the line start
MARKER_MAX_WIDTH = 42
HEADING_RATIO = 1.50
SUBHEADING_RATIO = 1.15
TRAILING_GAP = 26
MARKER_GAP = 5          # a marker ends at the first gap at least this wide
# The crop handed to a recogniser is cut at a wider gap than the one the width
# rules use. A written token has gaps inside it ("(a)", "e.g.") that are wider than
# an inter-glyph gap but narrower than the space before the text, so the crop has to
# reach past them; the width rules were fitted at the narrower cut and stay there.
MARKER_TOKEN_GAP = 6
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
    glyph_height: float
    glyph_support: int
    column: str
    size_confident: bool
    gap_above: int
    underline: bool
    trailing_ink: bool
    confidence: float
    # Marker shape, measured as connected components rather than as a bounding
    # box: a bullet is one short blob, a written token is two or more blobs with
    # one of them as tall as the line's letters.
    marker_components: int = 0
    marker_tallest: int = 0
    # The marker's own ink, reduced to a coarse grid, so two markers drawn with the
    # same glyph compare equal and two different glyphs do not. A bullet repeats
    # exactly; a written marker does not.
    marker_signature: tuple = ()
    marker_repeated: bool = False
    # The marker's own ink, kept as a boolean mask, so a recogniser can compare it
    # against a template. It is None when the line has no marker.
    marker_crop: object = None
    # Where the body of the line starts, in page coordinates. A marker's body starts
    # at the page's text column; a line whose first word was taken for a marker has
    # its body one word further right.
    text_start: int = 0
    body_at_column: bool = False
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


def _modal_glyph_height(band: np.ndarray) -> tuple[float, int, bool]:
    """The glyph height most characters in a line agree on, in pixels.

    The band is split into glyph groups wherever a column carries no ink, and each
    group's height is measured from its own top to its own bottom. Most letters are
    x-height, so the most common group height is the line's x-height, which scales
    with the font rather than with which letters happen to be in the line. A few
    tall letters cannot move it, which is what the old median-ink-rows measure got
    wrong: that counted rows of ink, so a line of tall letters read as a heading
    and a word like "cost" read as smaller than the body text around it.

    Returns (height, support, confident). Support is how many glyph groups voted
    for the winner; a line with too few, or with its votes spread wide, is not
    measured and the caller falls back to the stroke height.
    """
    if band.size == 0:
        return 0.0, 0, False
    mask = band.astype(bool)
    ink_columns = mask.sum(axis=0) > 0
    heights: list[int] = []
    start = None
    for x, inked in enumerate(list(ink_columns) + [False]):
        if inked and start is None:
            start = x
        elif not inked and start is not None:
            group = mask[:, start:x]
            rows = np.where(group.any(axis=1))[0]
            if rows.size and (x - start) >= 2:
                heights.append(int(rows[-1] - rows[0] + 1))
            start = None
    if not heights:
        return 0.0, 0, False
    counts: dict[int, int] = {}
    for h in heights:
        counts[h] = counts.get(h, 0) + 1
    winner = max(counts, key=lambda h: (counts[h], -h))
    support = sum(count for h, count in counts.items() if abs(h - winner) <= 1)
    near = [h for h in heights if abs(h - winner) <= 1]
    mean = sum(near) / len(near)
    spread = sum(abs(h - mean) for h in near) / len(near) / max(1.0, mean)
    return round(mean, 2), support, bool(support >= 5 and spread <= 0.2)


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

    regions = _split_columns(mask)
    lines: list[LineBox] = []
    for x0, x1, name in regions:
        region_lines, _ = _region_lines(mask[:, x0:x1], x0, name)
        lines.extend(region_lines)
    lines.sort(key=lambda l: (l.top, l.left))
    lines, dropped_edges = drop_page_edge_lines(lines, width)
    # Page-level signals: which markers repeat, and which lines start their body at
    # the page's text column.
    repeated = mark_repeated_markers(lines)
    at_column = mark_body_column(lines)
    return lines, {
        "angle": angle,
        "threshold": int(thresh),
        "lines": len(lines),
        "dropped_page_edges": dropped_edges,
        "repeated_markers": repeated,
        "body_at_column": at_column,
        "width": width,
        "height": height,
        "columns": [{"name": name, "left": x0, "right": x1} for x0, x1, name in regions],
    }


def drop_page_edge_lines(lines: list[LineBox], page_width: int) -> tuple[list[LineBox], int]:
    """Drop a page number or running head that sits alone at the top or bottom.

    A page number is not a line of notes, and on the fourth page set one of them
    was being reported as a line on every page. It is recognisable without a
    classifier, because three things are true of it at once and of nothing else
    on these pages: it is the first or last line, it is short (under a quarter of
    the page width), and it stands off the text block by more than twice the
    page's own median line gap. A short heading at the top of a page fails the
    width test, and a tight first bullet fails the gap test.

    Set small as well: a page number is set smaller than the notes on the page,
    so its box is under 0.8 of the median line height. That is a fourth condition,
    and all four have to hold before anything is dropped.
    """
    if len(lines) < 3:
        return lines, 0
    gaps = [b.top - a.bottom for a, b in zip(lines, lines[1:]) if b.top - a.bottom > 0]
    if not gaps:
        return lines, 0
    median_gap = float(np.median(gaps))
    heights = [float(l.height) for l in lines]
    median_height = float(np.median(heights))
    kept = list(lines)
    dropped = 0
    for index in (0, -1):
        if len(kept) < 3:
            break
        candidate = kept[index]
        neighbour = kept[1] if index == 0 else kept[-2]
        standoff = (neighbour.top - candidate.bottom) if index == 0 else (candidate.top - neighbour.bottom)
        narrow = (candidate.right - candidate.left) < 0.25 * page_width
        isolated = standoff > 2.0 * max(1.0, median_gap)
        small = candidate.height < 0.8 * max(1.0, median_height)
        if narrow and isolated and small:
            kept.pop(index)
            dropped += 1
    return kept, dropped


def _split_columns(mask: np.ndarray) -> list[tuple[int, int, str]]:
    """Separate a margin column from the body text, when the page has one.

    A margin note and the body line beside it sit on the same rows, so row banding
    alone can never see the note: it becomes part of the body line and is lost. The
    two columns are separated by a tall empty strip, which is what this looks for:
    an empty run of columns at least 30 px wide, at least 60% of the page's text
    height, and inside the outer third of the written area. Anything else is one
    column, because a gap in the middle of a line is a word space, not a column
    boundary.
    """
    width = mask.shape[1]
    # Speckle puts a pixel or two in almost every column, so a column counts as
    # empty when it carries no more ink than noise would.
    column_ink = mask.sum(axis=0)
    ink_columns = np.where(column_ink > 2)[0]
    if ink_columns.size < 4:
        return [(0, width, "main")]
    left_edge, right_edge = int(ink_columns[0]), int(ink_columns[-1])
    span = max(1, right_edge - left_edge)
    text_rows = np.where(mask.sum(axis=1) > 0)[0]
    text_height = int(text_rows[-1] - text_rows[0] + 1) if text_rows.size else 0

    best = None
    start = None
    for x in range(left_edge, right_edge + 2):
        empty = x <= right_edge and column_ink[x] <= 2
        if empty and start is None:
            start = x
        elif not empty and start is not None:
            gap = (start, x - 1)
            if x - start >= 30 and text_height:
                column = mask[:, gap[0]:gap[1] + 1]
                coverage = 1.0 - float((column.sum(axis=0) > 2).mean())
                # The strip on the near side of the gap is the margin column, so it
                # has to be a narrow strip and not half the page.
                side = min(gap[0] - left_edge, right_edge - gap[1])
                narrow = 0.05 * span <= side <= 0.35 * span
                if coverage >= 0.6 and narrow and (best is None or gap[1] - gap[0] > best[1] - best[0]):
                    best = gap
            start = None
    if best is None:
        return [(0, width, "main")]

    cut = (best[0] + best[1]) // 2
    left_ink = int(mask[:, :cut].sum())
    right_ink = int(mask[:, cut:].sum())
    # A margin column is sparse by nature: three short notes against a page of
    # body text. It only has to be more than speckle.
    if min(left_ink, right_ink) < 200:
        return [(0, width, "main")]
    left_name = "margin" if (best[0] - left_edge) < (right_edge - best[1]) else "main"
    right_name = "main" if left_name == "margin" else "margin"
    return [(0, cut, left_name), (cut, width, right_name)]


def _region_lines(mask: np.ndarray, x_offset: int, column: str) -> tuple[list[LineBox], dict]:
    """Line boxes for one column of the page, with x coordinates in page space."""
    width = mask.shape[1]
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
        gap = _first_gap(col_counts, min_gap=MARKER_GAP)
        marker_width = 0
        marker_extent = 0.0
        has_marker = False
        marker_components = 0
        marker_tallest = 0
        marker_signature: tuple = ()
        marker_crop = None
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
                    shape = marker_shape(seg)
                    marker_components = shape.components
                    marker_tallest = shape.tallest
                    marker_signature = _ink_signature(seg)
                    token_gap = _first_gap(col_counts, min_gap=MARKER_TOKEN_GAP)
                    crop_end = gap_start
                    if token_gap is not None:
                        t_start = token_gap[0]
                        if int(ink_cols[0]) < t_start <= int(ink_cols[0]) + 2 * MARKER_MAX_WIDTH:
                            crop_end = t_start
                    marker_crop = band[:, int(ink_cols[0]) : crop_end] > 0
                    text_start = gap_start + gap_w + 1
        # A long thin horizontal run inside the band is an underline, which is how
        # a heading is marked in the notes. It is a convention, so it only fires
        # when the writer actually underlines.
        width_of_line = max(1, int(ink_cols[-1]) - int(ink_cols[0]))
        longest = max(_longest_continuous_run(row) for row in band.astype(bool))
        underline = bool(longest >= 0.70 * width_of_line)
        glyph_height, glyph_support, size_confident = _modal_glyph_height(band)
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
                "top": top, "bottom": bottom, "left": int(ink_cols[0]) + x_offset,
                "right": int(ink_cols[-1]) + x_offset,
                "height": bottom - top, "stroke": stroke, "ink": int(band.sum()),
                "has_marker": has_marker, "marker_width": marker_width, "marker_extent": marker_extent,
                "marker_components": marker_components, "marker_tallest": marker_tallest,
                "marker_signature": marker_signature, "marker_crop": marker_crop,
                "text_start": text_start + x_offset, "trailing": trailing, "underline": underline,
                "glyph_height": glyph_height, "glyph_support": glyph_support,
                "size_confident": size_confident,
            }
        )

    if not raw:
        return [], {"lines": 0}

    for i, r in enumerate(raw):
        r["gap_above"] = 0 if i == 0 else max(0, r["top"] - raw[i - 1]["bottom"])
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
                marker_extent=round(r["marker_extent"], 2), glyph_height=r["glyph_height"],
                glyph_support=r["glyph_support"], column=column,
                size_confident=r["size_confident"], gap_above=r["gap_above"],
                underline=r["underline"], trailing_ink=r["trailing"],
                marker_components=r["marker_components"], marker_tallest=r["marker_tallest"],
                marker_signature=r["marker_signature"], marker_crop=r["marker_crop"],
                text_start=r["text_start"],
                confidence=max(0.05, round(confidence, 2)), flags=flags,
            )
        )
    return lines, {"lines": len(lines)}


def classify(line: LineBox, text: str, body_stroke: float, use_components: bool = False,
             templates=None) -> str:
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
    if line.column == "margin":
        return "margin"
    if use_components and line.has_marker and line.marker_components:
        # The component rule answers only the bullet-or-written-token question,
        # so everything below it is left alone. It is opt-in until it has been
        # measured on a page set that was not tuned against.
        reference = line.glyph_height if line.glyph_height > 0 else float(line.height)
        shape = _shape(line)
        if looks_like_bullet(shape, float(line.height), reference):
            return "bullet"
        size = reference
        ratio = size / max(0.1, body_stroke)
        if text and _math_share(text) >= 0.5:
            return "symbol"
        if ratio >= 1.50:
            return "heading"
        if ratio >= 1.15:
            return "subheading"
        return "example" if line.marker_width >= 20 else "numbered"
    # A bullet is a glyph the page repeats, so the width test only fires when the
    # marker's ink shape appears more than once on the page. On a page with a
    # single bullet there is nothing to repeat against, so the width test still
    # decides on its own.
    if (
        line.has_marker
        and (line.marker_width <= SYMBOL_MARKER_WIDTH
             or line.marker_extent <= 0.55 * max(1.0, float(line.height)))
        and (line.marker_repeated or not line.marker_signature)
    ):
        return "bullet"
    size = line.glyph_height if line.glyph_height > 0 else line.stroke_height
    ratio = size / max(0.1, body_stroke)
    # A formula is a formula at any size: brackets and capitals make its glyph
    # heights tall, so the size bands would read it as a heading.
    if text and (_math_share(text) >= 0.5 or _operator_count(text) >= 2):
        return "symbol"
    # The recogniser answers the one question the geometry cannot: which token sits
    # in the margin. It only speaks when a template is close and the line is body
    # size, so a heading with a marker is still a heading and an unknown hand falls
    # back to the rules below.
    if templates is not None and line.marker_crop is not None and ratio < 1.15:
        recognised = templates.block_type(line.marker_crop)
        if recognised is not None:
            return recognised
    if ratio >= 1.50:
        return "heading"
    if ratio >= 1.15:
        return "subheading"
    if line.has_marker and not _first_token_is_word(text):
        return "example" if line.marker_width >= 20 else "numbered"
    return "prose"


SIGNATURE_GRID = 4


def _ink_signature(seg: np.ndarray) -> tuple:
    """A marker's ink as a coarse occupancy grid.

    Two markers drawn with the same glyph give the same grid; a bullet repeated
    down a page gives one signature many times, where a written marker gives a
    different one on every line. The grid is coarse on purpose: it compares
    shapes, not pixels.
    """
    if seg.size == 0:
        return ()
    rows, cols = seg.shape
    if rows < 2 or cols < 2:
        return (rows, cols, int(seg.sum() > 0))
    # Resample to the grid rather than slicing it, so a marker whose crop is one
    # pixel wider than the same glyph on the next line still gives the same grid.
    row_idx = ((np.arange(SIGNATURE_GRID) + 0.5) * rows / SIGNATURE_GRID).astype(int).clip(0, rows - 1)
    col_idx = ((np.arange(SIGNATURE_GRID) + 0.5) * cols / SIGNATURE_GRID).astype(int).clip(0, cols - 1)
    sampled = seg[np.ix_(row_idx, col_idx)] > 0
    return tuple(int(v) for v in sampled.ravel())


def mark_body_column(lines: list[LineBox], tolerance: int = 6) -> int:
    """Flag the lines whose body starts at the page's text column.

    Every line of notes begins its body at the same x, whether or not it carries a
    marker, because the marker sits to the left of that column. A line whose margin
    ink was really its first word breaks that rule: its body starts one word further
    right. The column is the modal body start, and the flag says whether a line sits
    on it. Returns how many lines were flagged, so a caller can tell a page that had
    a column from one that did not.
    """
    starts = [l.text_start for l in lines if l.text_start > 0]
    if not starts:
        return 0
    counts: dict[int, int] = {}
    for value in starts:
        counts[value] = counts.get(value, 0) + 1
    column = max(counts, key=lambda v: (counts[v], -v))
    flagged = 0
    for line in lines:
        if line.text_start > 0 and abs(line.text_start - column) <= tolerance:
            line.body_at_column = True
            flagged += 1
    return flagged


def mark_repeated_markers(lines: list[LineBox], min_count: int = 2, tolerance: int = 5) -> int:
    """Flag markers whose ink shape repeats on the page.

    A bullet is the same glyph on every line it marks, so its signature repeats.
    A written marker is a word or a number, so it changes from line to line. Two
    signatures are the same class when at most `tolerance` of the grid's cells
    differ, because the same glyph is not drawn in exactly the same place twice.
    The function returns how many lines were flagged, so a caller can tell a page
    that used the signal from a page that had nothing to compare.
    """
    groups: list[list] = []  # [representative signature, member signatures]
    for line in lines:
        if not (line.has_marker and line.marker_signature):
            continue
        sig = line.marker_signature
        for group in groups:
            if sum(a != b for a, b in zip(sig, group[0])) <= tolerance:
                group[1].append(sig)
                break
        else:
            groups.append([sig, [sig]])
    repeated = {sig for rep, members in groups if len(members) >= min_count for sig in members}
    flagged = 0
    for line in lines:
        if line.has_marker and line.marker_signature in repeated:
            line.marker_repeated = True
            flagged += 1
    return flagged


def _operator_count(text: str) -> int:
    """How many arithmetic or comparison operators a line carries."""
    return sum(1 for ch in text if ch in "=<>+-*/^")


def _shape(line: LineBox):
    from .components import MarkerShape

    return MarkerShape(components=line.marker_components, tallest=line.marker_tallest,
                       widest=line.marker_width, ink=0)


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


MARKER_TOKENS = frozenset({"eg", "ie", "ex", "nb"})


def _first_token_is_word(text: str) -> bool:
    """True when the ink taken for a written marker is really the first word.

    The margin ink of a bullet is a glyph that never appears in the recognised
    text, so this test is only ever asked about a tall marker, which is a
    written token. A plain word of three or more letters is body text: the gap
    after it is the ordinary word space, not the gap that follows a marker. The
    width cut cannot tell them apart, because a word is measured in the same
    pixels as a marker.
    """
    stripped = text.strip()
    if not stripped:
        return False
    token = stripped.split(" ", 1)[0]
    if token.endswith(":"):
        # A word with a colon after it is a written label ("check:", "note:"),
        # which is a marker; the colon is the writer saying so.
        return False
    core = token.strip(".,;:!?)]")
    if not core.isalpha():
        return False
    return len(core) >= 3 and core.lower() not in MARKER_TOKENS


def body_reference(lines: list[LineBox]) -> float:
    """Median stroke height of the bullet lines, which are always body text."""
    bullets = [
        (l.glyph_height if l.glyph_height > 0 else l.stroke_height) for l in lines
        if l.has_marker and (l.marker_width <= SYMBOL_MARKER_WIDTH
                             or l.marker_extent <= 0.55 * max(1.0, float(l.height)))
    ]
    if bullets:
        return float(np.median(bullets))
    heights = [(l.glyph_height if l.glyph_height > 0 else l.stroke_height) for l in lines]
    return float(np.median(heights)) if heights else 1.0
