"""The typed adjacency list.

Edges come from the textbook's own structure first: heading hierarchy and any
explicit cross-reference. Anything that needs judgement - "this section requires
that one" - is only proposed, and only usable after a person confirms it against
the page. Expansion follows at most one hop.

The graph exists to answer one question the design asks: does following a real
link ever put a page in front of the writer that hybrid retrieval ranked too low?
It has an off switch, and the harness measures the difference.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .config import GRAPH_MAX_HOPS
from .models import Edge, stable_id
from .storage import Store, now

CROSSREF = re.compile(r"\b(?:see|from|in)\s+(?:section\s+)?(\d+\.\d+)\b", re.IGNORECASE)


def build_edges(store: Store, confirmations_path: str | Path | None = None) -> list[Edge]:
    edges: list[Edge] = []
    seen: set[tuple[str, str, str]] = set()

    def add(src: str, dst: str, kind: str, span_ref: str | None, confirmed_by: str | None) -> None:
        key = (src, dst, kind)
        if key in seen or src == dst:
            return
        seen.add(key)
        edges.append(
            Edge(
                edge_id=stable_id("edge", src, dst, kind),
                src=src,
                dst=dst,
                kind=kind,
                span_ref=span_ref,
                confirmed_by=confirmed_by,
                confirmed_at=now() if confirmed_by else None,
            )
        )

    spans = store.all_spans()
    sections: dict[str, dict] = {}
    for s in spans:
        sections.setdefault(s.section_id, {"title": None, "subsections": [], "pages": set()})
        sections[s.section_id]["pages"].add(s.page_index)
        if s.heading_path:
            head = s.heading_path[0]
            if sections[s.section_id]["title"] is None and head.startswith(s.section_id):
                sections[s.section_id]["title"] = head[len(s.section_id):].strip()
            if len(s.heading_path) > 1:
                sections[s.section_id]["subsections"].append(s.heading_path[-1])

    # Structure the parser can read: section -> subsection.
    for section, info in sections.items():
        for sub in info["subsections"]:
            num = sub.split()[0]
            add(section, num, "heading", num, "parser")

    # Section order is a real, readable relationship between neighbours.
    ordered = sorted(sections)
    for a, b in zip(ordered, ordered[1:]):
        add(a, b, "sequence", None, "parser")

    # Explicit cross-references in the prose.
    for s in spans:
        for target in CROSSREF.findall(s.text):
            if target in sections:
                add(s.section_id, target, "crossref", s.heading_path[-1] if s.heading_path else None, "parser")

    # Aliases: the section title resolves to the section id.
    for section, info in sections.items():
        if info["title"]:
            add(info["title"].lower(), section, "alias", None, "parser")

    # Proposed edges a person confirmed. Unconfirmed ones never enter the graph.
    if confirmations_path:
        path = Path(confirmations_path)
        if path.exists():
            payload = json.loads(path.read_text())
            for item in payload.get("confirmed", []):
                if item["src"] in sections and item["dst"] in sections:
                    add(item["src"], item["dst"], item["kind"], item.get("span_ref"), "human")

    store.upsert_edges(edges)
    return edges


def neighbours(store: Store, section_id: str, kinds: tuple[str, ...] = ("requires", "see_also", "crossref"), hops: int = GRAPH_MAX_HOPS) -> list[dict]:
    """Confirmed neighbours, at most `hops` typed hops away."""
    edges = [e for e in store.edges() if e.kind in kinds and e.confirmed_by]
    # "See also" and aliases point both ways. A prerequisite does not: knowing
    # that 3.2 requires 3.1 must not imply that 3.1 requires 3.2.
    undirected = {"see_also", "alias"}
    edges = edges + [
        Edge(edge_id=e.edge_id, src=e.dst, dst=e.src, kind=e.kind, span_ref=e.span_ref,
             confirmed_by=e.confirmed_by, confirmed_at=e.confirmed_at)
        for e in edges if e.kind in undirected
    ]
    frontier = {section_id}
    visited = {section_id}
    out: list[dict] = []
    for hop in range(1, hops + 1):
        nxt: set[str] = set()
        for e in edges:
            if e.src in frontier and e.dst not in visited:
                out.append({"section_id": e.dst, "kind": e.kind, "span_ref": e.span_ref, "hop": hop, "via": e.src})
                nxt.add(e.dst)
        visited |= nxt
        frontier = nxt
        if not frontier:
            break
    return out
