"""Typed records shared across stages.

These are the six entities the design names, plus the plan/draft/verdict
records the three workers exchange.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from typing import Any


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


@dataclass
class PageSpan:
    """A contiguous run of textbook text on exactly one PDF page."""

    span_id: str
    doc_id: str
    page_index: int          # 0-based physical page
    viewer_page: int         # 1-based page a PDF viewer shows
    printed_label: str | None
    section_id: str
    heading_path: list[str]
    char_start: int
    char_end: int
    text: str
    token_estimate: int

    @property
    def doc_page_ref(self) -> dict:
        return {"doc_id": self.doc_id, "page_index": self.page_index, "viewer_page": self.viewer_page}


@dataclass
class NoteBlock:
    """One recognised block on a handwritten page, with its layout."""

    block_id: str
    page_id: str
    ord: int
    block_type: str          # heading | subheading | bullet | numbered | prose | example | symbol | uncertain
    indent_level: int
    text: str
    confidence: float
    bbox: list[int]
    ocr_source: str          # which recogniser produced the characters
    flags: list[str] = field(default_factory=list)
    corrected_text: str | None = None

    @property
    def effective_text(self) -> str:
        return self.corrected_text if self.corrected_text is not None else self.text


@dataclass
class StyleProfile:
    profile_id: str
    heading_depth_max: int
    block_mix: dict[str, float]
    bullet_len_median: float
    bullet_len_band: list[int]
    example_placement: str
    numbering_style: str
    arrow_notation: str
    masked_examples: list[str]
    source_pages: list[str]


@dataclass
class TopicSignal:
    """What the first-half notes show about one topic, and how confident that is."""

    topic_id: str
    label: str
    section_id: str | None
    features: dict[str, float]
    raw: dict[str, Any]
    band: str                # brief | standard | deep | unknown
    band_reason: str
    support: int
    status: str              # observed | unknown | low_confidence
    notebook_page_ids: list[str] = field(default_factory=list)
    level: str = "section"    # section | topic
    parent_id: str | None = None
    block_ids: list[str] = field(default_factory=list)


@dataclass
class Edge:
    edge_id: str
    src: str
    dst: str
    kind: str                # heading | crossref | requires | see_also | alias
    span_ref: str | None
    confirmed_by: str | None = None
    confirmed_at: str | None = None


@dataclass
class RunTrace:
    run_id: str
    mode: str
    stage: str
    started_at: str
    finished_at: str | None = None
    status: str = "running"
    request_count: int = 0
    token_estimate: int = 0
    failures: list[dict] = field(default_factory=list)
    decisions: list[dict] = field(default_factory=list)

    def decide(self, stage: str, decision: str, detail: dict | None = None) -> None:
        self.decisions.append({"stage": stage, "decision": decision, "detail": detail or {}})

    def fail(self, stage: str, kind: str, detail: dict | None = None) -> None:
        self.failures.append({"stage": stage, "kind": kind, "detail": detail or {}})


@dataclass
class SectionPlan:
    plan_id: str
    topic_id: str
    section_id: str
    required_outcomes: list[str]
    depth_band: str
    depth_reason_ids: list[str]
    callbacks: list[dict]
    retrieval_budget: dict
    abstain: bool = False
    abstain_reason: str | None = None


@dataclass
class Claim:
    """One atomic factual claim with its evidence, before verification."""

    claim_id: str
    block_id: str
    text: str
    span_id: str
    quote: str
    kind: str = "fact"       # fact | example_step | bridge | heading


@dataclass
class DraftBlock:
    block_id: str
    block_type: str
    indent_level: int
    text: str
    claims: list[Claim] = field(default_factory=list)
    section_id: str = ""
    depth_band: str = "standard"


@dataclass
class Verdict:
    claim_id: str
    verdict: str             # supported | contradicted | insufficient | unsupported_source
    reason: str
    checks: dict[str, Any] = field(default_factory=dict)


def stable_id(prefix: str, *parts: str) -> str:
    digest = hashlib.sha1("\x1f".join(parts).encode("utf-8")).hexdigest()[:12]
    return f"{prefix}-{digest}"


def as_json(obj: Any) -> str:
    return _dumps(asdict(obj) if hasattr(obj, "__dataclass_fields__") else obj)
