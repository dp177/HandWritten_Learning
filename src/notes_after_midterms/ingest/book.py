"""Textbook extraction.

Rules from the design: extract per physical PDF page, keep the page index and the
viewer page, chunk by heading and paragraph, and never let a chunk cross a page.
Each span keeps its exact text and its offsets so a quote can be checked
character for character later.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from pypdf import PdfReader

from ..models import PageSpan, stable_id
from ..storage import Store

HEADING = re.compile(r"^(\d+(?:\.\d+)+)\s+(.+)$")
CHAPTER = re.compile(r"^(\d+)\s+([A-Z][^.]{2,60})$")
PAGE_LABEL = re.compile(r"^[ivxlcdm]{1,6}$|^\d{1,4}$", re.IGNORECASE)


def estimate_wordpieces(text: str) -> int:
    """Rough wordpiece count: about 1.3 tokens per whitespace word for English."""
    return int(round(len(text.split()) * 1.3))


def _printed_label(lines: list[str]) -> str | None:
    """A printed page number, if the page carries one at the top or bottom."""
    for cand in (lines[:1], lines[-1:]):
        for line in cand:
            stripped = line.strip()
            if stripped and PAGE_LABEL.match(stripped) and len(stripped) <= 6:
                return stripped
    return None


def _blocks_from_page(text: str) -> list[tuple[str, str, str | None]]:
    """Split one page's text into (kind, body, heading_number) blocks.

    kind is 'h2', 'h3' or 'p'. A paragraph is a run of lines between blank lines;
    a line that looks like a numbered heading starts a new block.
    """
    raw_lines = [ln.rstrip() for ln in text.splitlines()]
    blocks: list[tuple[str, str, str | None]] = []
    buf: list[str] = []

    def flush() -> None:
        if buf:
            joined = " ".join(part.strip() for part in buf if part.strip())
            if joined:
                blocks.append(("p", joined, None))
            buf.clear()

    for line in raw_lines:
        if not line.strip():
            flush()
            continue
        m = HEADING.match(line.strip())
        c = CHAPTER.match(line.strip())
        if m:
            flush()
            num, title = m.group(1), m.group(2).strip()
            kind = "h2" if num.count(".") == 1 else "h3"
            blocks.append((kind, f"{num} {title}", num))
        elif c:
            flush()
            blocks.append(("h2", f"{c.group(1)} {c.group(2).strip()}", c.group(1)))
        else:
            buf.append(line)
    flush()
    return blocks


def ingest_book(store: Store, pdf_path: str | Path, doc_id: str = "doc-unit3", trace=None) -> dict:
    pdf_path = Path(pdf_path)
    sha = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
    reader = PdfReader(str(pdf_path))
    spans: list[PageSpan] = []
    section_titles: dict[str, str] = {}
    cursor = 0
    current_section: str | None = None
    current_subsection: str | None = None
    current_section_title: str | None = None
    failures: list[dict] = []

    for page_index, page in enumerate(reader.pages):
        text = page.extract_text() or ""
        if not text.strip():
            failures.append({"page_index": page_index, "kind": "empty_page_text"})
            continue
        lines = text.splitlines()
        label = _printed_label(lines)
        for kind, body, number in _blocks_from_page(text):
            if kind == "h2" and number:
                current_section = number
                current_section_title = body[len(number):].strip()
                section_titles[current_section] = current_section_title
                current_subsection = None
            elif kind == "h3" and number:
                current_subsection = body
            if current_section is None:
                failures.append({"page_index": page_index, "kind": "text_before_first_heading", "preview": body[:60]})
                current_section = "unassigned"
                section_titles.setdefault("unassigned", "Unassigned")
            heading_path = [h for h in (current_section_title and f"{current_section} {current_section_title}", current_subsection) if h]
            start = text.find(body, cursor % max(1, len(text)))
            if start < 0:
                start = cursor
            end = start + len(body)
            cursor = end
            spans.append(
                PageSpan(
                    span_id=stable_id("span", doc_id, str(page_index), str(start), body[:40]),
                    doc_id=doc_id,
                    page_index=page_index,
                    viewer_page=page_index + 1,
                    printed_label=label,
                    section_id=current_section,
                    heading_path=heading_path,
                    char_start=start,
                    char_end=end,
                    text=body,
                    token_estimate=estimate_wordpieces(body),
                )
            )

    store.add_document(doc_id, "textbook", pdf_path.stem, sha, len(reader.pages), True, str(pdf_path))
    store.add_spans(spans)

    summary = {
        "doc_id": doc_id,
        "pages": len(reader.pages),
        "spans": len(spans),
        "sections": section_titles,
        "sha256": sha,
        "failures": failures,
    }
    if trace is not None:
        for f in failures:
            trace.fail("ingest_book", f["kind"], f)
        trace.decide("ingest_book", "book_ingested", {k: v for k, v in summary.items() if k != "failures"})
    return summary
