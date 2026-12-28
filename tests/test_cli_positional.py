"""A flag's value must never be read as a positional argument.

The Kaggle run of 2026-12-28 lost the tuned measurement to exactly this: `--tag 7bq4` was appended to the
command line and the script read argv[3] as the row limit, so it raised on the string "--tag" before generating
anything (D128).
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("m2", ROOT / "scripts" / "measure_outcomes_v2.py")
m2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m2)


def test_tag_is_not_a_positional() -> None:
    argv = ["script.py", "/tmp/m.gguf", "a label", "5", "--tag", "7bq4"]
    assert m2.positional(argv) == ["/tmp/m.gguf", "a label", "5"]


def test_plain_arguments_are_kept_in_order() -> None:
    argv = ["script.py", "/tmp/m.gguf", "a label", "5"]
    assert m2.positional(argv) == ["/tmp/m.gguf", "a label", "5"]


def test_no_arguments() -> None:
    assert m2.positional(["script.py"]) == []
