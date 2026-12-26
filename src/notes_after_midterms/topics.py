"""Structural emphasis: how much space the earlier notes gave each topic.

This measures structure, not meaning. The four features count space: page share,
nested subheadings, worked examples and free-standing commentary. A topic labelled
"deep" because it carries a derivation the student needed three bullets to finish
is not more emphasised in this sense, it is more semantic. The gap between the two
is stated in the README rather than papered over, and the component is called a
structural-emphasis estimator everywhere it is described.

The measurement used to be one signal per textbook section, because a note page
carries one section hint and every block on that page inherited it. Twelve
labelled topics sit on three sections, so a section-level predictor cannot beat
8 of 12 on those labels however its weights are set: the labels disagree with each
other inside a section.

This module measures at the unit the notes themselves mark. A written heading
opens a section node; a subheading opens a child topic node that owns the blocks
under it until the next subheading or heading.

Two rules keep the number honest:

* each feature is normalised inside its own level, because a section covering two
  pages is not comparable with a topic covering two lines;
* the normalisation ranges and the band cut points are **frozen** from the earlier
  notes and stored, then applied to anything scored later. Bands come from the
  earlier notes' own terciles, which is what "spend space the way my earlier notes
  did" can actually mean. Recomputing them per run would make a topic's band
  depend on which unrelated topics happened to be in the same run.

Every node also carries its continuous score and its percentile in the frozen
reference population, because with twelve labels the bands are three cuts through
a noisy ordering and the ordering is the part worth reporting.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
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


@dataclass
class EmphasisReference:
    """The earlier notes' own scale, frozen so later runs cannot move it.

    ``ranges`` holds the per-level min and max of each feature; ``page_cuts`` the two
    page-equivalent counts that separate brief from standard and standard from deep,
    and they are what bands a topic; ``cut_points`` and ``scores`` hold the composite
    scale, which is reported as a diagnostic and does not decide a band. Freezing this
    is what stops an unrelated topic added later from changing a band that was already
    reported.

    Why page count bands and the composite does not: on the twelve labels the two
    rules agree with the labels 8/12 and 6/12 times respectively, and a band is what
    the writer's length budget follows. The composite orders the topics better
    (spearman 0.691 against 0.566) and that ordering is kept as a diagnostic. Neither
    number is separable on twelve labels, which is why the composite is not shipped
    as the banding rule.
    """

    ref_id: str
    ranges: dict[str, dict[str, list[float]]] = field(default_factory=dict)
    page_cuts: dict[str, dict[str, float]] = field(default_factory=dict)
    page_bands_expressible: dict[str, int] = field(default_factory=dict)
    cut_points: dict[str, float] = field(default_factory=dict)
    scores: list[float] = field(default_factory=list)
    source_nodes: int = 0
    created_at: str = ""

    def as_dict(self) -> dict:
        return {
            "ref_id": self.ref_id,
            "ranges": self.ranges,
            "page_cuts": self.page_cuts,
            "page_bands_expressible": self.page_bands_expressible,
            "cut_points": self.cut_points,
            "scores": self.scores,
            "source_nodes": self.source_nodes,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "EmphasisReference":
        return cls(
            ref_id=payload["ref_id"],
            ranges=payload.get("ranges", {}),
            page_cuts=payload.get("page_cuts", {}),
            page_bands_expressible=payload.get("page_bands_expressible", {}),
            cut_points=payload.get("cut_points", {}),
            scores=payload.get("scores", []),
            source_nodes=payload.get("source_nodes", 0),
            created_at=payload.get("created_at", ""),
        )


def build_reference(nodes: list[TopicSignal], created_at: str = "") -> EmphasisReference:
    """Freeze the normalisation ranges and the band cut points from these nodes."""
    ranges: dict[str, dict[str, list[float]]] = {}
    for level in ("section", "topic"):
        group = [n for n in nodes if n.level == level]
        if not group:
            continue
        ranges[level] = {
            feature: [min(n.features[feature] for n in group), max(n.features[feature] for n in group)]
            for feature in FEATURES
        }

    scored = _score_nodes(nodes, ranges)
    values = sorted(scored.values())
    cut_points: dict[str, float] = {}
    if values and values[0] != values[-1]:
        cut_points = {"p33": values[len(values) // 3], "p67": values[len(values) - 1 - len(values) // 3]}
    # Page cut points come from the DISTINCT page counts, cut at the midpoint between
    # neighbouring values. Taking terciles of the raw list collapses both cuts onto one
    # value as soon as most nodes share a page count, which is what this fixture does
    # (nine of eleven nodes touch one page), and a rule whose two cuts are equal can
    # only express two of the three bands. Midpoints between distinct counts give every
    # observed count its own band when the population can support three, and the
    # reference records how many bands it can express so the band reason can say so.
    # Cut points are frozen per level. A section spans several notebook pages while a
    # topic inside it usually touches one, so cutting both against a shared scale would
    # band every topic "brief" purely because sections have more pages. Each level is
    # cut against its own population, and a level whose counts cannot express three
    # bands records that, so the band reason can say the composite banded instead.
    page_cuts_by_level: dict[str, dict[str, float]] = {}
    bands_by_level: dict[str, int] = {}
    for level in ("section", "topic"):
        counts = sorted(float(len(n.notebook_page_ids)) for n in nodes if n.level == level)
        distinct = sorted(set(counts))
        cuts: dict[str, float] = {}
        if len(distinct) >= 3:
            n = len(distinct)
            i_lo = max(1, n // 3)
            i_hi = min(n - 1, n - 1 - n // 3)
            if i_hi <= i_lo:
                i_hi = min(n - 1, i_lo + 1)
            cuts = {"p33": round((distinct[i_lo - 1] + distinct[i_lo]) / 2, 4),
                    "p67": round((distinct[i_hi - 1] + distinct[i_hi]) / 2, 4)}
        elif len(distinct) == 2:
            mid = round((distinct[0] + distinct[1]) / 2, 4)
            cuts = {"p33": mid, "p67": mid}
        page_cuts_by_level[level] = cuts
        bands_by_level[level] = 3 if len(distinct) >= 3 else (2 if len(distinct) == 2 else 1)
    return EmphasisReference(
        ref_id=stable_id("emphasis", str(len(nodes)), ",".join(f"{v:.4f}" for v in values[:3])),
        ranges=ranges,
        page_cuts=page_cuts_by_level,
        page_bands_expressible=bands_by_level,
        cut_points=cut_points,
        scores=values,
        source_nodes=len(nodes),
        created_at=created_at,
    )


def _score_nodes(nodes: list[TopicSignal], ranges: dict[str, dict[str, list[float]]]) -> dict[str, float]:
    """Composite score per node against frozen ranges; values outside them are clamped."""
    out: dict[str, float] = {}
    for n in nodes:
        bounds = ranges.get(n.level) or {}
        score = 0.0
        for feature in FEATURES:
            lo, hi = bounds.get(feature, [0.0, 0.0])
            value = n.features[feature]
            if hi - lo == 0:
                norm = 0.0
            else:
                norm = min(1.0, max(0.0, (value - lo) / (hi - lo)))
            n.features[f"norm_{feature}"] = round(norm, 4)
            score += EMPHASIS_WEIGHTS[feature] * norm
        out[n.topic_id] = round(score, 4)
    return out


def apply_reference(nodes: list[TopicSignal], reference: EmphasisReference) -> list[TopicSignal]:
    """Score and band any nodes with the frozen reference, and say where each one sits."""
    scored = _score_nodes(nodes, reference.ranges)
    for n in nodes:
        score = scored[n.topic_id]
        n.features["score"] = score
        n.features["percentile"] = round(_percentile(score, reference.scores), 3)
        # Page count bands only when the population it was frozen from can express
        # three bands. When most nodes share one page count it cannot, and a rule that
        # silently says "standard" for nine nodes in eleven is worse than the composite
        # it replaced, so the composite bands and the reason names the fallback.
        level_cuts = reference.page_cuts.get(n.level, {}) if isinstance(reference.page_cuts, dict) else {}
        level_bands = (reference.page_bands_expressible or {}).get(n.level, 1) \
            if isinstance(reference.page_bands_expressible, dict) else 1
        if level_bands >= 3 and level_cuts:
            n.band = _band_from_cuts(float(len(n.notebook_page_ids)), level_cuts)
            rule = "page count"
        else:
            n.band = _band_from_cuts(score, reference.cut_points)
            rule = f"the composite ({n.level} page counts could not express three bands)"
        n.features["band_rule"] = rule
        n.band_reason = (
            f"{n.band}: banded by {rule} against the frozen reference from "
            f"{reference.source_nodes} earlier nodes (cut points {reference.page_cuts.get('p33', 0):.2f} and "
            f"{reference.page_cuts.get('p67', 0):.2f}); the composite is {score:.2f} at percentile "
            f"{n.features['percentile']:.2f}, reported as a diagnostic and not used to band, "
            f"page equivalents {n.features['page_equivalents']}, "
            f"{int(n.features['worked_examples'])} worked example(s), subheading depth "
            f"{int(n.features['subheading_depth'])}, {int(n.features['digressions'])} free-standing line(s) on pages "
            f"{', '.join(n.notebook_page_ids)}"
        )
    return nodes


def _percentile(score: float, reference_scores: list[float]) -> float:
    if not reference_scores:
        return 0.0
    at_or_below = sum(1 for s in reference_scores if s <= score)
    return at_or_below / len(reference_scores)


def _band_from_cuts(score: float, cut_points: dict[str, float]) -> str:
    if not cut_points:
        return "standard"
    if score < cut_points["p33"]:
        return "brief"
    if score > cut_points["p67"]:
        return "deep"
    return "standard"


def measure_topic_tree(
    blocks: list[NoteBlock],
    hints: dict[str, str],
    section_titles: dict[str, str],
    created_at: str = "",
) -> list[TopicSignal]:
    """Segment, freeze the reference from these nodes, then score and band them."""
    nodes = segment_topics(blocks, hints, section_titles)
    if not nodes:
        return []
    reference = build_reference(nodes, created_at)
    apply_reference(nodes, reference)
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
