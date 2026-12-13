"""Draw a third note-page set, from a third renderer, to be measured once.

The second set has now been used for two rounds of fixes, so a number measured on
it is a regression number, not a hold-out. This script draws a third set under
assumptions neither earlier generator used:

* a condensed sans hand instead of an italic serif or a normal sans;
* leading of 1.6 body sizes, looser than either earlier set, so lines sit further
  apart and the whitespace signal has something real to read;
* markers "o", "=>" and "(a)", none of which appear in the other two sets;
* a 1200 x 1600 page, a 30 px indent unit, no ruled lines and no margin rule;
* an underlined heading, because the underline detector is in the code and has
  almost never fired on the other sets.

The set is measured once and reported as it comes out. Tuning against it would
turn it into a third training set, which is the thing this whole exercise exists
to avoid.
"""
from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "fixtures" / "third" / "pages"

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/liberation/LiberationSansNarrow-Regular.ttf",
    "/usr/share/fonts/truetype/liberation2/LiberationSansNarrow-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf",
]

W, H = 1200, 1600
LEFT = 96
INDENT_UNIT = 30
SIZES = {"heading": 36, "subheading": 27, "body": 22}
MARKERS = {"bullet": "o ", "numbered": "(a) ", "example": "=> ", "dash": "- "}

PAGES = [
    {
        "page_id": "t01",
        "underline_heading": True,
        "lines": [
            ("heading", 0, "3.2 Binary search trees"),
            ("bullet", 0, "every node keeps keys smaller on the left, larger on the right"),
            ("bullet", 0, "an in-order walk therefore visits keys in sorted order"),
            ("subheading", 0, "search cost"),
            ("bullet", 0, "cost is the height of the tree, so a skewed tree costs n"),
            ("example", 0, "=> twelve keys inserted in order give a chain of twelve"),
        ],
    },
    {
        "page_id": "t02",
        "lines": [
            ("subheading", 0, "avl balance"),
            ("bullet", 0, "balance factor = height(left) - height(right)"),
            ("bullet", 0, "a factor of plus or minus two needs a rotation"),
            ("numbered", 0, "single rotation when the heavy side is outer"),
            ("numbered", 0, "double rotation when the heavy side is inner"),
            ("symbol", 0, "h <= 1.44 log2(n+2) - 0.33"),
            ("prose", 0, "the bound is what makes lookup logarithmic in the worst case"),
        ],
    },
    {
        "page_id": "t03",
        "lines": [
            ("bullet", 0, "hash function maps a key to a bucket index"),
            ("bullet", 0, "collisions are resolved by chaining or by probing"),
            ("subheading", 0, "load factor"),
            ("bullet", 0, "load factor = entries / buckets"),
            ("example", 0, "resizing at 0.75 costs one amortised copy per entry"),
            ("prose", 0, "worst case stays linear if every key collides"),
            ("uncertain", 0, "does the course want open addressing or chaining?"),
        ],
    },
]


def pick_font() -> str:
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            return path
    raise SystemExit("no condensed sans font found")


def render_page(spec: dict, rng: random.Random) -> tuple[Image.Image, list[dict]]:
    font_path = pick_font()
    img = Image.new("RGB", (W, H), (253, 253, 251))
    draw = ImageDraw.Draw(img)

    y = 150
    truth: list[dict] = []
    for block_type, indent, text in spec["lines"]:
        size = SIZES["heading"] if block_type == "heading" else (
            SIZES["subheading"] if block_type == "subheading" else SIZES["body"]
        )
        font = ImageFont.truetype(font_path, size)
        marker = MARKERS.get(block_type, "")
        drawn = marker + text
        x = LEFT + indent * INDENT_UNIT + rng.randint(-1, 1)
        baseline = y + rng.randint(-1, 1)
        bbox = draw.textbbox((x, baseline), drawn, font=font)
        draw.text((x, baseline), drawn, font=font, fill=(24, 26, 32))
        if block_type == "heading" and spec.get("underline_heading"):
            draw.line([(bbox[0], bbox[3] + 3), (bbox[2], bbox[3] + 3)], fill=(24, 26, 32), width=2)
        if block_type == "uncertain":
            draw.line([(bbox[2] + 7, bbox[1] + 4), (bbox[2] + 34, bbox[3] - 2)], fill=(24, 26, 32), width=2)
        truth.append(
            {
                "block_type": block_type,
                "indent_level": indent,
                "text": text,
                "bbox": [bbox[0], bbox[1], bbox[2], bbox[3]],
                "line_height": bbox[3] - bbox[1],
            }
        )
        # loose leading: 1.6 body sizes between one line's bottom and the next top
        y = bbox[3] + int(SIZES["body"] * 0.6) + (10 if block_type == "heading" else 0)

    for _ in range(90):
        px, py = rng.randint(40, W - 40), rng.randint(40, H - 40)
        draw.point((px, py), fill=(150 + rng.randint(0, 60),) * 3)
    angle = rng.uniform(-1.2, 1.2)
    img = img.rotate(angle, resample=Image.BICUBIC, fillcolor=(253, 253, 251))
    return img, truth


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    made = []
    for i, spec in enumerate(PAGES):
        rng = random.Random(9000 + i)
        img, truth = render_page(spec, rng)
        png = OUT / f"{spec['page_id']}.png"
        img.save(png)
        payload = {
            "page_id": spec["page_id"],
            "section_hint": None,
            "synthetic": True,
            "generator": "scripts/make_third_pages.py",
            "paper": "plain",
            "marker": "o, (a), =>",
            "lines": truth,
            "sha256": hashlib.sha256(png.read_bytes()).hexdigest(),
        }
        (OUT / f"{spec['page_id']}.json").write_text(json.dumps(payload, indent=2) + "\n")
        made.append({"page_id": spec["page_id"], "png": png.name, "lines": len(truth)})

    manifest = {
        "synthetic": True,
        "provenance": (
            "Drawn by scripts/make_third_pages.py. A third renderer, measured once and reported "
            "as it comes out; not tuned against. No real notebook page is used."
        ),
        "renderer": "scripts/make_third_pages.py",
        "differs_from_fixtures": [
            "condensed sans glyphs instead of an italic serif hand",
            "leading of 1.6 body sizes, looser than either earlier set",
            "o, (a) and => markers, none of which appear in the other sets",
            "1200 x 1600 page, 30 px indent unit, no ruled lines, no margin rule",
            "one underlined heading, so the underline detector has something to find",
        ],
        "pages": made,
    }
    (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest["pages"], indent=2))


if __name__ == "__main__":
    main()
