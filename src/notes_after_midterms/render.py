"""Deterministic renderer.

Typed blocks in, markdown or HTML out. No handwriting imitation: the output is
supposed to look like the notes, not be mistaken for them. Every factual line
carries the page it came from, and the HTML shows the evidence beside the line so
a click is a check rather than a gesture.
"""
from __future__ import annotations

import html as html_mod

from .models import DraftBlock

BULLET = {"bullet": "-", "numbered": "1.", "example": "ex)"}


def _ref(store, block: DraftBlock) -> str:
    if not block.claims:
        return ""
    span = store.get_span(block.claims[0].span_id)
    if span is None:
        return ""
    label = f"p.{span.viewer_page}"
    if span.printed_label:
        label += f" (printed {span.printed_label})"
    path = " > ".join(span.heading_path) if span.heading_path else span.section_id
    return f"{label} · {path}"


def render_markdown(blocks: list[DraftBlock], store, section_id: str, title: str, band: str) -> str:
    lines = [f"# {section_id} {title}", "", f"_depth: {band}_", ""]
    for block in blocks:
        if block.block_type in ("heading", "subheading"):
            level = "#" * (2 if block.block_type == "heading" else 3)
            lines.append(f"{level} {block.text}")
            continue
        marker = BULLET.get(block.block_type, "-")
        ref = _ref(store, block)
        lines.append(f"{marker} {block.text}" + (f"  \n  <sub>{ref}</sub>" if ref else ""))
    return "\n".join(lines) + "\n"


def render_html(blocks: list[DraftBlock], store, section_id: str, title: str, band: str, evidence: dict, trace) -> str:
    rows = []
    for block in blocks:
        if block.block_type in ("heading", "subheading"):
            tag = "h2" if block.block_type == "heading" else "h3"
            rows.append(f"<{tag}>{html_mod.escape(block.text)}</{tag}>")
            continue
        ref = _ref(store, block)
        quote = html_mod.escape(block.claims[0].quote) if block.claims else ""
        span = store.get_span(block.claims[0].span_id) if block.claims else None
        chars = f"chars {span.char_start}-{span.char_end}" if span else ""
        rows.append(
            '<div class="row">'
            f'<div class="line"><span class="marker">{BULLET.get(block.block_type, "-")}</span>'
            f'{html_mod.escape(block.text)}<span class="ref">{html_mod.escape(ref)}</span></div>'
            f'<div class="evidence"><q>{quote}</q><span class="chars">{chars}</span></div>'
            "</div>"
        )
    trail = "".join(
        f"<li>{html_mod.escape(t['via'])} → {html_mod.escape(t['to'])} ({html_mod.escape(t['kind'])})</li>"
        for t in evidence.get("graph_trail", [])
    ) or "<li>none added</li>"
    decisions = "".join(
        f"<li><b>{html_mod.escape(d['stage'])}</b> {html_mod.escape(d['decision'])}</li>" for d in trace.decisions
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>{html_mod.escape(section_id)} {html_mod.escape(title)}</title>
<style>
 body{{font:16px/1.5 -apple-system,Segoe UI,Roboto,sans-serif;margin:0;background:#faf9f6;color:#1c2234}}
 header{{padding:18px 24px;background:#fff;border-bottom:1px solid #e2e5ec}}
 h1{{margin:0;font-size:20px}} .band{{color:#6b7280;font-size:13px}}
 main{{padding:8px 0}}
 .notes{{padding:0 24px}}
 .row{{display:grid;grid-template-columns:1fr 1fr;border-bottom:1px solid #f0f0f2}}
 .line{{padding:8px 12px 8px 24px;position:relative}}
 .marker{{position:absolute;left:4px;color:#8b93a7}}
 .ref{{display:block;font-size:12px;color:#8b93a7}}
 .evidence{{padding:8px 24px;border-left:1px solid #e2e5ec;font-size:13px;color:#3b4256;background:#fdfdfb}}
 .chars{{display:block;font-size:11px;color:#9aa2b1}}
 footer{{padding:18px 24px;font-size:13px;color:#4b5265;background:#fff;border-top:1px solid #e2e5ec}}
 h2{{font-size:17px;margin:18px 0 6px;padding-left:24px}}
 h3{{font-size:15px;margin:14px 0 4px;padding-left:24px;color:#3b4256}}
</style></head><body>
<header><h1>{html_mod.escape(section_id)} {html_mod.escape(title)}</h1>
<div class="band">depth: {html_mod.escape(band)} · mode: {html_mod.escape(evidence.get('mode',''))} · evidence {evidence.get('tokens',0)} tokens</div></header>
<main><section class="notes">{''.join(rows)}</section></main>
<footer><b>Graph trail</b><ul>{trail}</ul><b>Decisions</b><ul>{decisions}</ul></footer>
</body></html>
"""
