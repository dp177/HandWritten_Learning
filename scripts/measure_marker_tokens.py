"""Measure a marker-token recogniser: nearest template, held out by page.

The layout code cannot type numbered or example lines (D66: 1/20 over the four
independent sets) because a written marker is a short word in the same hand as the
text, and the pipeline never reads the character string. This script asks the next
question honestly and cheaply: if the margin crop is compared against templates of
known tokens, how often is the token right, and what does the template set cost?

Method:
  * every marked line on every page set contributes one crop, labelled with the
    token its generator actually drew (read from the generator's MARKERS table);
  * a crop is resampled to a fixed grid, so size does not decide the match;
  * each page is held out in turn, its templates built from the other pages only,
    and each crop is assigned the label of its nearest template;
  * two numbers come out: token accuracy, and block-type accuracy when the token is
    mapped to bullet, numbered or example.

Nothing here is wired into classify. It is a measurement of whether the recogniser
would work before it is allowed to change a published number.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from notes_after_midterms.ingest.ocr.layout import body_reference, classify, segment  # noqa: E402

GRID = 12

# What each generator draws for each block type. Kept here as data, because the
# label of a crop is the token the page shows, not the type the line is.
SETS = {
    "heldout/pages": {"bullet": "dot", "numbered": "1)", "example": "ex)"},
    "third/pages": {"bullet": "o", "numbered": "(a)", "example": "=>"},
    "fourth/pages": {"bullet": "x", "numbered": "1)", "example": "eg"},
    "fifth/pages": {"bullet": "o", "numbered": "(a)", "example": "e.g."},
}

# Which block type a token belongs to. A recogniser that names the token still has
# to know what the token means; this table is that knowledge.
TOKEN_TYPE = {
    "dot": "bullet", "o": "bullet", "x": "bullet",
    "1)": "numbered", "(a)": "numbered",
    "ex)": "example", "eg": "example", "e.g.": "example", "=>": "example",
}


def normalise(crop) -> np.ndarray:
    """Resample a boolean crop onto a fixed grid of ink densities."""
    if crop is None or crop.size == 0:
        return np.zeros((GRID, GRID))
    rows, cols = crop.shape
    row_idx = ((np.arange(GRID) + 0.5) * rows / GRID).astype(int).clip(0, rows - 1)
    col_idx = ((np.arange(GRID) + 0.5) * cols / GRID).astype(int).clip(0, cols - 1)
    return crop[np.ix_(row_idx, col_idx)].astype(float)


def collect() -> list[dict]:
    rows = []
    for subdir, tokens in SETS.items():
        page_dir = ROOT / "fixtures" / subdir
        manifest = json.loads((page_dir / "MANIFEST.json").read_text())
        for page in manifest["pages"]:
            page_id = page["page_id"]
            truth = json.loads((page_dir / f"{page_id}.json").read_text())["lines"]
            lines, _meta = segment(str(page_dir / page["png"]))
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
                if best is None or best_d > 42:
                    continue
                used.add(best)
                item = truth[best]
                token = tokens.get(item["block_type"])
                if token is None or not line.has_marker:
                    continue
                rows.append({"set": subdir, "page": f"{subdir}/{page_id}", "token": token,
                             "block_type": item["block_type"], "grid": normalise(line.marker_crop),
                             "shipped": classify(line, item["text"], body_reference(lines))})
    return rows


def main() -> None:
    rows = collect()
    pages = sorted({r["page"] for r in rows})
    print(f"crops: {len(rows)} over {len(pages)} pages; tokens: {sorted({r['token'] for r in rows})}")

    token_ok = type_ok = total = shipped_ok = 0
    confusions: dict[tuple[str, str], int] = {}
    per_page = []
    for held in pages:
        train = [r for r in rows if r["page"] != held]
        test = [r for r in rows if r["page"] == held]
        page_ok = page_type_ok = 0
        for r in test:
            best, best_d = None, 1e18
            for t in train:
                d = float(np.abs(t["grid"] - r["grid"]).sum())
                if d < best_d:
                    best, best_d = t, d
            token_ok += best["token"] == r["token"]
            shipped_ok += r["shipped"] == r["block_type"]
            key = (r["token"], best["token"])
            confusions[key] = confusions.get(key, 0) + 1
            type_ok += TOKEN_TYPE[best["token"]] == r["block_type"]
            page_ok += best["token"] == r["token"]
            page_type_ok += TOKEN_TYPE[best["token"]] == r["block_type"]
            total += 1
        per_page.append({"page": held, "lines": len(test), "token": page_ok, "type": page_type_ok})

    print("\nper page (held out), token and block-type accuracy")
    for p in per_page:
        print(f"  {p['page']:24} {p['token']}/{p['lines']}  {p['type']}/{p['lines']}")
    print(f"\ntoken accuracy {token_ok}/{total} = {token_ok/total:.3f}")
    print(f"block type from token {type_ok}/{total} = {type_ok/total:.3f}")
    print(f"shipped classifier on the same {total} marked lines: {shipped_ok}/{total} = {shipped_ok/total:.3f}")
    wrong = [(f"{a} -> {b}", n) for (a, b), n in sorted(confusions.items(), key=lambda kv: -kv[1]) if a != b]
    print("token confusions:", wrong)
    print(f"templates needed: {len({r['token'] for r in rows})} tokens, "
          f"{len({(r['token'], r['set']) for r in rows})} token-and-hand combinations")

    out = ROOT / "runs" / "marker-tokens.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"per_page": per_page, "token_ok": token_ok, "type_ok": type_ok,
                               "total": total}, indent=2) + "\n")


if __name__ == "__main__":
    main()
