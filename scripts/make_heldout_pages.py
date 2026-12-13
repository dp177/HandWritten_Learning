"""Draw the held-out note pages, with a different renderer path from the fixtures.

The fixture generator (`scripts/make_fixtures.py`) draws one kind of page: an
italic serif hand, cream ruled paper, a 34 px indent unit, one dash marker, a
52 px baseline rhythm and a heading 1.48 times body size. Measuring the layout
code on those pages and then on more pages drawn the same way would prove
nothing, so this script shares no drawing code and no constants with it.

What differs, and why each one matters:

* upright sans glyphs, not an italic serif - stroke height and glyph density
  change, and the classifier's size ratios were fitted on the other hand;
* tight leading (1.42 times the font size instead of a fixed 52 px rhythm) -
  descenders and ascenders nearly touch, which is where row banding breaks;
* four marker styles (dot, arrow, asterisk, "1)" and "ex)") - marker extent and
  width are the signals the bullet rule relies on;
* a 24 px indent unit, so the indent-level arithmetic is tested against a
  different page scale;
* one page with no ruled lines at all and one with a margin column of small
  annotations - real notes have both, and neither was in the fixture;
* a 1100 x 1500 page, heavier speckle and a wider rotation range.

Ground truth is recorded the same way the fixtures record it: every line's text,
box and block type, so line detection and block typing are both measurable
without a recogniser reading a single glyph.
"""
from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "fixtures" / "heldout" / "pages"

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
]

W, H = 1100, 1500
LEFT = 84
INDENT_UNIT = 24
SIZES = {"heading": 34, "subheading": 26, "body": 21, "margin": 15}
MARKERS = {
    "dot": "\u2022 ",
    "arrow": "> ",
    "asterisk": "* ",
    "numbered": "1) ",
    "example": "ex) ",
    "dash": "- ",
}

# Each page: paper, marker set, and the lines. Block types use the same
# vocabulary as the fixtures so the two sets are comparable.
PAGES = [
    {
        "page_id": "h01",
        "paper": "ruled",
        "marker": "dot",
        "lines": [
            ("heading", 0, "2.1 Arrays and Lists"),
            ("bullet", 0, "array = contiguous block of same-size slots"),
            ("bullet", 0, "address of slot i = base + i * width"),
            ("bullet", 0, "read or write one slot costs O(1)"),
            ("subheading", 0, "insert and delete"),
            ("bullet", 0, "insert at the front shifts every later slot"),
            ("bullet", 0, "insert at the end is O(1) while space remains"),
            ("example", 0, "shift of 8 slots costs 8 moves"),
        ],
    },
    {
        "page_id": "h02",
        "paper": "plain",
        "marker": "asterisk",
        "lines": [
            ("bullet", 0, "queue keeps head and tail indexes"),
            ("bullet", 0, "dequeue moves the head, not the elements"),
            ("numbered", 0, "wrap the tail index modulo capacity"),
            ("numbered", 0, "grow by doubling when the ring is full"),
            ("symbol", 0, "T(n) = T(n-1) + O(1)"),
            ("prose", 0, "amortised cost per enqueue stays constant"),
            ("bullet", 0, "stack is the same ring used from one end"),
        ],
    },
    {
        "page_id": "h03",
        "paper": "ruled",
        "marker": "arrow",
        "margin": True,
        "lines": [
            ("heading", 0, "2.3 Recursion"),
            ("subheading", 0, "base case"),
            ("bullet", 1, "every path must reach a case that stops"),
            ("bullet", 1, "missing base case overflows the call stack"),
            ("subheading", 0, "cost"),
            ("bullet", 1, "depth d needs d frames of space"),
            ("example", 0, "factorial(5) nests five frames"),
            ("prose", 0, "tail calls could reuse the frame but most languages do not"),
        ],
        "margin_notes": [
            "asked in tut",
            "check p.41",
            "exam?",
        ],
    },
    {
        "page_id": "h04",
        "paper": "plain",
        "marker": "dash",
        "lines": [
            ("subheading", 0, "merge sort"),
            ("example", 0, "split, sort halves, merge back"),
            ("bullet", 0, "log n levels with an O(n) merge on each"),
            ("bullet", 0, "stable, but it needs O(n) extra space"),
            ("symbol", 0, "T(n) = 2T(n/2) + Theta(n)"),
            ("uncertain", 0, "is the merge in place?"),
            ("prose", 0, "revision: compare with quicksort next week"),
        ],
    },
]


def pick_font() -> str:
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            return path
    raise SystemExit("no upright sans font found")


def _paper(draw: ImageDraw.ImageDraw, kind: str, rng: random.Random) -> tuple[int, int, int]:
    if kind == "ruled":
        fill = (250, 250, 248)
        for y in range(130, H - 60, 44):
            draw.line([(50, y), (W - 50, y)], fill=(206, 214, 224), width=1)
        draw.line([(60, 40), (60, H - 40)], fill=(232, 190, 190), width=2)
        return fill
    fill = (255, 255, 255)
    # unruled paper still has a faint margin line in this student's notebook
    draw.line([(66, 40), (66, H - 40)], fill=(226, 226, 226), width=1)
    return fill


def render_page(spec: dict, rng: random.Random) -> tuple[Image.Image, list[dict]]:
    font_path = pick_font()
    img = Image.new("RGB", (W, H), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    fill = _paper(draw, spec["paper"], rng)

    y = 132
    truth: list[dict] = []
    marker_style = spec["marker"]
    for block_type, indent, text in spec["lines"]:
        size = SIZES["heading"] if block_type == "heading" else (
            SIZES["subheading"] if block_type == "subheading" else SIZES["body"]
        )
        if block_type == "symbol":
            size = SIZES["body"]
        font = ImageFont.truetype(font_path, size)
        marker = ""
        if block_type == "bullet":
            marker = MARKERS[marker_style]
        elif block_type == "numbered":
            marker = MARKERS["numbered"]
        elif block_type == "example":
            marker = MARKERS["example"]
        drawn = marker + text
        x = LEFT + indent * INDENT_UNIT + rng.randint(-2, 2)
        baseline = y + rng.randint(-2, 2)
        bbox = draw.textbbox((x, baseline), drawn, font=font)
        draw.text((x, baseline), drawn, font=font, fill=(30, 30, 40))
        if block_type == "uncertain":
            draw.line(
                [(bbox[2] + 6, bbox[1] + 5), (bbox[2] + 30, bbox[3] - 3), (bbox[2] + 16, bbox[1] + 1)],
                fill=(30, 30, 40),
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
        # tight leading: the next baseline sits 1.42 body sizes below this one
        y = bbox[3] + int(SIZES["body"] * 0.42) + (8 if block_type == "heading" else 0)
        if y > H - 200:
            break

    if spec.get("margin"):
        margin_font = ImageFont.truetype(font_path, SIZES["margin"])
        my = 190
        for note in spec["margin_notes"]:
            mb = draw.textbbox((W - 150, my), note, font=margin_font)
            draw.text((W - 150, my), note, font=margin_font, fill=(70, 90, 130))
            truth.append(
                {
                    "block_type": "margin",
                    "indent_level": 3,
                    "text": note,
                    "bbox": [mb[0], mb[1], mb[2], mb[3]],
                    "line_height": mb[3] - mb[1],
                    "margin": True,
                }
            )
            my += 46

    for _ in range(240):
        px, py = rng.randint(40, W - 40), rng.randint(40, H - 40)
        draw.point((px, py), fill=(110 + rng.randint(0, 70),) * 3)

    angle = rng.uniform(-2.4, 2.4)
    img = img.rotate(angle, resample=Image.BICUBIC, fillcolor=fill)
    return img, truth


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    made = []
    for i, spec in enumerate(PAGES):
        rng = random.Random(7000 + i)
        img, truth = render_page(spec, rng)
        png = OUT / f"{spec['page_id']}.png"
        img.save(png)
        payload = {
            "page_id": spec["page_id"],
            "section_hint": None,
            "synthetic": True,
            "generator": "scripts/make_heldout_pages.py",
            "paper": spec["paper"],
            "marker": spec["marker"],
            "margin_notes": bool(spec.get("margin")),
            "lines": truth,
            "sha256": hashlib.sha256(png.read_bytes()).hexdigest(),
        }
        (OUT / f"{spec['page_id']}.json").write_text(json.dumps(payload, indent=2) + "\n")
        made.append({"page_id": spec["page_id"], "png": png.name, "lines": len(truth)})

    manifest = {
        "synthetic": True,
        "provenance": (
            "Drawn by scripts/make_heldout_pages.py with a different font family, leading, "
            "marker set, indent unit, paper and page size from the fixture pages. Authored "
            "here; no real notebook page is used."
        ),
        "renderer": "scripts/make_heldout_pages.py",
        "differs_from_fixtures": [
            "upright sans glyphs instead of an italic serif hand",
            "leading of 1.42 body sizes instead of a fixed 52 px rhythm",
            "dot, arrow, asterisk, dash, 1) and ex) markers instead of one dash",
            "24 px indent unit instead of 34",
            "unruled paper and a margin-note column",
            "1100 x 1500 page, heavier speckle, wider rotation",
        ],
        "pages": made,
    }
    (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest["pages"], indent=2))


if __name__ == "__main__":
    main()
