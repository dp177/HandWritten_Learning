"""The page cut points must not collapse, and a limited population must say so."""
from __future__ import annotations

from notes_after_midterms.models import TopicSignal
from notes_after_midterms.topics import FEATURES, build_reference


def _node(pages: int, label: str) -> TopicSignal:
    return TopicSignal(topic_id=f"t{pages}{label}", label=label, section_id="2.1", level="topic",
                       features={f: float(pages) for f in FEATURES},
                       notebook_page_ids=[f"p{i}" for i in range(pages)],
                       raw={"block_count": pages}, band="standard", band_reason="", support=1,
                       status="observed")


def test_three_distinct_page_counts_give_two_distinct_cut_points():
    ref = build_reference([_node(1, "a"), _node(2, "b"), _node(3, "c")])
    assert ref.page_cuts["topic"]["p33"] < ref.page_cuts["topic"]["p67"]
    assert ref.page_bands_expressible["topic"] == 3


def test_a_population_that_shares_one_page_count_cannot_express_three_bands():
    ref = build_reference([_node(1, "a"), _node(1, "b"), _node(1, "c")])
    assert ref.page_cuts["topic"] == {}
    assert ref.page_bands_expressible["topic"] == 1


def test_two_distinct_page_counts_express_two_bands_and_say_so():
    ref = build_reference([_node(1, "a"), _node(1, "b"), _node(2, "c")])
    assert ref.page_cuts["topic"]["p33"] == ref.page_cuts["topic"]["p67"]
    assert ref.page_bands_expressible["topic"] == 2
