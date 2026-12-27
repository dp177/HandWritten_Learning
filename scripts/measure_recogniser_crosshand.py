"""Does a marker-token template table transfer to a hand it was not built from?

Round 42 wired the recogniser into classify with a table built from one renderer and
found no gain on the others, which is the question this script answers directly: build
the table from three hands, score the fourth, and repeat so every set is scored against
a table it did not contribute to. The number it reports is the one that matters for a
real notebook, which will be a hand no template was drawn from.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from notes_after_midterms.ingest.ocr.layout import body_reference, classify, segment  # noqa: E402
from notes_after_midterms.ingest.ocr.markers import MarkerTemplates, normalise  # noqa: E402

SETS = {
    "heldout/pages": {"bullet": "dot", "numbered": "1)", "example": "ex)"},
    "third/pages": {"bullet": "o", "numbered": "(a)", "example": "=>"},
    "fourth/pages": {"bullet": "x", "numbered": "1)", "example": "eg"},
    "fifth/pages": {"bullet": "o", "numbered": "(a)", "example": "e.g."},
}


def pages_of(subdir: str) -> list[dict]:
    page_dir = ROOT / "fixtures" / subdir
    manifest = json.loads((page_dir / "MANIFEST.json").read_text())
    out = []
    for page in manifest["pages"]:
        page_id = page["page_id"]
        truth = json.loads((page_dir / f"{page_id}.json").read_text())["lines"]
        lines, _meta = segment(str(page_dir / page["png"]))
        used: set[int] = set()
        matched = []
        for line in lines:
            cy = (line.top + line.bottom) / 2
            best, best_d = None, 1e9
            for idx, item in enumerate(truth):
                if idx in used:
                    continue
                ty = (item["bbox"][1] + item["bbox"][3]) / 2
                left, right = item["bbox"][0], item["bbox"][2]
                overlap = min(line.right, right) - max(line.left, left)
                if overlap < 0.5 * max(1, right - left):
                    continue
                if abs(ty - cy) < best_d:
                    best, best_d = idx, abs(ty - cy)
            if best is None or best_d > 42:
                continue
            used.add(best)
            matched.append((line, truth[best]))
        out.append({"page": f"{subdir}/{page_id}", "lines": matched})
    return out


def templates_from(subdirs: list[str], mode: str = "grid") -> MarkerTemplates:
    labelled = []
    for subdir in subdirs:
        tokens = SETS[subdir]
        for page in pages_of(subdir):
            for line, item in page["lines"]:
                token = tokens.get(item["block_type"])
                if token is None or not line.has_marker or line.marker_crop is None:
                    continue
                labelled.append((token, line.marker_crop))
    return MarkerTemplates.from_crops(labelled, mode=mode)


def score(subdir: str, templates: MarkerTemplates | None) -> tuple[int, int]:
    ok = total = 0
    for page in pages_of(subdir):
        lines = [l for l, _ in page["lines"]]
        body = body_reference(lines)
        for line, item in page["lines"]:
            total += 1
            predicted = classify(line, item["text"], body, templates=templates)
            ok += predicted == item["block_type"]
    return ok, total


def main() -> None:
    for mode in ["grid", "shape"]:
        print(f"== descriptor: {mode}")
        print(f"{'scored set':16}{'rules only':>14}{'with recogniser':>18}")
        totals = [0, 0]
        for subdir in SETS:
            others = [s for s in SETS if s != subdir]
            table = templates_from(others, mode=mode)
            base = score(subdir, None)
            with_rec = score(subdir, table)
            totals[0] += base[0]
            totals[1] += with_rec[0]
            spoke = sum(1 for page in pages_of(subdir) for line, _item in page["lines"]
                        if line.marker_crop is not None and table.block_type(line.marker_crop))
            print(f"{subdir:16}{base[0]:>7}/{base[1]:<6}{with_rec[0]:>10}/{with_rec[1]:<7}  spoke on {spoke} lines")
        print(f"all four sets: rules only {totals[0]}/102, with the recogniser {totals[1]}/102\n")


if __name__ == "__main__":
    main()
