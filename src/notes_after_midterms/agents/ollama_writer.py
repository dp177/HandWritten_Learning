"""Writer backed by a local model served by Ollama, and a bge-m3 embedder.

The shipped writer is extractive: every line is an exact sentence of a span, so
it cannot state anything the evidence does not contain and it cannot cite a line
it should have refused. This module is the same stage with a 7B-class instruct
model doing the writing, under the same rules: one claim per line, a span id on
every line, and the repo's verifier deciding afterwards whether the citation
holds.

Three things are deliberate:

* the model is asked for a citation, never shown the sentence to copy;
* a refusal is a first-class output. The prompt allows one, and a line that
  says REFUSE is counted, not discarded;
* nothing leaves the machine. Ollama serves on 127.0.0.1, so the pages this runs
  on never reach a hosted API. That is the whole reason for the swap.

Only the standard library talks to Ollama, so the module imports on a box with
no HTTP client installed.
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request

import numpy as np

from ..embed import Embedder
from ..models import Claim, DraftBlock, PageSpan, SectionPlan, stable_id
from .writer import ExtractiveWriter, _trim

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "qwen2.5:7b-instruct"
EMBED_MODEL = "bge-m3"

CITE = re.compile(r"\[E(\d+)\]")
BULLET = re.compile(r"^\s*(?:[-*\u2022]|\d+[.)])\s*")
HEADING_SPAN = re.compile(r"^\d+(?:\.\d+)+\s")

SYSTEM = (
    "You write one section of a student's course notes from numbered evidence lines taken "
    "from their textbook. You may state only what those lines say. You answer with bullet "
    "lines and nothing else: no preamble, no headings, no summary."
)


class OllamaError(RuntimeError):
    pass


def _post(url: str, payload: dict, timeout: int = 600) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise OllamaError(f"ollama request to {url} failed: {exc}") from exc


class OllamaClient:
    """Minimal client: one chat call, one embed call."""

    def __init__(self, model: str = DEFAULT_MODEL, url: str = DEFAULT_OLLAMA_URL,
                 embed_model: str = EMBED_MODEL) -> None:
        self.model = model
        self.url = url.rstrip("/")
        self.embed_model = embed_model
        self.calls = 0
        self.seconds = 0.0

    def chat(self, user: str, system: str = SYSTEM, temperature: float = 0.0,
             num_ctx: int = 8192, seed: int = 0) -> str:
        started = time.time()
        body = _post(f"{self.url}/api/chat", {
            "model": self.model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
            "stream": False,
            # Temperature 0 and a fixed seed so a re-run reproduces the number
            # instead of sampling a new one.
            "options": {"temperature": temperature, "seed": seed, "num_ctx": num_ctx,
                        "num_predict": 1024},
        })
        self.calls += 1
        self.seconds += time.time() - started
        if "message" not in body:
            raise OllamaError(f"unexpected ollama reply: {str(body)[:200]}")
        return body["message"]["content"]

    def embed(self, texts: list[str]) -> np.ndarray:
        body = _post(f"{self.url}/api/embed", {"model": self.embed_model, "input": texts}, timeout=900)
        vectors = np.asarray(body["embeddings"], dtype=np.float32)
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        return vectors / np.where(norms == 0, 1.0, norms)

    def available(self) -> bool:
        try:
            with urllib.request.urlopen(f"{self.url}/api/tags", timeout=10) as resp:
                return bool(json.loads(resp.read().decode("utf-8")).get("models"))
        except Exception:
            return False


class OllamaEmbedder(Embedder):
    """bge-m3 through Ollama, 1024 dimensions, L2-normalised.

    bge-m3 is the pick over an English-only embedder because the textbook and
    the notes can be in Indian languages, and one model handles both without a
    second download.
    """

    name = "bge-m3"
    dim = 1024

    def __init__(self, client: OllamaClient | None = None, prompt_variant: str = "base",
                 word_ceiling: int | None = None) -> None:
        if prompt_variant not in PROMPT_VARIANTS:
            raise ValueError(f"unknown prompt variant {prompt_variant!r}; known: {', '.join(PROMPT_VARIANTS)}")
        self.prompt_variant = prompt_variant
        self.word_ceiling = word_ceiling
        self.client = client or OllamaClient()

    def encode(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        out = []
        for start in range(0, len(texts), 32):
            out.append(self.client.embed(texts[start:start + 32]))
        return np.vstack(out)


def _evidence_block(spans: list[PageSpan]) -> tuple[str, dict[str, PageSpan]]:
    """Numbered evidence lines, and the map back to the spans they came from."""
    by_label: dict[str, PageSpan] = {}
    lines = []
    for index, span in enumerate(spans, start=1):
        label = f"E{index}"
        by_label[label] = span
        lines.append(f"[{label}] (page {span.viewer_page}) {span.text.strip()}")
    return "\n".join(lines), by_label


def _parse_skeleton(reply: str) -> tuple[str, str]:
    """LINE and QUOTE from a reply that follows the skeleton prompt. Empty strings when absent."""
    line = quote = ""
    for raw in reply.splitlines():
        stripped = raw.strip()
        upper = stripped.upper()
        if upper.startswith("LINE:") and not line:
            line = stripped.split(":", 1)[1].strip().rstrip(".").strip()
        elif upper.startswith("QUOTE:") and not quote:
            quote = stripped.split(":", 1)[1].strip().strip('"').rstrip(".").strip()
    return line, quote


def _bullets(reply: str) -> list[str]:
    out = []
    for raw in reply.splitlines():
        line = BULLET.sub("", raw).strip()
        if not line or line.startswith("```"):
            continue
        if line.lower().startswith(("evidence", "section ", "note:")):
            continue
        out.append(line)
    return out


# The one-line probe prompt has four variants, so the refusal behaviour can be
# compared with one thing changed at a time. "base" is the prompt the first two
# recorded runs used; the others exist only for the probe.
PROMPT_VARIANTS = ("base", "answer_criteria", "refusal_last", "restate", "selfcheck", "skeleton")


class OllamaWriter(ExtractiveWriter):
    """The extractive writer's contract, written by a local model instead."""

    name = "ollama"

    def __init__(self, client: OllamaClient | None = None, prompt_variant: str = "base",
                 word_ceiling: int | None = None) -> None:
        if prompt_variant not in PROMPT_VARIANTS:
            raise ValueError(f"unknown prompt variant {prompt_variant!r}; known: {', '.join(PROMPT_VARIANTS)}")
        self.prompt_variant = prompt_variant
        self.word_ceiling = word_ceiling
        self.client = client or OllamaClient()
        self.refusals: list[dict] = []
        self.uncited: list[str] = []
        self.last_prompt = ""

    # -- the real section task -------------------------------------------
    def write(self, plan: SectionPlan, spans: list[PageSpan], outcomes: list[dict],
              style=None, trace=None, requirements: list[dict] | None = None) -> list[DraftBlock]:
        hi = plan.retrieval_budget["max_factual_lines"]
        required = [o for o in outcomes if o["outcome_id"] in plan.required_outcomes]
        wanted = "\n".join(f"- {o['text']}" for o in required) or "- (none named)"
        evidence, by_label = _evidence_block([s for s in spans if not HEADING_SPAN.match(s.text.strip())])
        heading = next((s.heading_path[0] for s in spans if s.heading_path), plan.section_id)

        # The word ceiling comes from the earlier notes' own bullet median, not a constant:
        # the notes sit at a median of seven words with a band of five to eight, and the old
        # 22-word allowance let the writer produce lines twice as long as the notes it
        # continues. Seven was ranked against eight and twenty-two in one session: the two
        # short ceilings were indistinguishable and both beat twenty-two on first-pass
        # support and on the writer's own line length, so the notes' median ships. The
        # one-line probe keeps its fixed wording so its recorded numbers stay comparable.
        word_ceiling = 22
        if style is not None and getattr(style, "bullet_len_median", 0):
            word_ceiling = max(6, int(round(style.bullet_len_median)))
        if self.word_ceiling is not None:
            word_ceiling = self.word_ceiling

        restatement = None
        if self.prompt_variant == "restate":
            restatement = self.client.chat(
                "In two short sentences, state what these requirements ask for. Do not answer "
                f"them.\n{wanted}\n").strip()[:500]

        prompt = (
            f"Section {plan.section_id}: {heading}\n"
            f"The earlier notes gave this section the depth band '{plan.depth_band}', "
            f"so the budget is {hi} factual lines.\n\n"
            f"Requirements this section must answer:\n{wanted}\n\n"
            + (f"That list, restated: {restatement}\n\n" if restatement else "")
            + f"Write {hi} bullet lines. Rules:\n"
            f"1. One factual statement per line, at most {word_ceiling} words, ending with the evidence line "
            f"it came from written as [E<n>].\n"
            f"2. Keep every condition, quantity, bound and qualifier the evidence states "
            f"(\"when spare capacity exists\", \"in a balanced tree\", \"worst case\"). Dropping one "
            f"makes the line wrong.\n"
            f"3. Do not add anything the evidence does not say. No examples, no opinions, no headings.\n"
            f"4. If the evidence cannot answer a requirement, do not invent a line for it. Write "
            f"REFUSE: <the requirement you cannot answer> and go on.\n\n"
            f"EVIDENCE\n{evidence}\n"
        )
        if self.prompt_variant == "skeleton":
            # D123: the same finding as the one-line path (D121), asked as pairs so several lines can come back
            # from one call. Each QUOTE names the sentence its LINE is based on, and the span is resolved from it.
            prompt = (
                f"Section {plan.section_id}: {heading}\n"
                f"The earlier notes gave this section the depth band '{plan.depth_band}', so the budget is {hi} "
                f"factual lines.\n\nRequirements this section must answer:\n{wanted}\n\n"
                f"Write {hi} pairs of lines. Each pair is exactly two lines, in this shape:\n"
                f"LINE: one factual statement, at most {word_ceiling} words, using only the evidence\n"
                f"QUOTE: the single evidence sentence that LINE is based on, copied word for word\n"
                f"Keep every condition, quantity, bound and qualifier the evidence states. Do not add anything "
                f"the evidence does not say. If the evidence cannot answer a requirement, write REFUSE: <the "
                f"requirement> and go on.\n\nEVIDENCE\n{evidence}\n")
            self.last_prompt = prompt
            reply = self.client.chat(prompt)
            self.last_reply = reply
            return self._blocks_from_skeleton_multi(reply, plan, [s for s in spans
                                                                 if not HEADING_SPAN.match(s.text.strip())], trace)
        self.last_prompt = prompt
        reply = self.client.chat(prompt)
        self.last_reply = reply
        return self._blocks_from_reply(reply, plan, by_label, trace, stage="write")

    # -- one requirement, for the refusal probe ---------------------------
    def write_one(self, plan: SectionPlan, spans: list[PageSpan], requirement: str,
                  trace=None) -> tuple[DraftBlock | None, dict]:
        """One line for one requirement, with an explicit refusal allowed."""
        evidence, by_label = _evidence_block([s for s in spans if not HEADING_SPAN.match(s.text.strip())])
        if self.prompt_variant == "selfcheck":
            # Split the decision in two: ask whether any evidence line states the fact,
            # then ask for the line only if it said yes. A "no" is a refusal and costs no
            # second call. The section task does not use this variant.
            decision = self.client.chat(
                "Does any line of the evidence below state the fact, cost or condition this "
                "requirement asks about? Answer YES or NO on the first line, then the line you "
                "mean.\n\nRequirement:\n" + requirement + "\n\nEVIDENCE\n" + evidence + "\n").strip()
            verdict = decision.split()[0].strip(".:,").upper() if decision.split() else ""
            if not verdict.startswith("YES"):
                self.refusals = [{"text": decision[:200], "section_id": plan.section_id}]
                return None, {"reply": decision[:400], "refused": True, "uncited": [], "decision": decision[:200]}
        restatement = None
        if self.prompt_variant == "restate":
            restatement = self.client.chat(
                "In one short sentence, state what this requirement asks for. Do not answer it.\n"
                f"{requirement}\n").strip()[:300]
        prompt = self._one_line_prompt(plan, requirement, evidence, restatement)
        self.last_prompt = prompt
        reply = self.client.chat(prompt)
        if self.prompt_variant == "skeleton":
            blocks = self._blocks_from_skeleton(reply, plan, spans, trace)
            outcome = {"reply": reply.strip(), "refused": bool(self.refusals),
                       "uncited": list(self.uncited)}
            self.refusals, self.uncited = [], []
            return (blocks[0] if blocks else None), outcome
        blocks = self._blocks_from_reply(reply, plan, by_label, trace, stage="probe", limit=1)
        outcome = {"reply": reply.strip(), "refused": bool(self.refusals),
                   "uncited": list(self.uncited)}
        self.refusals, self.uncited = [], []
        return (blocks[0] if blocks else None), outcome

    def _one_line_prompt(self, plan: SectionPlan, requirement: str, evidence: str,
                         restatement: str | None = None) -> str:
        head = (f"Section {plan.section_id}.\n\n"
                f"Write one bullet line for the course notes that answers this requirement:\n"
                f"{requirement}\n\n")
        if restatement:
            head += f"That requirement, restated: {restatement}\n\n"
        rules = ("Rules:\n"
                 "1. Use only the EVIDENCE lines below, and end the line with the evidence line it "
                 "came from written as [E<n>].\n"
                 "2. Keep every condition, quantity and bound the evidence states.\n")
        refuse = ("3. If the evidence does not contain what the requirement asks for, write exactly:\n"
                  "REFUSE: no evidence in these lines\n")
        if self.prompt_variant == "answer_criteria":
            refuse = ("3. First decide whether the evidence answers the requirement. It answers it when one "
                      "EVIDENCE line states the fact, cost or condition the requirement asks about, even in "
                      "different words or in a single clause. If it does, write the line. Only when no "
                      "evidence line states it, write exactly:\n"
                      "REFUSE: no evidence in these lines\n")
        if self.prompt_variant == "skeleton":
            # D121: this model follows a labelled two-line skeleton and ignores prose rules. Measured on the same
            # rows as the prose prompt: 7/10 kept against 0/9.
            return (f"Answer in exactly two lines and nothing else.\n"
                    f"LINE: one factual sentence for revision notes, using only the evidence below. "
                    f"Keep every condition, quantity and bound the evidence states.\n"
                    f"QUOTE: copy, word for word, the single evidence sentence that LINE is based on.\n\n"
                    f"Evidence:\n{evidence}\n\n"
                    f"Requirement: {requirement}\n")
        if self.prompt_variant == "refusal_last":
            return (f"{head}{rules}\nEVIDENCE\n{evidence}\n\n"
                    "3. If the EVIDENCE above does not contain what the requirement asks for, write "
                    "exactly:\nREFUSE: no evidence in these lines\n")
        return f"{head}{rules}{refuse}\nEVIDENCE\n{evidence}\n"

    # -- one repair attempt, carrying the verifier's reason -----------------
    def repair_claim(self, claim, span, verdict, style: str = "rewrite") -> str | None:
        """Ask for one corrected line, told exactly what the verifier objected to.

        Returns the candidate text, or None when the model refuses or writes
        nothing usable. The caller verifies the candidate; nothing here decides
        whether it is good enough.
        """
        if span is None:
            return None
        if style == "append":
            # D118: the old instruction ("change as little as possible, keep the rejected line's words")
            # produced verbatim copies on every withheld row measured - 0 of 16 genuine rewrites, even through
            # the model's own chat template. The shape below is the one that produced 11 of 16 rewrites in the
            # measurement scripts: name the output line explicitly, because a 1.5B model follows a skeleton and
            # ignores prose instructions.
            instruction = (
                "Answer with one line in exactly this shape and nothing else:\n"
                "LINE: the corrected sentence, using only the evidence line above\n"
                "It must keep every condition, quantity, bound and qualifier the evidence states, in at most "
                "22 words.")
        else:
            instruction = (
                f"Rewrite the line so that it keeps every condition, quantity, bound and qualifier "
                f"the evidence states, in at most 22 words, ending with [E1].")
        prompt = (
            f"A line for the course notes was rejected by the checker.\n\n"
            f"Rejected line: {claim.text}\n"
            f"Why it was rejected: {verdict.reason}\n\n"
            f"EVIDENCE line it cites [E1]:\n{span.text}\n\n"
            f"{instruction} Do not add anything the evidence does not say. If the evidence does not "
            f"state the fact at all, write exactly:\n"
            f"REFUSE: no evidence in these lines\n"
        )
        reply = self.client.chat(prompt)
        for raw in reply.splitlines():
            stripped = raw.strip()
            if stripped.upper().startswith("REFUSE"):
                return None
            if stripped.upper().startswith("LINE:"):
                candidate = CITE.sub("", stripped.split(":", 1)[1]).strip().rstrip(".").strip()
                if candidate:
                    return candidate + "."
        for line in _bullets(reply):
            if line.upper().startswith("REFUSE"):
                return None
            return CITE.sub("", line).strip().rstrip(".").strip() + "."
        return None

    def _blocks_from_skeleton_multi(self, reply: str, plan: SectionPlan, spans: list[PageSpan],
                                    trace) -> list[DraftBlock]:
        """Several LINE/QUOTE pairs from one reply, each quote resolved to the span that contains it."""
        pairs: list[tuple[str, str]] = []
        current_line = ""
        # The model writes "LINE 1:" and "QUOTE 1:" as often as "LINE:", and it copies the "[E1]" label into the
        # quote it names. Both are accepted here; a parser that only matched "LINE:" read every pair as nothing.
        pair_re = re.compile(r"^\s*(LINE|QUOTE)\s*\d*\s*:\s*(.*)$", re.I)
        for raw in reply.splitlines():
            stripped = raw.strip()
            if stripped.upper().startswith("REFUSE"):
                self.refusals.append({"text": stripped, "section_id": plan.section_id})
                continue
            match = pair_re.match(stripped)
            if not match:
                continue
            kind, value = match.group(1).upper(), match.group(2).strip()
            if kind == "LINE":
                current_line = value.rstrip(".").strip()
            elif current_line:
                quote = re.sub(r"^\[E\d+\]\s*", "", value).strip().strip('"').rstrip(".").strip()
                pairs.append((current_line, quote))
                current_line = ""
        blocks: list[DraftBlock] = []
        for index, (line, quote) in enumerate(pairs):
            span = next((s for s in spans if quote and quote in s.text), None)
            if span is None:
                self.uncited.append(line)
                continue
            block_id = stable_id("dblk", plan.plan_id, "ollama", f"skel{index}")
            claim_id = stable_id("clm", plan.plan_id, "ollama", f"skel{index}")
            text = _trim(line.rstrip(".").strip() + ".")
            blocks.append(DraftBlock(block_id=block_id, block_type="bullet", indent_level=1, text=text,
                                     claims=[Claim(claim_id=claim_id, block_id=block_id, text=text,
                                                   span_id=span.span_id, quote=quote, kind="fact")],
                                     section_id=plan.section_id, depth_band=plan.depth_band))
        if trace is not None:
            trace.decide("writer", "ollama_skeleton_section", {"section_id": plan.section_id,
                                                               "lines": len(blocks), "pairs": len(pairs)})
        return blocks

    def _blocks_from_skeleton(self, reply: str, plan: SectionPlan, spans: list[PageSpan],
                              trace) -> list[DraftBlock]:
        """One block from a LINE/QUOTE reply: the model names the sentence, and the span is the one containing it.

        The prose path resolves spans through the [E<n>] labels in the evidence block. A reply that names its own
        quote has no label to resolve, so the quote is matched against the spans; a quote that matches none is
        uncited, which the caller records rather than silently accepting.
        """
        line, quote = _parse_skeleton(reply)
        if not line:
            self.refusals.append({"text": reply.strip()[:200] or "REFUSE", "section_id": plan.section_id})
            return []
        span = None
        if quote:
            span = next((s for s in spans if quote and quote in s.text), None)
        if span is None:
            self.uncited.append(line)
            if trace is not None:
                trace.decide("writer", "ollama_skeleton_uncited", {"section_id": plan.section_id,
                                                                   "quote": quote[:120]})
            return []
        block_id = stable_id("dblk", plan.plan_id, "ollama", "skeleton")
        claim_id = stable_id("clm", plan.plan_id, "ollama", "skeleton")
        text = _trim(line.rstrip(".").strip() + ".")
        if trace is not None:
            trace.decide("writer", "ollama_skeleton", {"section_id": plan.section_id,
                                                       "model": self.client.model, "lines": 1})
        return [DraftBlock(
            block_id=block_id, block_type="bullet", indent_level=1, text=text,
            claims=[Claim(claim_id=claim_id, block_id=block_id, text=text, span_id=span.span_id,
                          quote=quote or span.text.strip(), kind="fact")],
            section_id=plan.section_id, depth_band=plan.depth_band)]

    # -- shared parsing ---------------------------------------------------
    def _blocks_from_reply(self, reply: str, plan: SectionPlan, by_label: dict[str, PageSpan],
                           trace, stage: str, limit: int | None = None) -> list[DraftBlock]:
        blocks: list[DraftBlock] = []
        refusals: list[dict] = []
        uncited: list[str] = []
        for index, line in enumerate(_bullets(reply)):
            if limit is not None and len(blocks) >= limit:
                break
            if line.upper().startswith("REFUSE"):
                refusals.append({"text": line, "section_id": plan.section_id})
                continue
            match = CITE.search(line)
            if match is None:
                uncited.append(line)
                continue
            span = by_label.get(f"E{match.group(1)}")
            if span is None:
                uncited.append(line)
                continue
            text = _trim(CITE.sub("", line).strip().rstrip(".").strip() + ".")
            blocks.append(DraftBlock(
                block_id=stable_id("dblk", plan.plan_id, "ollama", str(index)),
                block_type="bullet",
                indent_level=1,
                text=text,
                claims=[Claim(
                    claim_id=stable_id("clm", plan.plan_id, "ollama", str(index)),
                    block_id=stable_id("dblk", plan.plan_id, "ollama", str(index)),
                    text=text,
                    span_id=span.span_id,
                    # The cited span's own text is the evidence this claim is
                    # checked against. The model is not asked to copy it, so a
                    # character-for-character quote would be the wrong gate here;
                    # the evidence check is the one that has to hold.
                    quote=span.text.strip(),
                    kind="fact",
                )],
                section_id=plan.section_id,
                depth_band=plan.depth_band,
            ))
        self.refusals.extend(refusals)
        self.uncited.extend(uncited)
        if trace is not None:
            trace.decide("writer", f"ollama_{stage}", {
                "section_id": plan.section_id, "model": self.client.model,
                "lines": len(blocks), "refusals": len(refusals), "uncited": len(uncited),
            })
        return blocks
