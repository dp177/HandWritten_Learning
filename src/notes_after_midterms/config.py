"""Runtime configuration.

The defaults are the local, private path: everything runs on the machine, no
material leaves it. The cloud path is opt-in and refuses to run on material that
is not marked shareable, because the free API tier may use inputs to improve
products.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "fixtures"
# State directories. A hosted run has no writable working directory, so both are
# overridable; the local default stays inside the repo.
VAR = Path(os.environ.get("NOTES_VAR_DIR") or (ROOT / "var"))
RUNS = Path(os.environ.get("NOTES_RUNS_DIR") or (ROOT / "runs"))

# Depth budgets from the design: brief / standard / deep factual lines.
DEPTH_BUDGET = {
    "brief": (2, 3),
    "standard": (4, 5),
    "deep": (6, 8),
}

# Retrieval budget, identical in every mode so the comparison is fair.
EVIDENCE_TOKEN_CAP = 2000
TOP_K = 6
GRAPH_SLOT_RESERVE = 2  # at most two of the six slots may be graph-only evidence
GRAPH_MAX_HOPS = 1

# Emphasis transfer rule: two reliable earlier observations that agree in band.
TRANSFER_MIN_SUPPORT = 2

# Equal feature weights, locked before evaluation (design: do not tune after).
EMPHASIS_WEIGHTS = {
    "page_equivalents": 0.25,
    "subheading_depth": 0.25,
    "worked_examples": 0.25,
    "digressions": 0.25,
}

BAND_ORDER = ["brief", "standard", "deep"]

# Depth is the student's call, not a measurement (D84). On 25 held-out topics the
# measured composite scored 0.400 against 0.560 for "everything is standard", so the
# default is the band that assumption would give, and the measurement is reported
# beside it as a diagnostic rather than allowed to set the length.
DEFAULT_DEPTH_BAND = "standard"


@dataclass
class Settings:
    db_path: Path = field(default_factory=lambda: VAR / "notes.db")
    index_dir: Path = field(default_factory=lambda: VAR / "index")
    runs_dir: Path = field(default_factory=lambda: RUNS)
    fixtures: Path = field(default_factory=lambda: FIXTURES)

    # Cloud model path. Off unless explicitly allowed.
    allow_cloud: bool = field(default_factory=lambda: os.environ.get("NOTES_ALLOW_CLOUD") == "1")
    gemini_api_key: str = field(default_factory=lambda: os.environ.get("GEMINI_API_KEY", ""))
    vision_model: str = field(default_factory=lambda: os.environ.get("NOTES_VISION_MODEL", "gemini-3.1-flash-lite"))
    writer_model: str = field(default_factory=lambda: os.environ.get("NOTES_WRITER_MODEL", "gemini-3.1-flash-lite"))
    allow_private_upload: bool = field(default_factory=lambda: os.environ.get("NOTES_ALLOW_PRIVATE_UPLOAD") == "1")

    embedder: str = field(default_factory=lambda: os.environ.get("NOTES_EMBEDDER", "auto"))

    # D52: a line is kept only when its cited sentence satisfies one atomic
    # requirement of an outcome the section must cover. Off by default, because
    # the matcher looks for word groups and can be satisfied by the right nouns in
    # the wrong relation (D47). NOTES_REQUIRE_GATE=1 turns it on.
    require_requirement_match: bool = field(
        default_factory=lambda: os.environ.get("NOTES_REQUIRE_GATE") == "1")

    # D53/D59: when a line fails the verifier, ask the writer once for a corrected line
    # that carries the failure reason, and fall back to the exact quote only if that also
    # fails. Shipped as "append" on the strength of the 2026-12-27 measurement: with it the
    # local writer keeps 18 of 19 lines instead of 17, and two of the seven repairs are
    # lines the model wrote rather than copied, for about eight extra model calls. The
    # second attempt ("append2") is available and off, because it changed nothing for
    # another eight calls. NOTES_REPAIR_ATTEMPT=quote restores the old behaviour.
    repair_attempt: str = field(
        default_factory=lambda: os.environ.get("NOTES_REPAIR_ATTEMPT", "append"))

    def ensure_dirs(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.index_dir.mkdir(parents=True, exist_ok=True)
        self.runs_dir.mkdir(parents=True, exist_ok=True)


def load_settings() -> Settings:
    return Settings()
