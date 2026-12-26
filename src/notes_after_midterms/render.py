"""Deterministic renderer.

Typed blocks in, markdown or HTML out. No handwriting imitation: the output is
supposed to look like the notes, not be mistaken for them. Every factual line
carries the page it came from, and the HTML shows the evidence beside the line so
a click is a check rather than a gesture.
"""
from __future__ import annotations

import html as html_mod
import re

from .models import DraftBlock

BULLET = {"bullet": "-", "numbered": "1.", "example": "ex)"}


def _ref(store, block: DraftBlock) -> str:
    if not block.claims:
        return ""
    span = store.get_span(block.claims[0].span_id)
    if span is None:
        return ""
    label = f"p.{span.viewer_page}"
    if span.printed_label:
        label += f" (printed {span.printed_label})"
    path = " > ".join(span.heading_path) if span.heading_path else span.section_id
    return f"{label} · {path}"


def _copied_share(blocks: list[DraftBlock]) -> tuple[int, int]:
    """How many of the kept lines are the evidence sentence itself, out of how many.

    A line that is the quote verbatim was copied, not written, and a reader is
    entitled to know that before trusting the prose. This is the number the render
    carries rather than a claim about faithfulness.
    """
    claims = [c for b in blocks for c in b.claims]
    copied = sum(1 for c in claims
                 if " ".join(c.text.split()).lower() == " ".join(c.quote.split()).lower())
    return copied, len(claims)


def render_markdown(blocks: list[DraftBlock], store, section_id: str, title: str, band: str) -> str:
    copied, total = _copied_share(blocks)
    lines = [f"# {section_id} {title}", "", f"_depth: {band} (from notebook page count)_",
             f"_lines: {total}, of which {copied} are the cited sentence word for word_", ""]
    for block in blocks:
        if block.block_type in ("heading", "subheading"):
            level = "#" * (2 if block.block_type == "heading" else 3)
            lines.append(f"{level} {block.text}")
            continue
        marker = BULLET.get(block.block_type, "-")
        ref = _ref(store, block)
        lines.append(f"{marker} {block.text}" + (f"  \n  <sub>{ref}</sub>" if ref else ""))
    return "\n".join(lines) + "\n"


def render_html(blocks: list[DraftBlock], store, section_id: str, title: str, band: str, evidence: dict, trace) -> str:
    rows = []
    for block in blocks:
        if block.block_type in ("heading", "subheading"):
            tag = "h2" if block.block_type == "heading" else "h3"
            rows.append(f"<{tag}>{html_mod.escape(block.text)}</{tag}>")
            continue
        ref = _ref(store, block)
        quote = html_mod.escape(block.claims[0].quote) if block.claims else ""
        span = store.get_span(block.claims[0].span_id) if block.claims else None
        chars = f"chars {span.char_start}-{span.char_end}" if span else ""
        rows.append(
            '<div class="row">'
            f'<div class="line"><span class="marker">{BULLET.get(block.block_type, "-")}</span>'
            f'{html_mod.escape(block.text)}<span class="ref">{html_mod.escape(ref)}</span></div>'
            f'<div class="evidence"><q>{quote}</q><span class="chars">{chars}</span></div>'
            "</div>"
        )
    trail = "".join(
        f"<li>{html_mod.escape(t['via'])} → {html_mod.escape(t['to'])} ({html_mod.escape(t['kind'])})</li>"
        for t in evidence.get("graph_trail", [])
    ) or "<li>none added</li>"
    decisions = "".join(
        f"<li><b>{html_mod.escape(d['stage'])}</b> {html_mod.escape(d['decision'])}</li>" for d in trace.decisions
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>{html_mod.escape(section_id)} {html_mod.escape(title)}</title>
<style>
 body{{font:16px/1.5 -apple-system,Segoe UI,Roboto,sans-serif;margin:0;background:#faf9f6;color:#1c2234}}
 header{{padding:18px 24px;background:#fff;border-bottom:1px solid #e2e5ec}}
 h1{{margin:0;font-size:20px}} .band{{color:#6b7280;font-size:13px}}
 main{{padding:8px 0}}
 .notes{{padding:0 24px}}
 .row{{display:grid;grid-template-columns:1fr 1fr;border-bottom:1px solid #f0f0f2}}
 .line{{padding:8px 12px 8px 24px;position:relative}}
 .marker{{position:absolute;left:4px;color:#8b93a7}}
 .ref{{display:block;font-size:12px;color:#8b93a7}}
 .evidence{{padding:8px 24px;border-left:1px solid #e2e5ec;font-size:13px;color:#3b4256;background:#fdfdfb}}
 .chars{{display:block;font-size:11px;color:#9aa2b1}}
 footer{{padding:18px 24px;font-size:13px;color:#4b5265;background:#fff;border-top:1px solid #e2e5ec}}
 h2{{font-size:17px;margin:18px 0 6px;padding-left:24px}}
 h3{{font-size:15px;margin:14px 0 4px;padding-left:24px;color:#3b4256}}
</style></head><body>
<header><h1>{html_mod.escape(section_id)} {html_mod.escape(title)}</h1>
<div class="band">depth: {html_mod.escape(band)} · mode: {html_mod.escape(evidence.get('mode',''))} · evidence {evidence.get('tokens',0)} tokens</div></header>
<main><section class="notes">{''.join(rows)}</section></main>
<footer><b>Graph trail</b><ul>{trail}</ul><b>Decisions</b><ul>{decisions}</ul></footer>
</body></html>
"""


# ---------------------------------------------------------------------------
# Printable output
# ---------------------------------------------------------------------------

PRINT_CSS = {
    "title": ("Helvetica-Bold", 15, 20),
    "meta": ("Helvetica", 8.5, 11),
    "heading": ("Helvetica-Bold", 12, 15),
    "subheading": ("Helvetica-Bold", 10.5, 13),
    "body": ("Helvetica", 10.5, 14),
    "small": ("Helvetica", 8, 10),
}


def render_unit_pdf(units: list[dict], out_path, unit_title: str = "Generated notes",
                    subtitle: str | None = None) -> str:
    """Several sections in one document, with a contents line and a page break each.

    A student prints a unit, not a section. One section is a third of a page, and a
    stack of single-section sheets is not a document. Each unit is the same shape as
    a single sheet: subsection headings from each line's own heading path, page
    references per line, borrowed headings labelled, and the outcomes that section
    does not touch named at its end.
    """
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas

    out_path = str(out_path)
    # Two passes: the first finds where each section starts and how many pages there
    # are, the second prints the contents with those page numbers and a "page n of m"
    # footer. A printed unit that cannot be navigated by page number is half a unit.
    starts, total = _draw_unit(units, None, unit_title, {}, None, subtitle)
    _draw_unit(units, out_path, unit_title, starts, total, subtitle)
    return out_path


def _draw_unit(units: list[dict], out_path, unit_title: str, starts: dict, total: int | None,
               subtitle: str | None = None):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(out_path, pagesize=A4) if out_path else canvas.Canvas(None, pagesize=A4)
    width, height = A4
    left, right = 20 * mm, width - 20 * mm

    def style(name):
        font, size, leading = PRINT_CSS[name]
        return font, size, leading

    def wrap(text: str, font_name: str, font_size: float, max_width: float) -> list[str]:
        words, lines, current = text.split(), [], ""
        for word in words:
            probe = (current + " " + word).strip()
            if c.stringWidth(probe, font_name, font_size) <= max_width:
                current = probe
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)
        return lines or [""]

    def footer():
        font, size, _ = style("small")
        c.setFont(font, size)
        label = f"page {c.getPageNumber()}" + (f" of {total}" if total else "")
        c.drawRightString(right, 14 * mm, label)

    # Contents page.
    font, size, leading = style("title")
    c.setFont(font, size)
    y = height - 28 * mm
    c.drawString(left, y, unit_title)
    y -= leading
    font, size, leading = style("meta")
    c.setFont(font, size)
    c.drawString(left, y, subtitle or "Generated from your pages and the textbook. Every line carries the page it came from.")
    y -= leading + 4 * mm
    font, size, leading = style("subheading")
    c.setFont(font, size)
    c.drawString(left, y, "Contents")
    y -= leading
    font, size, leading = style("body")
    c.setFont(font, size)
    for unit in units:
        label = f"{unit['section_id']}  {unit['title']}"
        c.drawString(left + 4 * mm, y, label)
        page_label = starts.get(unit["section_id"])
        if page_label:
            c.drawRightString(right - 4 * mm, y, f"page {page_label}")
        y -= leading
    footer()
    font, size, leading = style("small")
    c.setFont(font, size)
    c.drawString(left, 18 * mm, "A page number is where the sentence came from, not proof that it supports the line.")
    c.showPage()

    for unit in units:
        starts.setdefault(unit["section_id"], c.getPageNumber())
        y = height - 22 * mm
        font, size, leading = style("title")
        c.setFont(font, size)
        c.drawString(left, y, f"{unit['section_id']}  {unit['title']}")
        y -= leading
        font, size, leading = style("meta")
        c.setFont(font, size)
        pages = sorted({claim["viewer_page"] for claim in unit["claims"] if claim.get("viewer_page") is not None})
        source_line = ("Textbook pages " + ", ".join(str(p) for p in pages)) if pages else "No source pages"
        c.drawString(left, y, f"Depth: {unit['band']}. Every line below carries the page it came from. {source_line}.")
        y -= leading + 2 * mm
        y = _draw_claims(c, unit["claims"], unit.get("missing_outcomes"), left, right, y, height, style, wrap)
        footer()
        c.showPage()

    total_pages = c.getPageNumber() - 1   # the trailing showPage opens a blank page
    if out_path:
        c.save()
    return starts, total_pages


def _heading_key(heading: str, position: int) -> tuple:
    """Order subsections by their own number, not by the order lines were selected.

    "3.2.3 AVL rotations" sorts before "3.2.2 Cost of search" only if the numbers are
    read as numbers. A heading with no number keeps its position, after the numbered
    ones, so an unnumbered heading never jumps to the front of a section.
    """
    match = re.match(r"^\s*(\d+(?:\.\d+)*)", heading or "")
    if not match:
        return (1, (), position)
    return (0, tuple(int(part) for part in match.group(1).split(".")), position)


def _ordered_groups(claims: list) -> list[tuple[str | None, list]]:
    """Group consecutive lines by heading, then order the groups by heading number.

    Only the printed section's own headings are sorted. A borrowed heading belongs to
    another section, so it is not ordered by its own number, which would put "2.3.1"
    in front of "3.1.1"; borrowed groups keep their order and follow the section's own.
    """
    groups: list[tuple[str | None, list]] = []
    for claim in claims:
        heading = claim.get("heading")
        if groups and groups[-1][0] == heading:
            groups[-1][1].append(claim)
        else:
            groups.append((heading, [claim]))
    own, borrowed = [], []
    for position, pair in enumerate(groups):
        heading, group = pair
        claim_section = group[0].get("span_section")
        printed = group[0].get("printed_section")
        if claim_section and printed and claim_section != printed:
            borrowed.append(pair)
        else:
            own.append((position, pair))
    own.sort(key=lambda item: _heading_key(item[1][0] or "", item[0]))
    return [pair for _, pair in own] + borrowed


def _draw_claims(c, claims, missing_outcomes, left, right, y, height, style, wrap) -> float:
    """Draw a section's lines from a starting baseline; returns the baseline after."""
    from reportlab.lib.units import mm

    current_heading = None
    ordered: list = []
    for heading, group in _ordered_groups(claims):
        ordered.extend(group)
    for claim in ordered:
        heading = claim.get("heading")
        claim_section = claim.get("span_section")
        section_id = claim.get("printed_section")
        borrowed = bool(heading and claim_section and section_id and claim_section != section_id)
        if borrowed:
            heading = f"{heading}  (from section {claim_section})"
        if heading and heading != current_heading:
            current_heading = heading
            font, size, leading = style("subheading")
            c.setFont(font, size)
            if y < 32 * mm:
                c.showPage()
                y = height - 22 * mm
                c.setFont(font, size)
            c.drawString(left, y, heading)
            y -= leading + 1 * mm
        kind = claim.get("block_type") or "bullet"
        text = claim.get("effective_text") or claim.get("text") or ""
        if kind in ("heading", "subheading"):
            font, size, leading = style("heading" if kind == "heading" else "subheading")
            c.setFont(font, size)
            for line in wrap(text, font, size, right - left):
                c.drawString(left, y, line)
                y -= leading
            y -= 1.5 * mm
            continue
        font, size, leading = style("body")
        marker = BULLET.get(kind, "-")
        indent = 6 * mm + 4 * mm * min(2, claim.get("indent_level") or 0)
        page = claim.get("viewer_page")
        sup = f"  (p.{page})" if page is not None else ""
        lines = wrap(f"{text}{sup}", font, size, right - left - indent)
        first_baseline = y
        for line in lines:
            if y < 30 * mm:
                c.showPage()
                y = height - 22 * mm
                c.setFont(font, size)
            c.drawString(left + indent, y, line)
            y -= leading
        c.setFont(font, size)
        c.drawString(left + 2 * mm, first_baseline, "\u2022" if marker == "-" else marker)
        y -= 1.2 * mm

    if missing_outcomes is not None:
        if y < 45 * mm:
            c.showPage()
            y = height - 22 * mm
        font, size, leading = style("subheading")
        c.setFont(font, size)
        y -= 3 * mm
        c.drawString(left, y, "Syllabus outcomes this section does not touch")
        y -= leading
        font, size, leading = style("body")
        c.setFont(font, size)
        rows = missing_outcomes or ["None: every outcome for this section appears in at least one line."]
        for outcome in rows:
            for line in wrap("- " + outcome, font, size, right - left):
                if y < 25 * mm:
                    c.showPage()
                    y = height - 22 * mm
                    c.setFont(font, size)
                c.drawString(left, y, line)
                y -= leading
    return y


def render_print_pdf(claims: list, section_id: str, title: str, band: str, out_path,
                     missing_outcomes: list[str] | None = None) -> str:
    """A4 sheet a student can print and revise from.

    The page is built to be printed, not screenshotted: a title block that says
    where the notes came from, one bullet per line with a superscript page number
    you can check against the textbook, a source list at the foot, and an explicit
    "not written" block naming the syllabus outcomes this section does not answer.
    A page that hides what it does not cover is not worth printing.
    """
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas

    def style(name):
        font, size, leading = PRINT_CSS[name]
        return font, size, leading

    out_path = str(out_path)
    c = canvas.Canvas(out_path, pagesize=A4)
    width, height = A4
    left, right = 20 * mm, width - 20 * mm
    y = height - 22 * mm

    font, size, leading = style("title")
    c.setFont(font, size)
    c.drawString(left, y, f"{section_id}  {title}")
    y -= leading

    font, size, leading = style("meta")
    c.setFont(font, size)
    pages = sorted({claim["viewer_page"] for claim in claims if claim.get("viewer_page") is not None})
    source_line = ("Textbook pages " + ", ".join(str(p) for p in pages)) if pages else "No source pages"
    c.drawString(left, y, f"Depth: {band}. Every line below carries the page it came from. {source_line}.")
    y -= leading + 2 * mm

    def wrap(text: str, font_name: str, font_size: float, max_width: float) -> list[str]:
        words, lines, current = text.split(), [], ""
        for word in words:
            probe = (current + " " + word).strip()
            if c.stringWidth(probe, font_name, font_size) <= max_width:
                current = probe
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)
        return lines or [""]

    current_heading = None
    for claim in claims:
        heading = claim.get("heading")
        # A line can be a deliberate bridge to an earlier section. Its own heading
        # path then names a section other than the one being printed, and printing
        # that as if it belonged here reads as a mistake on paper. It is borrowed,
        # so it says so, and the line stays: the callback is the point of it.
        claim_section = claim.get("span_section")
        borrowed = bool(heading and claim_section and section_id and claim_section != section_id)
        if borrowed:
            heading = f"{heading}  (from section {claim_section})"
        if heading and heading != current_heading:
            current_heading = heading
            font, size, leading = style("subheading")
            c.setFont(font, size)
            if y < 32 * mm:
                c.showPage()
                y = height - 22 * mm
                c.setFont(font, size)
            c.drawString(left, y, heading)
            y -= leading + 1 * mm
        kind = claim.get("block_type") or "bullet"
        text = claim.get("effective_text") or claim.get("text") or ""
        if kind in ("heading", "subheading"):
            font, size, leading = style("heading" if kind == "heading" else "subheading")
            c.setFont(font, size)
            for line in wrap(text, font, size, right - left):
                c.drawString(left, y, line)
                y -= leading
            y -= 1.5 * mm
            continue
        font, size, leading = style("body")
        marker = BULLET.get(kind, "-")
        indent = 6 * mm + 4 * mm * min(2, claim.get("indent_level") or 0)
        page = claim.get("viewer_page")
        sup = f"  (p.{page})" if page is not None else ""
        lines = wrap(f"{text}{sup}", font, size, right - left - indent)
        first_baseline = y
        for index, line in enumerate(lines):
            if y < 30 * mm:
                c.showPage()
                y = height - 22 * mm
                c.setFont(font, size)
            c.drawString(left + (indent if index == 0 else indent), y, line)
            y -= leading
        c.setFont(font, size)
        c.drawString(left + 2 * mm, first_baseline, "\u2022" if marker == "-" else marker)
        y -= 1.2 * mm

    if missing_outcomes is not None:
        if y < 45 * mm:
            c.showPage()
            y = height - 22 * mm
        font, size, leading = style("subheading")
        c.setFont(font, size)
        y -= 3 * mm
        c.drawString(left, y, "Syllabus outcomes this section does not touch")
        y -= leading
        font, size, leading = style("body")
        c.setFont(font, size)
        rows = missing_outcomes or ["None: every outcome for this section appears in at least one line."]
        for outcome in rows:
            for line in wrap("- " + outcome, font, size, right - left):
                if y < 25 * mm:
                    c.showPage()
                    y = height - 22 * mm
                    c.setFont(font, size)
                c.drawString(left, y, line)
                y -= leading

    font, size, leading = style("small")
    c.setFont(font, size)
    c.drawString(left, 18 * mm,
                 "Generated from synthetic fixture pages in this repository. No page of anyone's notebook is in this document.")
    c.drawString(left, 14 * mm, "A page number is where the sentence came from, not proof that it supports the line. Check the source.")
    c.drawRightString(right, 14 * mm, f"{section_id} · generated notes")
    c.showPage()
    c.save()
    return out_path
