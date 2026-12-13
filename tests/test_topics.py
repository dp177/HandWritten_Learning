"""Tests for topic-level depth: segmentation, banding, matching and storage."""
from __future__ import annotations

import json

import pytest

from notes_after_midterms.models import NoteBlock
from notes_after_midterms.storage import Store
from notes_after_midterms.topics import (
    band_for_topic,
    band_from_tercile,
    band_from_threshold,
    measure_topic_tree,
    segment_topics,
    tokens,
)


def block(page: str, ord_: int, block_type: str, text: str, indent: int = 0) -> NoteBlock:
    return NoteBlock(
        block_id=f"{page}-{ord_:02d}",
        page_id=page,
        ord=ord_,
        block_type=block_type,
        indent_level=indent,
        text=text,
        confidence=0.99,
        bbox=[0, 0, 10, 10],
        ocr_source="test",
    )


def two_page_notes() -> list[NoteBlock]:
    return [
        block("n01", 0, "heading", "2.1 Arrays & Lists"),
        block("n01", 1, "bullet", "array = contiguous block"),
        block("n01", 2, "bullet", "read/write A[i] = O(1)"),
        # The recogniser promotes this subheading to a heading; it is still a
        # child topic because the section is already open on this page.
        block("n01", 3, "heading", "insert / delete"),
        block("n01", 4, "bullet", "insert front = O(n)"),
        block("n02", 0, "heading", "linked lists"),
        block("n02", 1, "bullet", "node = value + next ptr"),
        block("n02", 2, "example", "ex: insert front LL = O(1) vs array O(n)"),
        block("n03", 0, "heading", "2.2 Stacks & Queues"),
        block("n03", 1, "bullet", "stack = LIFO"),
    ]


HINTS = {"n01": "2.1", "n02": "2.1", "n03": "2.2"}
TITLES = {"2.1": "Arrays and lists", "2.2": "Stacks and queues"}


def test_numbered_heading_opens_a_section_and_unnumbered_heading_opens_a_topic():
    nodes = segment_topics(two_page_notes(), HINTS, TITLES)
    sections = [n for n in nodes if n.level == "section"]
    topics = [n for n in nodes if n.level == "topic"]
    assert [s.label for s in sections] == ["Arrays & Lists", "Stacks & Queues"]
    assert [t.label for t in topics] == ["insert / delete", "linked lists"]
    assert all(t.section_id == "2.1" for t in topics)


def test_child_topic_owns_only_the_blocks_after_its_subheading():
    nodes = {n.label: n for n in segment_topics(two_page_notes(), HINTS, TITLES)}
    insert = nodes["insert / delete"]
    assert insert.raw["block_count"] == 2  # the promoted heading plus one bullet
    # The section counts everything under it, including its children.
    section = nodes["Arrays & Lists"]
    assert section.raw["block_count"] == 8
    assert len(section.raw["own_block_ids"]) == 3


def test_child_topic_restarts_on_a_new_page():
    nodes = segment_topics(two_page_notes(), HINTS, TITLES)
    linked = next(n for n in nodes if n.label == "linked lists")
    assert linked.notebook_page_ids == ["n02"]
    assert linked.parent_id == next(n.topic_id for n in nodes if n.level == "section" and n.section_id == "2.1")


def test_features_count_page_share_examples_and_digressions():
    nodes = {n.label: n for n in segment_topics(two_page_notes(), HINTS, TITLES)}
    linked = nodes["linked lists"]
    assert linked.features["page_equivalents"] == 1.0
    assert linked.features["worked_examples"] == 1.0
    assert linked.features["digressions"] == 0.0
    insert = nodes["insert / delete"]
    assert insert.features["page_equivalents"] == pytest.approx(2 / 5, abs=1e-3)


def test_banding_uses_the_population_terciles_and_is_not_arbitrary_on_ties():
    values = {f"n{i}": float(i) for i in range(9)}
    bands = band_from_tercile(values)
    assert [bands[f"n{i}"] for i in range(9)] == (
        ["brief"] * 3 + ["standard"] * 3 + ["deep"] * 3
    )
    assert set(band_from_tercile({"a": 0.5, "b": 0.5}).values()) == {"standard"}
    assert band_from_tercile({}) == {}


def test_tree_bands_every_node_and_keeps_the_fixed_rule_available():
    nodes = measure_topic_tree(two_page_notes(), HINTS, TITLES)
    assert all(n.band in {"brief", "standard", "deep"} for n in nodes)
    assert all(n.band_reason for n in nodes)
    assert band_from_threshold(0.1) == "brief"
    assert band_from_threshold(0.5) == "standard"
    assert band_from_threshold(0.9) == "deep"


def test_tokens_drop_filler_and_singularise():
    assert tokens("Arrays and Lists") == {"array", "list"}
    assert tokens("Merge sort cost") == {"merge", "sort"}


def test_band_for_topic_prefers_the_named_child_and_abstains_when_nothing_matches():
    nodes = measure_topic_tree(two_page_notes(), HINTS, TITLES)
    blocks = {b.block_id: b for b in two_page_notes()}
    hit = band_for_topic(nodes, "insertion cost", "2.1", blocks)
    assert hit["status"] == "observed"
    assert hit["node_label"] == "insert / delete"
    miss = band_for_topic(nodes, "hash tables", "2.2", blocks)
    assert miss["status"] == "abstained"
    assert miss["band"] is None
    assert "no earlier node" in miss["reason"]


def test_section_name_still_resolves_to_the_section_node():
    nodes = measure_topic_tree(two_page_notes(), HINTS, TITLES)
    blocks = {b.block_id: b for b in two_page_notes()}
    hit = band_for_topic(nodes, "Arrays and Lists", "2.1", blocks)
    assert hit["node_level"] == "section"


def test_topics_round_trip_through_storage(tmp_path):
    store = Store(tmp_path / "topics.db")
    nodes = measure_topic_tree(two_page_notes(), HINTS, TITLES)
    store.upsert_topics(nodes)
    back = store.topics()
    assert len(back) == len(nodes)
    assert {n.level for n in back} == {"section", "topic"}
    topic = next(n for n in back if n.level == "topic")
    assert topic.parent_id and topic.block_ids and topic.raw["own_block_ids"]
    assert store.topics(level="section") and all(n.level == "section" for n in store.topics(level="section"))
    store.close()


def test_storage_migrates_a_database_written_before_topics_had_levels(tmp_path):
    path = tmp_path / "old.db"
    store = Store(path)
    store.conn.executescript(
        """
        DROP TABLE topics;
        CREATE TABLE topics (
          topic_id TEXT PRIMARY KEY, label TEXT NOT NULL, section_id TEXT, features TEXT NOT NULL,
          raw TEXT NOT NULL, band TEXT NOT NULL, band_reason TEXT NOT NULL, support INTEGER NOT NULL,
          status TEXT NOT NULL, notebook_page_ids TEXT NOT NULL DEFAULT '[]'
        );
        """
    )
    store.conn.commit()
    store.conn.close()
    reopened = Store(path)
    columns = {r[1] for r in reopened.conn.execute("PRAGMA table_info(topics)")}
    assert {"level", "parent_id", "block_ids"} <= columns
    reopened.upsert_topics(measure_topic_tree(two_page_notes(), HINTS, TITLES))
    assert reopened.topics()
    reopened.close()


def test_evaluation_scores_the_same_labels_at_both_granularities(tmp_path):
    """The harness reports topic and section numbers from one run, with the ceiling."""
    from eval.harness import eval_emphasis
    from notes_after_midterms.config import Settings

    store = Store(tmp_path / "eval.db")
    store.upsert_topics(measure_topic_tree(two_page_notes(), HINTS, TITLES))
    settings = Settings(db_path=tmp_path / "eval.db", index_dir=tmp_path / "index", runs_dir=tmp_path / "runs")
    result = eval_emphasis(settings, store)
    assert result["primary"]["scored"] >= 0
    assert result["section_level_same_rule"]["scored"] == result["primary"]["scored"]
    assert result["section_level_ceiling"]["best_exact"] >= result["section_level_same_rule"]["exact"]
    assert "tercile_composite" in result["by_rule"]
    assert json.dumps(result["by_rule"])  # serialisable into the report
    store.close()
