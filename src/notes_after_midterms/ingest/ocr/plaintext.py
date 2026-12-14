"""Characters from the file the uploader sent with their own page.

Geometry never comes from here: `layout.py` finds the line boxes in the pixels, and
this only supplies the characters inside them. Two shapes of text are accepted.

A sidecar structure (the fixture format, one entry per line with its box) is matched
by box, exactly as the fixtures are.

Plain lines are matched by order: the first non-empty line of the text belongs to the
first line the layout pass found, and so on down the page. That is the only pairing
plain text can support, so when the two counts disagree this refuses rather than
guessing. Padding the shorter side would move every character after the gap onto the
wrong line, and a citation pointing at the wrong line is worse than no sheet at all.
"""
from __future__ import annotations

from pathlib import Path

from .base import OcrUnavailable, RecognizedLine, Recognizer
from .synthetic import SyntheticSidecarRecognizer

PLAIN_SOURCE = "user-text"


class UploadedTextRecognizer(Recognizer):
    """Reads whichever text file the uploader left beside the page image."""

    reads_pixels = False

    def __init__(self, noise_rate: float = 0.0) -> None:
        self._sidecar = SyntheticSidecarRecognizer(noise_rate=noise_rate)
        self._last_name = PLAIN_SOURCE

    @property
    def name(self) -> str:  # type: ignore[override]
        # ingest_page stamps the page with the recogniser's name right after the call,
        # so the name follows the page just read: a sidecar page stays labelled as one.
        return self._last_name

    def recognize(self, image_path: str, lines: list, page_meta: dict | None = None) -> list[RecognizedLine]:
        img = Path(image_path)
        page_id = (page_meta or {}).get("page_id") or img.stem
        sidecar = img.with_suffix(".json")
        if sidecar.exists():
            self._last_name = SyntheticSidecarRecognizer.name
            return self._sidecar.recognize(image_path, lines, page_meta)
        text_file = img.with_suffix(".txt")
        self._last_name = PLAIN_SOURCE
        if not text_file.exists():
            raise OcrUnavailable("no_text_for_page", {"page_id": page_id})
        items = [line.strip() for line in text_file.read_text(encoding="utf-8").splitlines() if line.strip()]
        if len(items) != len(lines):
            raise OcrUnavailable(
                "text_line_count_mismatch",
                {"page_id": page_id, "text_lines": len(items), "detected_lines": len(lines)},
            )
        return [RecognizedLine(text, 0.85, PLAIN_SOURCE) for text in items]
