"""Fixture-only recogniser.

It supplies the characters for the synthetic note pages from the ground-truth
sidecar written by `scripts/make_fixtures.py`, matching each detected line box to
its recorded line. It exists so the pipeline, the verifier and the harness can be
exercised without sending a page anywhere and without a model.

It does not read glyphs, and every block it produces is stamped
`ocr_source=synthetic-sidecar`. Extraction accuracy measured on its output is not
OCR accuracy, and the harness reports it that way.

`noise_rate` corrupts a deterministic fraction of characters so the character
error rate machinery can be tested against a known amount of damage.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

from .base import Recognizer, RecognizedLine

SOURCE = "synthetic-sidecar"


class SyntheticSidecarRecognizer(Recognizer):
    name = SOURCE
    reads_pixels = False

    def __init__(self, noise_rate: float = 0.0, sidecar_dir: str | Path | None = None) -> None:
        self.noise_rate = noise_rate
        self.sidecar_dir = Path(sidecar_dir) if sidecar_dir else None

    def _sidecar(self, image_path: str) -> dict | None:
        img = Path(image_path)
        cands = [self.sidecar_dir / f"{img.stem}.json"] if self.sidecar_dir else [img.with_suffix(".json")]
        for cand in cands:
            if cand.exists():
                return json.loads(cand.read_text())
        return None

    def _corrupt(self, text: str, page_id: str) -> str:
        if self.noise_rate <= 0 or not text:
            return text
        rng = random.Random(f"noise::{page_id}::{text[:12]}")
        chars = list(text)
        for i, ch in enumerate(chars):
            if ch.isspace():
                continue
            if rng.random() < self.noise_rate:
                chars[i] = rng.choice("abcdefghijklmnopqrstuvwxyz0123456789.,")
        return "".join(chars)

    def recognize(self, image_path: str, lines: list, page_meta: dict | None = None) -> list[RecognizedLine]:
        side = self._sidecar(image_path)
        if side is None:
            return [RecognizedLine("", 0.0, SOURCE, ["no_sidecar"]) for _ in lines]
        truth = side.get("lines", [])
        page_id = side.get("page_id", Path(image_path).stem)
        used: set[int] = set()
        out: list[RecognizedLine] = []
        for line in lines:
            cy = (line.top + line.bottom) / 2.0
            best, best_d = None, 1e9
            for idx, item in enumerate(truth):
                if idx in used:
                    continue
                b = item.get("bbox") or [0, 0, 0, 0]
                ty = (b[1] + b[3]) / 2.0
                d = abs(ty - cy)
                if d < best_d:
                    best, best_d = idx, d
            if best is None or best_d > 42:
                out.append(RecognizedLine("", 0.0, SOURCE, ["unmatched_line"]))
                continue
            used.add(best)
            item = truth[best]
            text = self._corrupt(item["text"], page_id)
            flags = []
            if item.get("block_type") == "uncertain":
                flags.append("marked_uncertain")
            conf = 0.9 if not flags else 0.55
            out.append(RecognizedLine(text, conf, SOURCE, flags))
        return out
