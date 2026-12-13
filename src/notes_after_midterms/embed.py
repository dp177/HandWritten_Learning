"""Text embeddings.

The design specifies local all-MiniLM-L6-v2 (384 dimensions). That model needs
torch, which is not always installed; when it is missing this falls back to a
deterministic hashed n-gram encoder with the same dimensionality so the rest of
the pipeline and the retrieval comparison still run. The encoder actually used
is recorded on every index and printed in the run report, so a number is never
reported against an encoder it did not use.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

import numpy as np

DIM = 384
_TOKEN = re.compile(r"[a-z0-9]+(?:[.+\-][a-z0-9]+)*")


class Embedder:
    name = "base"
    dim = DIM

    def encode(self, texts: list[str]) -> np.ndarray:
        raise NotImplementedError


class HashingEmbedder(Embedder):
    """Deterministic hashed unigram+bigram encoder. No training, no download.

    It is a real, if weak, bag-of-ngrams encoder: identical text always yields
    identical vectors, and lexical overlap drives similarity. It is here so the
    pipeline runs without torch, not as a claim of parity with MiniLM.
    """

    name = "hashing-ngram-384"
    dim = DIM

    def _vec(self, text: str) -> np.ndarray:
        vec = np.zeros(DIM, dtype=np.float32)
        tokens = _TOKEN.findall(text.lower())
        grams = tokens + [f"{a}_{b}" for a, b in zip(tokens, tokens[1:])]
        for gram in grams:
            h = hashlib.blake2b(gram.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(h[:4], "little") % DIM
            sign = 1.0 if h[4] & 1 else -1.0
            vec[idx] += sign
        norm = float(np.linalg.norm(vec))
        return vec / norm if norm else vec

    def encode(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, DIM), dtype=np.float32)
        return np.vstack([self._vec(t) for t in texts])


class SentenceTransformerEmbedder(Embedder):
    """all-MiniLM-L6-v2, 384 dimensions, when sentence-transformers is present."""

    name = "all-MiniLM-L6-v2"
    dim = 384

    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2") -> None:
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(model_name)

    def encode(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        out = self.model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return np.asarray(out, dtype=np.float32)


def get_embedder(preference: str = "auto") -> Embedder:
    if preference in ("auto", "minilm"):
        try:
            return SentenceTransformerEmbedder()
        except Exception:
            if preference == "minilm":
                raise
    return HashingEmbedder()


class VectorIndex:
    """Row-aligned float matrix plus its span ids, persisted next to the DB."""

    def __init__(self, index_dir: Path, embedder: Embedder) -> None:
        self.dir = index_dir
        self.embedder = embedder
        self.matrix = np.zeros((0, embedder.dim), dtype=np.float32)
        self.ids: list[str] = []

    @property
    def _stem(self) -> Path:
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", self.embedder.name)
        return self.dir / safe

    def build(self, items: list[tuple[str, str]]) -> None:
        self.ids = [i for i, _ in items]
        self.matrix = self.embedder.encode([t for _, t in items])
        self.save()

    def save(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        np.save(self._stem.with_suffix(".npy"), self.matrix)
        self._stem.with_suffix(".ids.json").write_text("\n".join(self.ids) + "\n")

    def load(self) -> bool:
        npy = self._stem.with_suffix(".npy")
        ids = self._stem.with_suffix(".ids.json")
        if not npy.exists() or not ids.exists():
            return False
        self.matrix = np.load(npy)
        self.ids = [line for line in ids.read_text().splitlines() if line]
        return True

    def search(self, query: str, top_k: int, allowed_ids: set[str] | None = None) -> list[tuple[str, float]]:
        """Rank spans by similarity, optionally restricted to a set of span ids.

        Restricting before ranking matters: a neighbour section's best span may be
        far down the global list, and filtering a global top-k afterwards would
        hide it. That is exactly the case the graph is supposed to rescue.
        """
        if not self.ids:
            return []
        q = self.embedder.encode([query])[0]
        scores = self.matrix @ q
        if allowed_ids is not None:
            mask = np.array([1.0 if i in allowed_ids else -np.inf for i in self.ids])
            scores = scores + mask
        order = np.argsort(-scores)[:top_k]
        return [(self.ids[i], float(scores[i])) for i in order if np.isfinite(scores[i])]
