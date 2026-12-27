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


def test_the_composite_does_not_beat_the_majority_class_on_the_held_out_labels():
    """The design review's condition for keeping automatic topic-level depth: beat the simple
    baselines. On 25 held-out topics it does not, and this test pins the finding so a later
    round cannot quietly claim otherwise."""
    import json
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    out = subprocess.run([sys.executable, str(root / "scripts" / "measure_emphasis.py")],
                         check=True, capture_output=True, text=True)
    assert "score on 25 held-out topics" in out.stdout, out.stdout
    result = json.loads((root / "runs" / "emphasis-experiment.json").read_text())
    assert result["results"]["majority"]["exact_rate"] > result["results"]["composite"]["exact_rate"]
    assert result["results"]["composite"]["spearman"] < 0.3


def test_depth_is_the_students_choice_and_the_measurement_is_only_a_diagnostic(tmp_path):
    """D84: on 25 held-out topics the measured band lost to "everything is standard", so the
    measurement no longer sets the length. A section with no choice gets the default; a section
    with a choice gets the choice; the measured band is still reported beside it."""
    from notes_after_midterms.config import DEFAULT_DEPTH_BAND

    assert DEFAULT_DEPTH_BAND == "standard"

    from notes_after_midterms import orchestrator
    import inspect

    params = inspect.signature(orchestrator.run_section).parameters
    assert "depth" in params and params["depth"].default is None
    source = inspect.getsource(orchestrator.run_section)
    assert "measured_depth_band" in source, "the measured band must still be reported"
    assert "chosen = depth or DEFAULT_DEPTH_BAND" in source, "the measurement must not set the band"
