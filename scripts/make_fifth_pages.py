"""Draw a fifth note-page set, from a fifth renderer, to be measured once.

Every earlier set has now been looked at: the first was fitted to, the second took
two rounds of fixes, the third named the marker defect, and the fourth is where the
first-word rule came from. A block-typing number measured on any of them says "did
the last fix hold", not "does this generalise". This set is drawn under assumptions
none of the four earlier generators used, and it is measured once, as it comes out.

What is different here:

* a monospace hand instead of a condensed sans, a normal sans, an italic serif or a
  serif typewriter;
* plain paper with a single vertical margin rule and no horizontal rules, so the only
  long thin ink on the page is vertical;
* markers "o ", "(a) " and "e.g. ", none of which appear in the other four sets, and
  a two-glyph bullet that is a letter;
* a 40 px indent unit, the widest of the five sets;
* a 900 x 1250 page with a one-line header at the top.

Nothing here is tuned against. Whatever number comes out is the finding.
"""
from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "fixtures" / "fifth" / "pages"

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
]

W, H = 900, 1250
LEFT = 95
INDENT_UNIT = 40
FIRST_BASELINE = 130
SIZES = {"heading": 30, "subheading": 24, "body": 19}
MARKERS = {"bullet": "o ", "numbered": "(a) ", "example": "e.g. ", "dash": "- "}
LEADING = 1.55

PAGES = [
    {
        "page_id": "v01",
        "lines": [
            ("heading", 0, "5.1 Hashing"),
            ("bullet", 0, "hash function maps a key to a bucket index"),
            ("bullet", 0, "collisions are resolved by chaining or by open addressing"),
            ("subheading", 0, "load factor"),
            ("symbol", 0, "load factor = entries / buckets"),
            ("numbered", 0, "resizing at 0.75 costs one amortised copy per insert"),
            ("prose", 0, "the cost is paid once and spread over the inserts before it"),
            ("example", 0, "e.g. twelve keys in eight buckets leave four collisions"),
        ],
    },
    {
        "page_id": "v02",
        "lines": [
            ("heading", 0, "5.2 Open addressing"),
            ("bullet", 0, "probing walks the table until it finds a free slot"),
            ("numbered", 0, "linear probing clusters once the table is half full"),
            ("numbered", 0, "double hashing breaks the cluster at the cost of a second hash"),
            ("subheading", 0, "deletion"),
            ("bullet", 0, "a deleted slot needs a tombstone or the probe chain breaks"),
            ("uncertain", 0, "does the exam want tombstones or rehashing?"),
            ("prose", 0, "rehashing sidesteps tombstones by rebuilding the table"),
        ],
    },
    {
        "page_id": "v03",
        "lines": [
            ("heading", 0, "5.3 Amortised analysis"),
            ("bullet", 0, "the accounting method charges each operation up front"),
            ("bullet", 0, "the potential method stores the credit in the structure"),
            ("symbol", 0, "T(n) = 3n + 2 log n"),
            ("prose", 0, "the bound holds for any sequence, not only for the worst one"),
            ("example", 0, "e.g. a growable array doubles at 1, 2, 4, 8 slots"),
            ("numbered", 0, "sum the copy costs and divide by the number of inserts"),
        ],
    },
]


def pick_font() -> str:
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            return path
    raise SystemExit("no monospace font found")


def render_page(spec: dict, rng: random.Random) -> tuple[Image.Image, list[dict]]:
    font_path = pick_font()
    img = Image.new("RGB", (W, H), (253, 253, 251))
    draw = ImageDraw.Draw(img)

    # Plain paper with one vertical margin rule, and a header line at the top.
    draw.line([(LEFT - 26, 90), (LEFT - 26, H - 70)], fill=(170, 176, 186), width=1)
    draw.text((LEFT, 60), "algorithms, week 5", font=ImageFont.truetype(font_path, 15), fill=(120, 124, 130))

    y = FIRST_BASELINE
    truth: list[dict] = []
    for block_type, indent, text in spec["lines"]:
        size = SIZES["heading"] if block_type == "heading" else (
            SIZES["subheading"] if block_type == "subheading" else SIZES["body"]
        )
        font = ImageFont.truetype(font_path, size)
        marker = MARKERS.get(block_type, "")
        drawn = marker + text
        x = LEFT + indent * INDENT_UNIT + rng.randint(-1, 1)
        bbox = draw.textbbox((x, y), drawn, font=font)
        draw.text((x, y), drawn, font=font, fill=(30, 30, 36))
        if block_type == "uncertain":
            draw.line([(bbox[2] + 5, bbox[1] + 3), (bbox[2] + 24, bbox[3] - 1)], fill=(30, 30, 36), width=2)
        truth.append(
            {
                "block_type": block_type,
                "indent_level": indent,
                "text": text,
                "bbox": [bbox[0], bbox[1], bbox[2], bbox[3]],
                "line_height": bbox[3] - bbox[1],
            }
        )
        y = bbox[3] + int(SIZES["body"] * (LEADING - 1.0)) + (16 if block_type == "heading" else 0)

    for _ in range(50):
        px, py = rng.randint(30, W - 30), rng.randint(30, H - 30)
        draw.point((px, py), fill=(150 + rng.randint(0, 60),) * 3)
    angle = rng.uniform(-0.6, 0.6)
    img = img.rotate(angle, resample=Image.BICUBIC, fillcolor=(253, 253, 251))
    return img, truth


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    made = []
    for i, spec in enumerate(PAGES):
        rng = random.Random(5100 + i)
        img, truth = render_page(spec, rng)
        png = OUT / f"{spec['page_id']}.png"
        img.save(png)
        payload = {
            "page_id": spec["page_id"],
            "section_hint": None,
            "synthetic": True,
            "generator": "scripts/make_fifth_pages.py",
            "paper": "plain with a vertical margin rule",
            "marker": "o, (a), e.g.",
            "lines": truth,
            "sha256": hashlib.sha256(png.read_bytes()).hexdigest(),
        }
        (OUT / f"{spec['page_id']}.json").write_text(json.dumps(payload, indent=2) + "\n")
        made.append({"page_id": spec["page_id"], "png": png.name, "lines": len(truth)})

    manifest = {
        "synthetic": True,
        "provenance": (
            "Drawn by scripts/make_fifth_pages.py. A fifth renderer, measured once and reported as "
            "it comes out; nothing is tuned against it. No real notebook page is used."
        ),
        "renderer": "scripts/make_fifth_pages.py",
        "differs_from_fixtures": [
            "a monospace hand instead of a sans, italic serif or serif typewriter",
            "plain paper with one vertical margin rule and no horizontal rules",
            "o, (a) and e.g. markers, none of which appear in the other four sets",
            "40 px indent unit, the widest of the five sets",
            "900 x 1250 page with a header line",
        ],
        "pages": made,
    }
    (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest["pages"], indent=2))


if __name__ == "__main__":
    main()
