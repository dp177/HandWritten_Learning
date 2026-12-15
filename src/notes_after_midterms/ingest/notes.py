"""Note page ingestion: image in, tagged blocks out, failures on the record.

Order of work per page: layout from pixels, then characters from whichever
recogniser can run, then a block type from geometry with the characters only
breaking ties. The original image is never modified and corrected text lives
beside the recognised text, never on top of it.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from ..models import NoteBlock, stable_id
from ..storage import Store
from .ocr import OcrUnavailable, RecognizedLine, Recognizer
from .ocr import layout


def ingest_page(
    store: Store,
    image_path: str | Path,
    page_id: str,
    recognizer: Recognizer,
    trace,
    synthetic: bool = True,
    section_hint: str | None = None,
) -> dict:
    image_path = Path(image_path)
    sha = hashlib.sha256(image_path.read_bytes()).hexdigest()
    lines, meta = layout.segment(str(image_path))

    recognizer_failure = None
    try:
        recognized = recognizer.recognize(
            str(image_path), lines, {"synthetic": synthetic, "page_id": page_id, "section_hint": section_hint}
        )
        ocr_source = recognizer.name
    except OcrUnavailable as exc:
        recognizer_failure = {"kind": exc.kind, "detail": exc.detail}
        trace.fail("ingest_notes", exc.kind, {"page_id": page_id, **exc.detail})
        recognized = [RecognizedLine("", 0.0, "unavailable", ["recognizer_unavailable"]) for _ in lines]
        ocr_source = "unavailable"

    if not lines:
        trace.fail("ingest_notes", "no_lines_detected", {"page_id": page_id})
    if len(recognized) != len(lines):
        trace.fail(
            "ingest_notes",
            "recognizer_line_count_mismatch",
            {"page_id": page_id, "layout_lines": len(lines), "recognized": len(recognized)},
        )
        recognized = (recognized + [RecognizedLine("", 0.0, ocr_source, ["missing"]) for _ in lines])[: len(lines)]

    body_stroke = layout.body_reference(lines)

    blocks: list[NoteBlock] = []
    for i, (line, rec) in enumerate(zip(lines, recognized)):
        text = rec.text or ""
        block_type = layout.classify(line, text, body_stroke)
        if not text or "marked_uncertain" in rec.flags:
            # A recogniser that reports it cannot read a mark decides the type.
            # Geometry never overrides that.
            block_type = "uncertain"
        flags = list(rec.flags) + list(line.flags)
        if block_type == "uncertain" and "marked_uncertain" not in flags:
            flags.append("needs_review")
        blocks.append(
            NoteBlock(
                block_id=stable_id("blk", page_id, str(i)),
                page_id=page_id,
                ord=i,
                block_type=block_type,
                indent_level=line.indent_level,
                text=text,
                confidence=round(min(rec.confidence, line.confidence), 2),
                bbox=line.bbox,
                ocr_source=rec.source if text else ocr_source,
                flags=flags,
            )
        )

    store.add_note_page(
        page_id=page_id,
        image_path=str(image_path),
        sha256=sha,
        synthetic=synthetic,
        ocr_source=ocr_source,
        status="ingested" if not recognizer_failure else "ingested_with_failure",
    )
    store.add_note_blocks(blocks)

    summary = {
        "page_id": page_id,
        "lines_detected": len(lines),
        "blocks": len(blocks),
        # How many lines the page actually gave words for. A page whose photo shows
        # nothing, or whose text matched none of its lines, has blocks but no text,
        # and the caller needs to be able to tell that apart from a page that read.
        "blocks_with_text": sum(1 for b in blocks if b.text),
        "ocr_source": ocr_source,
        "deskew_angle": meta.get("angle"),
        "uncertain_blocks": sum(1 for b in blocks if b.block_type == "uncertain"),
        "recognizer_failure": recognizer_failure,
    }
    trace.decide("ingest_notes", "page_ingested", summary)
    return summary
