"""Draw a fourth note-page set, from a fourth renderer, to be measured once.

The first three sets have all been looked at: one was fitted to, one took two
rounds of fixes, and one named the marker defect. A number measured on any of
them now says "did the fix hold", not "does this generalise". This set is drawn
under assumptions none of the earlier generators used, and it is measured once,
for the connected-component marker rule, and reported as it comes out.

What is different here:

* a serif typewriter hand instead of a condensed sans, a normal sans or an
  italic serif;
* ruled paper, so every line sits on a rule and the rule itself is ink;
* tight leading, 1.25 body sizes, where the third set was loose at 1.6;
* markers "x ", "1)" and "eg ", none of which appear in the other three sets;
* a 1000 x 1400 page, a 24 px indent unit, and a page number in the corner.

Nothing here is tuned against. If the component rule loses on this set, that is
the finding and it gets reported with the number.
"""
from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "fixtures" / "fourth" / "pages"

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
    "/usr/share/fonts/truetype/liberation2/LiberationSerif-Regular.ttf",
]

W, H = 1000, 1400
LEFT = 70
INDENT_UNIT = 24
RULE_TOP, RULE_GAP = 120, 34
SIZES = {"heading": 34, "subheading": 26, "body": 21}
MARKERS = {"bullet": "x ", "numbered": "1) ", "example": "eg ", "dash": "- "}

PAGES = [
    {
        "page_id": "f01",
        "lines": [
            ("heading", 0, "4.1 Greedy scheduling"),
            ("bullet", 0, "sort jobs by finishing time, then take each one that fits"),
            ("bullet", 0, "the exchange argument is what makes the sort provable"),
            ("subheading", 0, "why the earliest finish wins"),
            ("numbered", 0, "the first job that ends leaves the most room after it"),
            ("numbered", 0, "swapping it for a later job cannot free more room"),
            ("example", 0, "eg three jobs in one room finish in two slots"),
        ],
    },
    {
        "page_id": "f02",
        "lines": [
            ("subheading", 0, "interval partitioning"),
            ("bullet", 0, "the depth of the overlap is the number of rooms needed"),
            ("bullet", 0, "greedy never opens a room it does not have to"),
            ("symbol", 0, "rooms = max overlap at any point"),
            ("prose", 0, "the lower bound is a counting argument, not a construction"),
            ("example", 0, "eg five lectures overlapping at noon need five rooms"),
        ],
    },
    {
        "page_id": "f03",
        "lines": [
            ("heading", 0, "4.2 Shortest paths"),
            ("bullet", 0, "dijkstra settles the nearest unsettled vertex each round"),
            ("bullet", 0, "negative edges break the settling argument"),
            ("subheading", 0, "bellman ford"),
            ("bullet", 0, "relax every edge, n minus one times"),
            ("uncertain", 0, "is the exam asking for the proof or just the bound?"),
            ("prose", 0, "the bound follows from the longest simple path length"),
        ],
    },
    {
        "page_id": "f04",
        "lines": [
            ("bullet", 0, "spanning tree keeps every vertex and no cycles"),
            ("bullet", 0, "prim grows one tree, kruskal grows a forest"),
            ("subheading", 0, "cut property"),
            ("bullet", 0, "the lightest edge across a cut is in some minimum tree"),
            ("example", 0, "eg ties give more than one minimum tree"),
            ("prose", 0, "kruskal needs a union find to avoid cycles"),
        ],
    },
]


def pick_font() -> str:
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            return path
    raise SystemExit("no serif font found")


def render_page(spec: dict, rng: random.Random) -> tuple[Image.Image, list[dict]]:
    font_path = pick_font()
    img = Image.new("RGB", (W, H), (250, 249, 245))
    draw = ImageDraw.Draw(img)

    # Ruled paper: a line every RULE_GAP px, faint but real ink.
    for y in range(RULE_TOP, H - 60, RULE_GAP):
        draw.line([(40, y), (W - 40, y)], fill=(196, 200, 205), width=1)
    draw.text((W - 120, 40), f"page {rng.randint(11, 40)}", font=ImageFont.truetype(font_path, 15), fill=(120, 124, 130))

    y = RULE_TOP + 6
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
        draw.text((x, y), drawn, font=font, fill=(28, 28, 32))
        if block_type == "uncertain":
            draw.line([(bbox[2] + 6, bbox[1] + 3), (bbox[2] + 26, bbox[3] - 1)], fill=(28, 28, 32), width=2)
        truth.append(
            {
                "block_type": block_type,
                "indent_level": indent,
                "text": text,
                "bbox": [bbox[0], bbox[1], bbox[2], bbox[3]],
                "line_height": bbox[3] - bbox[1],
            }
        )
        # Tight leading: the next baseline sits 1.25 body sizes below this one.
        y = bbox[3] + int(SIZES["body"] * 0.25) + (14 if block_type == "heading" else 0)

    for _ in range(70):
        px, py = rng.randint(30, W - 30), rng.randint(30, H - 30)
        draw.point((px, py), fill=(140 + rng.randint(0, 70),) * 3)
    angle = rng.uniform(-0.8, 0.8)
    img = img.rotate(angle, resample=Image.BICUBIC, fillcolor=(250, 249, 245))
    return img, truth


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    made = []
    for i, spec in enumerate(PAGES):
        rng = random.Random(4100 + i)
        img, truth = render_page(spec, rng)
        png = OUT / f"{spec['page_id']}.png"
        img.save(png)
        payload = {
            "page_id": spec["page_id"],
            "section_hint": None,
            "synthetic": True,
            "generator": "scripts/make_fourth_pages.py",
            "paper": "ruled",
            "marker": "x, 1), eg",
            "lines": truth,
            "sha256": hashlib.sha256(png.read_bytes()).hexdigest(),
        }
        (OUT / f"{spec['page_id']}.json").write_text(json.dumps(payload, indent=2) + "\n")
        made.append({"page_id": spec["page_id"], "png": png.name, "lines": len(truth)})

    manifest = {
        "synthetic": True,
        "provenance": (
            "Drawn by scripts/make_fourth_pages.py. A fourth renderer, measured once and reported "
            "as it comes out; nothing is tuned against it. No real notebook page is used."
        ),
        "renderer": "scripts/make_fourth_pages.py",
        "differs_from_fixtures": [
            "serif typewriter glyphs instead of a condensed sans or italic serif",
            "ruled paper, so the rule is ink in every band's neighbourhood",
            "tight leading, 1.25 body sizes, where the third set was loose at 1.6",
            "x, 1) and eg markers, none of which appear in the other sets",
            "1000 x 1400 page, 24 px indent unit, a page number in the corner",
        ],
        "pages": made,
    }
    (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest["pages"], indent=2))


if __name__ == "__main__":
    main()
