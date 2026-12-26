"""The style probe must measure the output, not the inference, and refuse to guess."""
from __future__ import annotations

from eval.style_probe import score
from notes_after_midterms.models import StyleProfile


def _profile(depth: int, mix: dict, median: float, band: list[int], examples: int) -> StyleProfile:
    return StyleProfile(
        profile_id="p", heading_depth_max=depth, block_mix=mix, bullet_len_median=median,
        bullet_len_band=band, example_placement="", numbering_style="", arrow_notation="",
        masked_examples=["x"] * examples, source_pages=["p0"],
    )


def test_an_identical_output_scores_every_item():
    earlier = _profile(3, {"bullet": 0.7, "heading": 0.3}, 7.0, [5, 8], 2)
    assert score(earlier, earlier)["score"] == 1.0


def test_a_section_whose_bullets_are_twice_as_long_fails_that_item():
    earlier = _profile(3, {"bullet": 0.7, "heading": 0.3}, 7.0, [5, 8], 2)
    generated = _profile(3, {"bullet": 0.7, "heading": 0.3}, 14.5, [5, 8], 2)
    result = score(earlier, generated)
    assert result["items"]["bullet_len_band"] == 0
    assert result["items"]["heading_depth"] == 1


def test_the_unscored_items_are_named_rather_than_passed():
    earlier = _profile(3, {"bullet": 0.7}, 7.0, [5, 8], 1)
    result = score(earlier, earlier)
    assert set(result["unscored"]) == {"arrow_notation", "numbering_style", "example_placement"}
