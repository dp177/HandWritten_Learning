"""Recogniser interface.

Geometry (line boxes, indentation, markers) always comes from the pixels in
`layout.py`. A recogniser only supplies the characters inside those boxes and
says which engine produced them.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class RecognizedLine:
    text: str
    confidence: float
    source: str
    flags: list[str] = field(default_factory=list)


@dataclass
class OcrFailure:
    """A recogniser that could not run, and why. Recorded, never swallowed."""

    stage: str
    kind: str
    detail: dict


class OcrUnavailable(RuntimeError):
    """Raised when a recogniser is configured but cannot run."""

    def __init__(self, kind: str, detail: dict | None = None) -> None:
        super().__init__(f"{kind}: {detail or {}}")
        self.kind = kind
        self.detail = detail or {}


class Recognizer:
    name = "base"
    #: Whether characters came from a real recognition pass on pixels.
    reads_pixels = False

    def recognize(self, image_path: str, lines: list, page_meta: dict | None = None) -> list[RecognizedLine]:
        raise NotImplementedError
