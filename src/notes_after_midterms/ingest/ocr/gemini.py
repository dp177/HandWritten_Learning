"""The chosen cloud vision path for material that is shareable.

Sends one page image with a response schema that asks for blocks, not prose:
block type, indentation, the text, and a confidence. The schema is the point.
Asking for a paragraph and parsing it afterwards throws away the layout this
project is about.

Disabled unless NOTES_ALLOW_CLOUD=1 and GEMINI_API_KEY are both set, and it
refuses a page that is not marked shareable. When it cannot run it raises
OcrUnavailable; the caller records that as a failure in the run trace.
"""
from __future__ import annotations

import base64
import json
from pathlib import Path

from .base import OcrUnavailable, Recognizer, RecognizedLine

SOURCE = "gemini-vision"
ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

BLOCK_SCHEMA = {
    "type": "object",
    "properties": {
        "blocks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "block_type": {
                        "type": "string",
                        "enum": ["heading", "subheading", "bullet", "numbered", "prose", "example", "symbol", "uncertain"],
                    },
                    "indent_level": {"type": "integer"},
                    "text": {"type": "string"},
                    "confidence": {"type": "number"},
                },
                "required": ["block_type", "indent_level", "text", "confidence"],
            },
        }
    },
    "required": ["blocks"],
}

PROMPT = (
    "Transcribe this handwritten study page into ordered blocks. For each block give "
    "its type, its indentation level (0 for the left margin), the text exactly as "
    "written, and a confidence between 0 and 1. Preserve meaningful symbols, arrows "
    "and operators. If a mark is unreadable, still emit the block with block_type "
    "'uncertain' and your best reading; do not invent missing words and do not "
    "correct the writer's shorthand into textbook prose."
)


class GeminiVisionRecognizer(Recognizer):
    name = SOURCE
    reads_pixels = True

    def __init__(self, api_key: str, model: str, allow_cloud: bool, allow_private_upload: bool, timeout: float = 60.0) -> None:
        self.api_key = api_key
        self.model = model
        self.allow_cloud = allow_cloud
        self.allow_private_upload = allow_private_upload
        self.timeout = timeout
        self.requests = 0

    def available(self) -> tuple[bool, dict]:
        if not self.allow_cloud:
            return False, {"reason": "cloud_disabled", "hint": "set NOTES_ALLOW_CLOUD=1 to enable the vision path"}
        if not self.api_key:
            return False, {"reason": "missing_api_key", "hint": "set GEMINI_API_KEY"}
        return True, {}

    def recognize(self, image_path: str, lines: list, page_meta: dict | None = None) -> list[RecognizedLine]:
        meta = page_meta or {}
        if meta.get("synthetic") is not True and not self.allow_private_upload:
            raise OcrUnavailable("private_material_blocked", {"page": Path(image_path).name})
        ok, why = self.available()
        if not ok:
            raise OcrUnavailable(why["reason"], why)
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": PROMPT},
                        {
                            "inline_data": {
                                "mime_type": "image/png",
                                "data": base64.b64encode(Path(image_path).read_bytes()).decode("ascii"),
                            }
                        },
                    ]
                }
            ],
            "generationConfig": {"responseMimeType": "application/json", "responseSchema": BLOCK_SCHEMA, "temperature": 0},
        }
        self.requests += 1
        # Imported here, not at module load: the offline path never needs the
        # client, and a host that installs only the serving dependencies should
        # still be able to import this module and refuse the cloud path cleanly.
        import httpx

        try:
            resp = httpx.post(
                ENDPOINT.format(model=self.model),
                params={"key": self.api_key},
                json=payload,
                timeout=self.timeout,
            )
        except httpx.HTTPError as exc:
            raise OcrUnavailable("transport_error", {"error": str(exc)}) from exc
        if resp.status_code == 429:
            raise OcrUnavailable("rate_limited", {"status": 429})
        if resp.status_code >= 400:
            raise OcrUnavailable("http_error", {"status": resp.status_code, "body": resp.text[:400]})
        try:
            body = resp.json()
            text = body["candidates"][0]["content"]["parts"][0]["text"]
            blocks = json.loads(text)["blocks"]
        except (KeyError, IndexError, json.JSONDecodeError) as exc:
            raise OcrUnavailable("malformed_response", {"error": str(exc)}) from exc
        return [
            RecognizedLine(
                text=b.get("text", ""),
                confidence=float(b.get("confidence", 0.5)),
                source=SOURCE,
                flags=[] if b.get("block_type") != "uncertain" else ["marked_uncertain"],
            )
            for b in blocks
        ]
