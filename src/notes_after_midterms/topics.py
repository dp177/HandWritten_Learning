"""Topic-level depth: what the earlier notes actually spent space on.

The measurement used to be one signal per textbook section, because a note page
carries one section hint and every block on that page inherited it. Twelve
labelled topics sit on three sections, so a section-level predictor cannot beat
8 of 12 on those labels however its weights are set: the labels disagree with
each other inside a section.

This module measures at the unit the notes themselves mark. A written heading
opens a section node; a subheading opens a child topic node that owns the blocks
under it until the next subheading or heading. Both levels keep four features
with equal weights: page equivalents, nested subheading depth, worked examples
and free-standing commentary.

Two rules keep the number honest:

* each feature is normalised inside its own level, because a section covering two
  pages is not comparable with a topic covering two lines;
* bands come from this student's own distribution, not a constant. The bottom
  third of the earlier nodes is brief, the middle third standard, the top third
  deep, which is what "spend space the way my earlier notes did" can actually
  mean. ``band_from_tercile`` is also what every baseline uses, so the model and
  the baselines differ in their inputs, never in their cut points.

Nothing here is a claim about the teacher's intentions or about what will be
examined. It is a measurement of what was written down.
"""
from __future__ import annotations

import re
from collections import defaultdict

from .config import BAND_ORDER, EMPHASIS_WEIGHTS
from .models import NoteBlock, TopicSignal, stable_id

FEATURES = ["page_equivalents", "subheading_depth", "worked_examples", "digressions"]

_STOPWORDS = {
    "and", "the", "of", "a", "an", "in", "to", "for", "on", "with", "cost",
    "growth", "applications", "application", "case", "cases",
}

_HEADING_NUMBER = re.compile(r"^\s*(\d+(?:\.\d+)*)\s*")


def _singular(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def tokens(text: str) -> set[str]:
    """Lowercase word tokens, singularised, without the fixture's filler words."""
    words = re.findall(r"[A-Za-z]+", text.lower())
    return {_singular(w) for w in words if w not in _STOPWORDS and len(w) > 2}


def _shares_prefix(a: str, b: str) -> bool:
    """Two words name the same thing when one is a long prefix of the other (insert / insertion)."""
    if a == b:
        return True
    short, long = (a, b) if len(a) <= len(b) else (b, a)
    return len(short) >= 4 and long.startswith(short)


def _hits(want: set[str], have: set[str]) -> int:
    return sum(1 for w in want if any(_shares_prefix(w, h) for h in have))


def _section_from_heading(text: str) -> str | None:
    match = _HEADING_NUMBER.match(text)
    return match.group(1) if match else None


def _label_from_heading(text: str) -> str:
    return _HEADING_NUMBER.sub("", text).strip() or text.strip()


def segment_topics(
    blocks: list[NoteBlock],
    hints: dict[str, str],
    section_titles: dict[str, str],
) -> list[TopicSignal]:
    """Group blocks into a section node and the child topic nodes its subheadings open.

    The block types come from geometry and are wrong on 5 of the 46 fixture lines,
    so the structure is not read off a single block type:

    * a numbered heading ("2.1 Arrays & Lists") opens or confirms the section node;
    * any other heading or subheading opens a child topic node under the section
      that page belongs to, because this student numbers sections and never
      writes a second unnumbered section;
    * a page with no heading at all keeps its blocks on the section node itself,
      which is how the revision page and the opening lines of 2.1 are handled;
    * child topics restart on each page, so a subheading on a new page is a new
      topic rather than a continuation of the last one.

    A section node's features count everything under it, including its children:
    that is the space the section got. Its own blocks are kept separately so a
    topic name can be matched against a section without matching all its
    children's words.
    """
    page_totals: dict[str, int] = defaultdict(int)
    for b in blocks:
        page_totals[b.page_id] += 1

    sections: dict[str, dict] = {}
    order: list[str] = []
    open_topic: dict | None = None
    page = None

    for b in blocks:
        if b.page_id != page:
            page = b.page_id
            open_topic = None
        numbered = _section_from_heading(b.effective_text) if b.block_type == "heading" else None
        section_id = numbered or hints.get(b.page_id) or "unassigned"
        if section_id not in sections:
            label = section_titles.get(section_id) or section_id
            sections[section_id] = {
                "label": label,
                "section_id": section_id,
                "level": "section",
                "topic_id": stable_id("top", "section", section_id, "", label),
                "blocks": [],
                "children": [],
            }
            order.append(section_id)
        node = sections[section_id]

        if b.block_type == "heading" and numbered:
            node["label"] = _label_from_heading(b.effective_text) or node["label"]
            node["blocks"].append(b)
            open_topic = None
            continue
        if b.block_type in ("heading", "subheading"):
            topic = {
                "label": b.effective_text.strip(),
                "section_id": section_id,
                "level": "topic",
                "topic_id": stable_id("top", "topic", section_id, node["label"], b.effective_text.strip()),
                "blocks": [b],
                "children": [],
                "parent": node,
            }
            node["children"].append(topic)
            open_topic = topic
            continue
        (open_topic or node)["blocks"].append(b)

    nodes: list[dict] = []
    for section_id in order:
        node = sections[section_id]
        nodes.append(node)
        nodes.extend(node["children"])

    signals: list[TopicSignal] = []
    for node in nodes:
        own = node["blocks"]
        parent = node.get("parent")
        children = node.get("children") or []
        everything = list(own) + [b for child in children for b in child["blocks"]]
        feats = _features(everything if node["level"] == "section" else own, page_totals)
        signals.append(
            TopicSignal(
                topic_id=node["topic_id"],
                label=node["label"],
                section_id=node["section_id"],
                features=dict(feats),
                raw={
                    "level": node["level"],
                    "parent_label": parent["label"] if parent else None,
                    "block_count": len(everything if node["level"] == "section" else own),
                    "own_block_ids": [b.block_id for b in own],
                    "child_labels": [c["label"] for c in children],
                },
                band="unknown",
                band_reason="",
                support=len({b.page_id for b in everything}),
                status="observed" if everything else "unknown",
                notebook_page_ids=sorted({b.page_id for b in everything}),
                level=node["level"],
                parent_id=parent["topic_id"] if parent else None,
                block_ids=[b.block_id for b in everything],
            )
        )
    return signals


def _features(blocks: list[NoteBlock], page_totals: dict[str, int]) -> dict[str, float]:
    pages = sorted({b.page_id for b in blocks})
    share = 0.0
    for page in pages:
        on_page = sum(1 for b in blocks if b.page_id == page)
        share += on_page / max(1, page_totals[page])
    subheadings = [b for b in blocks if b.block_type == "subheading"]
    return {
        "page_equivalents": round(share, 3),
        "subheading_depth": float(max([b.indent_level for b in subheadings], default=0) + (1 if subheadings else 0)),
        "worked_examples": float(sum(1 for b in blocks if b.block_type == "example")),
        "digressions": float(sum(1 for b in blocks if b.block_type == "prose")),
    }


def measure_topic_tree(
    blocks: list[NoteBlock],
    hints: dict[str, str],
    section_titles: dict[str, str],
) -> list[TopicSignal]:
    """Score every section node and child topic node, then band them by distribution."""
    nodes = segment_topics(blocks, hints, section_titles)
    if not nodes:
        return []

    for level in ("section", "topic"):
        group = [n for n in nodes if n.level == level]
        if not group:
            continue
        for feature in FEATURES:
            column = [n.features[feature] for n in group]
            lo, hi = min(column), max(column)
            for n in group:
                value = n.features[feature]
                n.features[f"norm_{feature}"] = 0.0 if hi - lo == 0 else round((value - lo) / (hi - lo), 4)
        for n in group:
            n.features["score"] = round(
                sum(EMPHASIS_WEIGHTS[f] * n.features[f"norm_{f}"] for f in FEATURES), 4
            )

    bands = band_from_tercile({n.topic_id: n.features["score"] for n in nodes})
    for n in nodes:
        n.band = bands.get(n.topic_id, "standard")
        n.band_reason = (
            f"{n.band}: score {n.features['score']:.2f} of 1.00 in the {n.level} population, "
            f"from page equivalents {n.features['page_equivalents']}, "
            f"{int(n.features['worked_examples'])} worked example(s), "
            f"subheading depth {int(n.features['subheading_depth'])}, "
            f"{int(n.features['digressions'])} free-standing line(s) on pages "
            f"{', '.join(n.notebook_page_ids)}"
        )

    nodes.sort(key=lambda n: (0 if n.level == "section" else 1, n.section_id or "", n.label))
    _link_parents(nodes)
    return nodes


def _link_parents(nodes: list[TopicSignal]) -> None:
    """Point every child topic at its section node, so a later stage can walk up."""
    by_section = {n.section_id: n.topic_id for n in nodes if n.level == "section"}
    for n in nodes:
        if n.level == "topic":
            n.parent_id = by_section.get(n.section_id)


def band_from_tercile(values: dict[str, float]) -> dict[str, str]:
    """Band by this population's own terciles: bottom third brief, top third deep.

    Ties fall to ``standard``, so a population of identical scores is all
    standard rather than arbitrarily split.
    """
    if not values:
        return {}
    if len(set(values.values())) == 1:
        return {k: "standard" for k in values}
    ordered = sorted(values.items(), key=lambda kv: (kv[1], kv[0]))
    n = len(ordered)
    lo = ordered[n // 3][1]
    hi = ordered[n - 1 - n // 3][1]
    out: dict[str, str] = {}
    for key, value in values.items():
        if value < lo:
            out[key] = "brief"
        elif value > hi:
            out[key] = "deep"
        else:
            out[key] = "standard"
    return out


def band_from_threshold(score: float) -> str:
    """The fixed cut points this repository used before the distribution rule."""
    if score < 0.34:
        return "brief"
    if score < 0.67:
        return "standard"
    return "deep"


def band_for_topic(
    nodes: list[TopicSignal],
    label: str,
    section_id: str | None = None,
    blocks: dict[str, NoteBlock] | None = None,
) -> dict:
    """The band the earlier notes gave a named topic, or an abstention with a reason.

    A topic name is matched against the node's own label first (Jaccard overlap,
    so "tail recursion" does not win the name "recursion") and against the words
    of the blocks the node owns second. A name that matches nothing abstains: a
    topic the notes never wrote about has no measured depth, and inventing one
    would defeat the point of measuring.
    """
    want = tokens(label)
    pool = [n for n in nodes if n.status == "observed" and (section_id is None or n.section_id == section_id)]
    if not pool:
        pool = [n for n in nodes if n.status == "observed"]
    best: tuple[float, TopicSignal] | None = None
    for n in pool:
        node_label = tokens(n.label)
        union = want | node_label
        label_overlap = _hits(want, node_label) / len(union) if union else 0.0
        text_overlap = 0.0
        if blocks:
            own = n.raw.get("own_block_ids") or n.block_ids
            words = tokens(" ".join(blocks[b].effective_text for b in own if b in blocks))
            text_overlap = _hits(want, words) / max(1, len(want))
        exact = 0.5 if node_label == want else 0.0
        # A named topic belongs to the topic node that names it; the section is
        # the fallback for names that only the section carries.
        specific = 0.25 if n.level == "topic" else 0.0
        score = 3.0 * label_overlap + 0.5 * text_overlap + exact + specific
        # On an equal score the child topic wins: a named topic is more specific
        # than the section that contains it.
        if best is None or score > best[0] or (score == best[0] and n.level == "topic" and best[1].level != "topic"):
            best = (score, n)
    if best is None or best[0] <= 0.0:
        return {
            "status": "abstained",
            "topic_id": None,
            "node_label": None,
            "band": None,
            "score": 0.0,
            "reason": f"no earlier node names or describes '{label}'"
            + (f" in section {section_id}" if section_id else ""),
        }
    score, node = best
    return {
        "status": "observed",
        "topic_id": node.topic_id,
        "node_label": node.label,
        "node_level": node.level,
        "band": node.band,
        "score": round(score, 3),
        "reason": f"matched node '{node.label}' ({node.level}, section {node.section_id})",
    }


def section_bands(nodes: list[TopicSignal]) -> dict[str, str]:
    """One band per section, for the comparison against the old granularity."""
    out: dict[str, str] = {}
    for n in nodes:
        if n.level == "section" and n.section_id:
            out.setdefault(n.section_id, n.band)
    return out


def bands_in_order(bands: dict[str, str]) -> list[str]:
    return sorted(bands.values(), key=lambda b: BAND_ORDER.index(b) if b in BAND_ORDER else 1)
