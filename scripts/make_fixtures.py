"""Build the synthetic fixtures: a selectable-text PDF, handwritten-style note
page images with ground truth, the syllabus, labels and retrieval prompts.

Every artifact produced here is generated from scripts/fixture_content.py.
Nothing is scanned, copied or derived from a real notebook or textbook.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

import fixture_content as C

ROOT = Path(__file__).resolve().parent.parent
# HWL_FIXTURES_DIR lets a test regenerate into a scratch copy. It exists because this
# script used to rewrite every artifact on every run, which silently replaced files it
# had no business touching.
FIX = Path(os.environ.get("HWL_FIXTURES_DIR", ROOT / "fixtures"))

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/gentium/GentiumPlus-Italic.ttf",
    "/usr/share/fonts/truetype/gentium-basic/GenBkBasI.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf",
]


def write_if_changed(path: Path, data: bytes) -> bool:
    """Write only when the bytes differ. Returns True when the file was written.

    Regenerating the fixtures should be a no-op when the content module has not
    changed: a run that rewrites identical files makes every diff noisy and, worse,
    overwrites files whose content is maintained by hand.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_bytes() == data:
        return False
    path.write_bytes(data)
    return True


def write_json_if_changed(path: Path, payload) -> bool:
    return write_if_changed(path, (json.dumps(payload, indent=2) + "\n").encode("utf-8"))


def write_text_if_changed(path: Path, text: str) -> bool:
    return write_if_changed(path, text.encode("utf-8"))


def pick_font() -> str:
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            return path
    raise SystemExit("no italic font found; install fonts-gentium or fonts-dejavu")


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------


def build_pdf() -> dict:
    FIX.joinpath("book").mkdir(parents=True, exist_ok=True)
    out = FIX / "book" / "unit3.pdf"
    styles = getSampleStyleSheet()
    h2 = ParagraphStyle("h2x", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=15, spaceAfter=6)
    h3 = ParagraphStyle("h3x", parent=styles["Heading3"], fontName="Helvetica-Bold", fontSize=11.5, spaceBefore=8, spaceAfter=4)
    body = ParagraphStyle("bodyx", parent=styles["BodyText"], fontName="Helvetica", fontSize=9.5, leading=13, spaceAfter=6)
    ex = ParagraphStyle("ex", parent=body, fontName="Courier", fontSize=8.5, leading=11.5, leftIndent=12, spaceAfter=6)

    story = []
    section_pages: dict[str, list[int]] = {}
    page_cursor = 1
    for si, sec in enumerate(C.BOOK["sections"]):
        if si > 0:
            story.append(PageBreak())
            page_cursor += 1
        section_pages[sec["section_id"]] = [page_cursor]
        story.append(Paragraph(f"{sec['section_id']} {sec['title']}", h2))
        story.append(Spacer(1, 4))
        for kind, text in sec["blocks"]:
            if kind == "h3":
                story.append(Paragraph(text, h3))
            elif kind == "example":
                story.append(Paragraph(text.replace("&", "&amp;").replace("<", "&lt;"), ex))
            else:
                story.append(Paragraph(text.replace("&", "&amp;").replace("<", "&lt;"), body))

    # invariant=1 fixes reportlab's timestamps and document id, so an unchanged
    # content module produces byte-identical output.
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        invariant=1,
        title=C.BOOK["title"],
        author=C.BOOK["author"],
        leftMargin=22 * mm,
        rightMargin=22 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
    )
    doc.build(story)
    write_if_changed(out, buffer.getvalue())

    # Resolve the real page range of every section from the rendered PDF.
    from pypdf import PdfReader

    reader = PdfReader(str(out))
    ranges: dict[str, list[int]] = {}
    for sec in C.BOOK["sections"]:
        first = sec["section_id"] + " " + sec["title"]
        hit = None
        for idx, page in enumerate(reader.pages):
            if first.split()[0] in (page.extract_text() or "").split("\n")[0]:
                hit = idx
                break
        ranges[sec["section_id"]] = [hit if hit is not None else 0]

    # A section runs until the next section starts on a later page.
    ordered = [s["section_id"] for s in C.BOOK["sections"]]
    page_of = {sid: ranges[sid][0] for sid in ordered}
    pages = {}
    for i, sid in enumerate(ordered):
        start = page_of[sid]
        end = page_of[ordered[i + 1]] - 1 if i + 1 < len(ordered) else len(reader.pages) - 1
        pages[sid] = list(range(start, end + 1))

    manifest = {
        "title": C.BOOK["title"],
        "author": C.BOOK["author"],
        "page_count": len(reader.pages),
        "synthetic": True,
        "sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
        "sections": [
            {
                "section_id": s["section_id"],
                "title": s["title"],
                "half": s["half"],
                "page_indexes": pages[s["section_id"]],
            }
            for s in C.BOOK["sections"]
        ],
    }
    write_json_if_changed(FIX / "book" / "book_manifest.json", manifest)
    return manifest


# ---------------------------------------------------------------------------
# Note page images
# ---------------------------------------------------------------------------

W, H = 1000, 1400
LEFT = 90


def render_page(spec: dict, rng: random.Random) -> tuple[Image.Image, list[dict]]:
    font_path = pick_font()
    img = Image.new("RGB", (W, H), (252, 250, 243))
    draw = ImageDraw.Draw(img)
    # ruled lines, like a notebook page
    for y in range(120, H - 60, 52):
        draw.line([(60, y), (W - 60, y)], fill=(214, 222, 232), width=1)
    draw.line([(70, 40), (70, H - 40)], fill=(226, 180, 180), width=2)

    y = 120
    truth = []
    for block_type, indent, text in spec["lines"]:
        size = {"heading": 34, "subheading": 27, "symbol": 25}.get(block_type, 23)
        if spec.get("messy"):
            size = int(size * 0.96)
        font = ImageFont.truetype(font_path, size)
        x = LEFT + indent * 34
        marker = ""
        if block_type == "bullet":
            marker = "- "
        elif block_type == "numbered":
            marker = "1. "
        elif block_type == "example":
            marker = "ex) "
        drawn = marker + text
        # simulate handwriting: per-line baseline wobble and slight skew
        wobble = rng.randint(-3, 3)
        baseline = y + wobble
        bbox = draw.textbbox((x, baseline), drawn, font=font)
        draw.text((x, baseline), drawn, font=font, fill=(28, 34, 52))
        if block_type == "heading":
            draw.line([(bbox[0], bbox[3] + 2), (bbox[2], bbox[3] + 2)], fill=(28, 34, 52), width=2)
        if block_type == "uncertain":
            # a visible squiggle the recogniser should flag, not silently guess
            draw.line(
                [(bbox[2] + 8, bbox[1] + 6), (bbox[2] + 40, bbox[3] - 4), (bbox[2] + 22, bbox[1] + 2)],
                fill=(28, 34, 52),
                width=2,
            )
        truth.append(
            {
                "block_type": block_type,
                "indent_level": indent,
                "text": text,
                "bbox": [bbox[0], bbox[1], bbox[2], bbox[3]],
                "line_height": bbox[3] - bbox[1],
            }
        )
        y = bbox[3] + (26 if block_type in ("heading",) else 22)
        if y > H - 120:
            break

    # page noise: speckle + slight rotation, so deskew has something to do
    for _ in range(140):
        px, py = rng.randint(60, W - 60), rng.randint(60, H - 60)
        draw.point((px, py), fill=(120 + rng.randint(0, 60),) * 3)
    angle = rng.uniform(-1.6, 1.6)
    img = img.rotate(angle, resample=Image.BICUBIC, fillcolor=(252, 250, 243))
    return img, truth


def build_notes() -> list[dict]:
    FIX.joinpath("notes").mkdir(parents=True, exist_ok=True)
    made = []
    for i, spec in enumerate(C.NOTES["pages"]):
        rng = random.Random(1000 + i)
        img, truth = render_page(spec, rng)
        png = FIX / "notes" / f"{spec['page_id']}.png"
        raw = io.BytesIO()
        img.save(raw, format="PNG")
        write_if_changed(png, raw.getvalue())
        payload = {
            "page_id": spec["page_id"],
            "section_hint": spec["section_hint"],
            "synthetic": True,
            "generator": "scripts/make_fixtures.py",
            "messy": bool(spec.get("messy")),
            "lines": truth,
            "sha256": hashlib.sha256(png.read_bytes()).hexdigest(),
        }
        write_json_if_changed(FIX / "notes" / f"{spec['page_id']}.json", payload)
        made.append({"page_id": spec["page_id"], "png": str(png.name), "lines": len(truth)})
    return made


# ---------------------------------------------------------------------------
# Syllabus, labels, prompts
# ---------------------------------------------------------------------------


def build_syllabus(book: dict) -> dict:
    FIX.joinpath("syllabus").mkdir(parents=True, exist_ok=True)
    payload = {
        "course": C.SYLLABUS["course"],
        "unit": C.SYLLABUS["unit"],
        "synthetic": True,
        "outcomes": [
            {"outcome_id": oid, "half": half, "section_id": sec, "text": text}
            for oid, half, sec, text in C.SYLLABUS["outcomes"]
        ],
    }
    write_json_if_changed(FIX / "syllabus" / "syllabus.json", payload)
    return payload


def build_heldout(book: dict) -> dict:
    FIX.joinpath("heldout").mkdir(parents=True, exist_ok=True)
    pages_by_section = {s["section_id"]: s["page_indexes"] for s in book["sections"]}
    labels = [
        {"topic_id": tid, "topic": topic, "section_id": section, "band": band, "basis": basis}
        for tid, topic, section, band, basis in C.EMPHASIS_LABELS
    ]
    write_json_if_changed(FIX / "heldout" / "emphasis_labels.json", {"synthetic": True, "topics": labels})

    audit = [dict(item) for item in C.CLAIM_AUDIT]
    write_json_if_changed(FIX / "heldout" / "claim_audit.json", {"synthetic": True, "pairs": audit})

    prompts = []
    for pid, kind, query, sections in C.RETRIEVAL_PROMPTS:
        gold = sorted({p for sid in sections for p in pages_by_section[sid]})
        prompts.append({"prompt_id": pid, "kind": kind, "query": query, "gold_sections": sections, "gold_pages": gold})
    write_json_if_changed(FIX / "retrieval_prompts.json", {"synthetic": True, "prompts": prompts})

    # Style reference: the block grammar of a held-out first-half stretch, used
    # by the style rubric. Authored, content-masked (no facts, only shapes).
    style_ref = {
        "synthetic": True,
        "note": "Content-masked block grammar of the held-out reference notes.",
        "heading_depth_max": 2,
        "block_mix": {"heading": 0.11, "subheading": 0.17, "bullet": 0.55, "example": 0.11, "symbol": 0.06},
        "bullet_len_median": 7,
        "bullet_len_band": [4, 11],
        "example_placement": "after the subheading that defines the procedure",
        "numbering_style": "dash bullets, no numbering",
        "arrow_notation": "uses -> for cost transitions",
        "masked_examples": [
            "subheading / bullet / bullet / bullet",
            "heading / subheading / bullet / example / bullet",
        ],
    }
    write_json_if_changed(FIX / "heldout" / "style_reference.json", style_ref)
    return {"labels": len(labels), "audit": len(audit), "prompts": len(prompts)}


def main() -> None:
    book = build_pdf()
    notes = build_notes()
    build_syllabus(book)
    held = build_heldout(book)
    manifest = {
        "synthetic": True,
        "provenance": "Produced by scripts/make_fixtures.py from scripts/fixture_content.py. No real course material.",
        "book": book,
        "notes": notes,
        "heldout": held,
        "font": pick_font(),
    }
    write_json_if_changed(FIX / "MANIFEST.json", manifest)
    print(json.dumps({"book_pages": book["page_count"], "sections": len(book["sections"]), "note_pages": len(notes), **held}, indent=2))


if __name__ == "__main__":
    main()
