"""SQLite storage: documents, page spans, note blocks, topics, edges, runs.

SQLite plus a NumPy matrix, as the design specifies: one book and a few dozen
note pages do not justify a graph database or a vector service.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .models import Edge, NoteBlock, PageSpan, StyleProfile, TopicSignal

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
  doc_id TEXT PRIMARY KEY, kind TEXT NOT NULL, title TEXT, sha256 TEXT,
  page_count INTEGER, synthetic INTEGER NOT NULL DEFAULT 1, path TEXT, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS page_spans (
  span_id TEXT PRIMARY KEY, doc_id TEXT NOT NULL, page_index INTEGER NOT NULL,
  viewer_page INTEGER NOT NULL, printed_label TEXT, section_id TEXT NOT NULL,
  heading_path TEXT NOT NULL, char_start INTEGER NOT NULL, char_end INTEGER NOT NULL,
  text TEXT NOT NULL, token_estimate INTEGER NOT NULL
);
CREATE VIRTUAL TABLE IF NOT EXISTS page_spans_fts USING fts5(span_id UNINDEXED, text);
CREATE TABLE IF NOT EXISTS note_pages (
  page_id TEXT PRIMARY KEY, image_path TEXT, sha256 TEXT, synthetic INTEGER NOT NULL DEFAULT 1,
  ocr_source TEXT, status TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS note_blocks (
  block_id TEXT PRIMARY KEY, page_id TEXT NOT NULL, ord INTEGER NOT NULL, block_type TEXT NOT NULL,
  indent_level INTEGER NOT NULL, text TEXT NOT NULL, corrected_text TEXT, confidence REAL NOT NULL,
  bbox TEXT NOT NULL, ocr_source TEXT NOT NULL, flags TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS style_profiles (
  profile_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS topics (
  topic_id TEXT PRIMARY KEY, label TEXT NOT NULL, section_id TEXT, features TEXT NOT NULL,
  raw TEXT NOT NULL, band TEXT NOT NULL, band_reason TEXT NOT NULL, support INTEGER NOT NULL,
  status TEXT NOT NULL, notebook_page_ids TEXT NOT NULL DEFAULT '[]',
  level TEXT NOT NULL DEFAULT 'section', parent_id TEXT, block_ids TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS review_edits (
  claim_id TEXT PRIMARY KEY, edited_text TEXT, verdict TEXT NOT NULL, note TEXT, updated_at TEXT NOT NULL,
  recheck_verdict TEXT, recheck_reason TEXT, recheck_at TEXT
);
CREATE TABLE IF NOT EXISTS emphasis_reference (
  ref_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS edges (
  edge_id TEXT PRIMARY KEY, src TEXT NOT NULL, dst TEXT NOT NULL, kind TEXT NOT NULL,
  span_ref TEXT, confirmed_by TEXT, confirmed_at TEXT
);
CREATE TABLE IF NOT EXISTS plans (
  plan_id TEXT PRIMARY KEY, topic_id TEXT NOT NULL, section_id TEXT NOT NULL,
  payload TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
  run_id TEXT PRIMARY KEY, mode TEXT NOT NULL, started_at TEXT NOT NULL, finished_at TEXT,
  status TEXT NOT NULL, payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS run_events (
  run_id TEXT NOT NULL, seq INTEGER NOT NULL, stage TEXT NOT NULL, level TEXT NOT NULL,
  message TEXT NOT NULL, payload TEXT NOT NULL, PRIMARY KEY (run_id, seq)
);
CREATE TABLE IF NOT EXISTS claims (
  claim_id TEXT PRIMARY KEY, run_id TEXT NOT NULL, block_id TEXT NOT NULL, text TEXT NOT NULL,
  span_id TEXT NOT NULL, quote TEXT NOT NULL, kind TEXT NOT NULL,
  verdict TEXT, reason TEXT, repair_count INTEGER NOT NULL DEFAULT 0,
  block_type TEXT, block_confidence REAL, block_flags TEXT
);
CREATE INDEX IF NOT EXISTS idx_spans_section ON page_spans(section_id);
CREATE INDEX IF NOT EXISTS idx_blocks_page ON note_blocks(page_id, ord);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path))
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self._migrate()

    def _migrate(self) -> None:
        """Add columns that later decisions introduced, so an old database still opens."""
        have = {r[1] for r in self.conn.execute("PRAGMA table_info(topics)")}
        claims_have = {r[1] for r in self.conn.execute("PRAGMA table_info(claims)")}
        for column, decl in (("block_type", "TEXT"), ("block_confidence", "REAL"), ("block_flags", "TEXT")):
            if column not in claims_have:
                self.conn.execute(f"ALTER TABLE claims ADD COLUMN {column} {decl}")
        edits_have = {r[1] for r in self.conn.execute("PRAGMA table_info(review_edits)")}
        for column in ("recheck_verdict", "recheck_reason", "recheck_at"):
            if column not in edits_have:
                self.conn.execute(f"ALTER TABLE review_edits ADD COLUMN {column} TEXT")
        for column, decl in (("level", "TEXT NOT NULL DEFAULT 'section'"), ("parent_id", "TEXT"),
                             ("block_ids", "TEXT NOT NULL DEFAULT '[]'")):
            if column not in have:
                self.conn.execute(f"ALTER TABLE topics ADD COLUMN {column} {decl}")
        self.conn.commit()
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    # -- documents and spans ------------------------------------------------
    def add_document(self, doc_id: str, kind: str, title: str, sha256: str, page_count: int, synthetic: bool, path: str) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO documents(doc_id,kind,title,sha256,page_count,synthetic,path,created_at) VALUES (?,?,?,?,?,?,?,?)",
            (doc_id, kind, title, sha256, page_count, int(synthetic), path, now()),
        )
        self.conn.commit()

    def add_spans(self, spans: list[PageSpan]) -> None:
        for s in spans:
            self.conn.execute(
                "INSERT OR REPLACE INTO page_spans VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (s.span_id, s.doc_id, s.page_index, s.viewer_page, s.printed_label, s.section_id,
                 json.dumps(s.heading_path), s.char_start, s.char_end, s.text, s.token_estimate),
            )
            self.conn.execute("DELETE FROM page_spans_fts WHERE span_id = ?", (s.span_id,))
            self.conn.execute("INSERT INTO page_spans_fts(span_id, text) VALUES (?,?)", (s.span_id, s.text))
        self.conn.commit()

    def get_span(self, span_id: str) -> PageSpan | None:
        row = self.conn.execute("SELECT * FROM page_spans WHERE span_id = ?", (span_id,)).fetchone()
        return self._span(row) if row else None

    def spans_for_section(self, section_id: str) -> list[PageSpan]:
        rows = self.conn.execute(
            "SELECT * FROM page_spans WHERE section_id = ? ORDER BY page_index, char_start", (section_id,)
        ).fetchall()
        return [self._span(r) for r in rows]

    def all_spans(self) -> list[PageSpan]:
        rows = self.conn.execute("SELECT * FROM page_spans ORDER BY page_index, char_start").fetchall()
        return [self._span(r) for r in rows]

    def span_ids(self) -> set[str]:
        return {r[0] for r in self.conn.execute("SELECT span_id FROM page_spans")}

    @staticmethod
    def _span(row: sqlite3.Row) -> PageSpan:
        return PageSpan(
            span_id=row["span_id"], doc_id=row["doc_id"], page_index=row["page_index"],
            viewer_page=row["viewer_page"], printed_label=row["printed_label"], section_id=row["section_id"],
            heading_path=json.loads(row["heading_path"]), char_start=row["char_start"],
            char_end=row["char_end"], text=row["text"], token_estimate=row["token_estimate"],
        )

    def fts_search(self, query: str, top_k: int, sections: list[str] | None = None) -> list[tuple[str, float]]:
        tokens = [t for t in "".join(c if c.isalnum() else " " for c in query.lower()).split() if len(t) > 1]
        if not tokens:
            return []
        match = " OR ".join(f'"{t}"' for t in tokens)
        sql = (
            "SELECT f.span_id, bm25(page_spans_fts) AS score FROM page_spans_fts f "
            "JOIN page_spans s ON s.span_id = f.span_id WHERE page_spans_fts MATCH ?"
        )
        params: list = [match]
        if sections:
            sql += f" AND s.section_id IN ({','.join('?' * len(sections))})"
            params.extend(sections)
        sql += " ORDER BY score LIMIT ?"
        params.append(top_k)
        try:
            return [(r["span_id"], -float(r["score"])) for r in self.conn.execute(sql, params).fetchall()]
        except sqlite3.OperationalError:
            return []

    # -- notes --------------------------------------------------------------
    def add_note_page(self, page_id: str, image_path: str, sha256: str, synthetic: bool, ocr_source: str, status: str) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO note_pages(page_id,image_path,sha256,synthetic,ocr_source,status,created_at) VALUES (?,?,?,?,?,?,?)",
            (page_id, image_path, sha256, int(synthetic), ocr_source, status, now()),
        )
        self.conn.commit()

    def add_note_blocks(self, blocks: list[NoteBlock]) -> None:
        self.conn.execute("DELETE FROM note_blocks WHERE page_id = ?", (blocks[0].page_id,)) if blocks else None
        for b in blocks:
            self.conn.execute(
                "INSERT OR REPLACE INTO note_blocks VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (b.block_id, b.page_id, b.ord, b.block_type, b.indent_level, b.text, b.corrected_text,
                 b.confidence, json.dumps(b.bbox), b.ocr_source, json.dumps(b.flags)),
            )
        self.conn.commit()

    def note_blocks(self, page_id: str | None = None) -> list[NoteBlock]:
        sql = "SELECT * FROM note_blocks" + (" WHERE page_id = ?" if page_id else "") + " ORDER BY page_id, ord"
        rows = self.conn.execute(sql, (page_id,) if page_id else ()).fetchall()
        return [
            NoteBlock(block_id=r["block_id"], page_id=r["page_id"], ord=r["ord"], block_type=r["block_type"],
                      indent_level=r["indent_level"], text=r["text"], corrected_text=r["corrected_text"],
                      confidence=r["confidence"], bbox=json.loads(r["bbox"]), ocr_source=r["ocr_source"],
                      flags=json.loads(r["flags"]))
            for r in rows
        ]

    def note_page_ids(self) -> list[str]:
        return [r[0] for r in self.conn.execute("SELECT page_id FROM note_pages ORDER BY page_id")]

    def save_emphasis_reference(self, reference) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO emphasis_reference(ref_id, created_at, payload) VALUES (?,?,?)",
            (reference.ref_id, reference.created_at or now(), json.dumps(reference.as_dict())),
        )
        self.conn.commit()

    def latest_emphasis_reference(self):
        from .topics import EmphasisReference

        row = self.conn.execute("SELECT payload FROM emphasis_reference ORDER BY created_at DESC LIMIT 1").fetchone()
        return EmphasisReference.from_dict(json.loads(row["payload"])) if row else None

    # -- style, topics, edges ----------------------------------------------
    def save_style_profile(self, profile: StyleProfile) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO style_profiles(profile_id, created_at, payload) VALUES (?,?,?)",
            (profile.profile_id, now(), json.dumps(profile.__dict__, ensure_ascii=False)),
        )
        self.conn.commit()

    def latest_style_profile(self) -> StyleProfile | None:
        row = self.conn.execute("SELECT payload FROM style_profiles ORDER BY created_at DESC LIMIT 1").fetchone()
        return StyleProfile(**json.loads(row["payload"])) if row else None

    def upsert_topics(self, topics: list[TopicSignal]) -> None:
        for t in topics:
            self.conn.execute(
                "INSERT OR REPLACE INTO topics VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (t.topic_id, t.label, t.section_id, json.dumps(t.features), json.dumps(t.raw), t.band,
                 t.band_reason, t.support, t.status, json.dumps(t.notebook_page_ids), t.level,
                 t.parent_id, json.dumps(t.block_ids)),
            )
        self.conn.commit()

    def topics(self, level: str | None = None) -> list[TopicSignal]:
        sql = "SELECT * FROM topics" + (" WHERE level = ?" if level else "") + " ORDER BY topic_id"
        rows = self.conn.execute(sql, (level,) if level else ()).fetchall()
        return [
            TopicSignal(topic_id=r["topic_id"], label=r["label"], section_id=r["section_id"],
                        features=json.loads(r["features"]), raw=json.loads(r["raw"]), band=r["band"],
                        band_reason=r["band_reason"], support=r["support"], status=r["status"],
                        notebook_page_ids=json.loads(r["notebook_page_ids"]), level=r["level"],
                        parent_id=r["parent_id"], block_ids=json.loads(r["block_ids"]))
            for r in rows
        ]

    def upsert_edges(self, edges: list[Edge]) -> None:
        for e in edges:
            self.conn.execute(
                "INSERT OR REPLACE INTO edges VALUES (?,?,?,?,?,?,?)",
                (e.edge_id, e.src, e.dst, e.kind, e.span_ref, e.confirmed_by, e.confirmed_at),
            )
        self.conn.commit()

    def edges(self) -> list[Edge]:
        rows = self.conn.execute("SELECT * FROM edges").fetchall()
        return [Edge(edge_id=r["edge_id"], src=r["src"], dst=r["dst"], kind=r["kind"], span_ref=r["span_ref"],
                     confirmed_by=r["confirmed_by"], confirmed_at=r["confirmed_at"]) for r in rows]

    # -- runs ---------------------------------------------------------------
    def save_run(self, run_id: str, mode: str, started_at: str, finished_at: str | None, status: str, payload: dict) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO runs VALUES (?,?,?,?,?,?)",
            (run_id, mode, started_at, finished_at, status, json.dumps(payload, ensure_ascii=False)),
        )
        self.conn.commit()

    def add_run_event(self, run_id: str, seq: int, stage: str, level: str, message: str, payload: dict | None = None) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO run_events VALUES (?,?,?,?,?,?)",
            (run_id, seq, stage, level, message, json.dumps(payload or {}, ensure_ascii=False)),
        )
        self.conn.commit()

    def save_claim(self, claim_id: str, run_id: str, block_id: str, text: str, span_id: str, quote: str,
                   kind: str, verdict: str | None, reason: str | None, repair_count: int = 0,
                   block_type: str | None = None, block_confidence: float | None = None,
                   block_flags: list[str] | None = None) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO claims VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (claim_id, run_id, block_id, text, span_id, quote, kind, verdict, reason, repair_count,
             block_type, block_confidence, json.dumps(block_flags or [])),
        )
        self.conn.commit()

    def save_review_edit(self, claim_id: str, verdict: str, edited_text: str | None, note: str | None = None,
                         recheck: dict | None = None) -> None:
        recheck = recheck or {}
        self.conn.execute(
            "INSERT OR REPLACE INTO review_edits(claim_id, edited_text, verdict, note, updated_at, "
            "recheck_verdict, recheck_reason, recheck_at) VALUES (?,?,?,?,?,?,?,?)",
            (claim_id, edited_text, verdict, note, now(),
             recheck.get("verdict"), recheck.get("reason"), recheck.get("at")),
        )
        self.conn.commit()

    def review_edits(self, claim_ids: list[str]) -> dict[str, dict]:
        if not claim_ids:
            return {}
        marks = ",".join("?" for _ in claim_ids)
        rows = self.conn.execute(
            f"SELECT * FROM review_edits WHERE claim_id IN ({marks})", claim_ids
        ).fetchall()
        return {r["claim_id"]: {"edited_text": r["edited_text"], "verdict": r["verdict"],
                                "recheck_verdict": r["recheck_verdict"],
                                "recheck_reason": r["recheck_reason"], "recheck_at": r["recheck_at"],
                                "note": r["note"], "updated_at": r["updated_at"]} for r in rows}

    def claims_for_run(self, run_id: str) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM claims WHERE run_id = ? ORDER BY rowid", (run_id,)).fetchall()

    def span(self, span_id: str) -> PageSpan | None:
        row = self.conn.execute("SELECT * FROM page_spans WHERE span_id = ?", (span_id,)).fetchone()
        return PageSpan(
            span_id=row["span_id"], doc_id=row["doc_id"], page_index=row["page_index"],
            viewer_page=row["viewer_page"], printed_label=row["printed_label"], section_id=row["section_id"],
            heading_path=json.loads(row["heading_path"]), char_start=row["char_start"], char_end=row["char_end"],
            text=row["text"], token_estimate=row["token_estimate"],
        ) if row else None

    def block(self, block_id: str) -> NoteBlock | None:
        row = self.conn.execute("SELECT * FROM note_blocks WHERE block_id = ?", (block_id,)).fetchone()
        if not row:
            return None
        return NoteBlock(block_id=row["block_id"], page_id=row["page_id"], ord=row["ord"],
                         block_type=row["block_type"], indent_level=row["indent_level"], text=row["text"],
                         corrected_text=row["corrected_text"], confidence=row["confidence"],
                         bbox=json.loads(row["bbox"]), ocr_source=row["ocr_source"], flags=json.loads(row["flags"]))

    def run_events(self, run_id: str) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM run_events WHERE run_id = ? ORDER BY seq", (run_id,)).fetchall()
