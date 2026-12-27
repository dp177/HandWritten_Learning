"""The section-prompt comparison on 3.1-3.3 (D123, D124)."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "runs" / "section-prompt.jsonl"


def test_the_prose_section_prompt_produces_no_cited_line_and_the_skeleton_produces_five():
    """Every section the eval writes is in this file. The prose arm's 17 uncited lines are the finding: the model
    ignores the [E<n>] instruction, so nothing reaches the checker. The skeleton's five kept lines, two of them
    copies, are why it is measured but not the default."""
    payload = json.loads(RUN.read_text())
    base = payload["base"]
    skeleton = payload["skeleton"]
    assert sorted(base) == ["3.1", "3.2", "3.3"] == sorted(skeleton)
    assert sum(s["kept"] for s in base.values()) == 0
    assert sum(s["uncited"] for s in base.values()) == 17
    assert sum(s["kept"] for s in skeleton.values()) == 5
    assert sum(s["copied"] for s in skeleton.values()) == 2
    assert sum(s["withheld"] for s in skeleton.values()) == 6
