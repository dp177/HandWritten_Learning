"""Build the marker-token template table from one page set.

The fourth renderer is the source: it uses "x", "1)" and "eg", which between them
cover a letter-shaped bullet, a numbered token and a written example token. Any other
page set can then be scored against templates it did not contribute to, which is what
makes the recogniser's numbers hold-out numbers rather than fitted ones.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from notes_after_midterms.ingest.ocr.layout import segment  # noqa: E402
from notes_after_midterms.ingest.ocr.markers import normalise  # noqa: E402

SOURCE = ROOT / "fixtures" / "fourth" / "pages"
TOKENS = {"bullet": "x", "numbered": "1)", "example": "eg"}
OUT = ROOT / "src" / "notes_after_midterms" / "ingest" / "ocr" / "marker_templates.json"


def main() -> None:
    manifest = json.loads((SOURCE / "MANIFEST.json").read_text())
    seen: dict[str, list] = {}
    for page in manifest["pages"]:
        page_id = page["page_id"]
        truth = json.loads((SOURCE / f"{page_id}.json").read_text())["lines"]
        lines, _meta = segment(str(SOURCE / page["png"]))
        used: set[int] = set()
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
            if best is None or best_d > 42 or not line.has_marker:
                continue
            used.add(best)
            token = TOKENS.get(truth[best]["block_type"])
            if token is None:
                continue
            seen.setdefault(token, []).append(normalise(line.marker_crop))

    templates = []
    for token, grids in sorted(seen.items()):
        stack = [g for g in grids]
        templates.append({"token": token, "count": len(stack),
                          "grid": [[round(v, 3) for v in row] for row in
                                   (sum(stack) / len(stack)).tolist()]})
    OUT.write_text(json.dumps({"source": "fixtures/fourth/pages", "templates": templates}, indent=1) + "\n")
    print(f"wrote {OUT} with {len(templates)} templates: " + ", ".join(f"{t['token']} x{t['count']}" for t in templates))


if __name__ == "__main__":
    main()
