"""BM25 sparse encoders for Qdrant.

Both backends implement the same scheme as FastEmbed's ``Qdrant/bm25``:

* documents: one weight per (stemmed, stopword-filtered) token
      w(t, d) = tf * (k1 + 1) / (tf + k1 * (1 - b + b * |d| / avgdl))
* queries:   weight 1.0 per unique token
* the collection's sparse vector is created with ``Modifier.IDF`` so Qdrant
  multiplies in the inverse document frequency at query time, computed over
  the live collection.  dot(q, d) * idf therefore equals the BM25 score.

``fastembed`` is used when its model files can be fetched; otherwise the
built-in encoder (same formula, Snowball stemmer, murmur3 token ids) is used.
An index is always queried with the encoder that built it (see the index
signature in qdrant_store.py).
"""

from __future__ import annotations

import logging
import re
import threading
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

from app.core.config import get_settings

log = logging.getLogger(__name__)

# Snowball English stopword list (as used by FastEmbed's BM25)
_STOP = frozenset(
    """a about above after again against all am an and any are as at be because been before being below between both but
    by can did do does doing don down during each few for from further had has have having he her here hers herself him
    himself his how i if in into is it its itself just me more most my myself no nor not now of off on once only or other
    our ours ourselves out over own s same she should so some such t than that the their theirs them themselves then
    there these they this those through to too under until up very was we were what when where which while who whom why
    will with you your yours yourself yourselves""".split()
)
_TOKEN_RE = re.compile(r"[a-z0-9]+(?:[-.][a-z0-9]+)*")


@dataclass
class SparseVec:
    indices: list[int]
    values: list[float]


class SparseEncoder:
    name: str
    backend: str
    fallback_reason: str | None = None

    @property
    def is_fallback(self) -> bool:
        return self.backend != "fastembed"

    def encode_documents(self, texts: list[str]) -> list[SparseVec]:  # pragma: no cover
        raise NotImplementedError

    def encode_query(self, text: str) -> SparseVec:  # pragma: no cover
        raise NotImplementedError

    @property
    def signature(self) -> str:
        return f"{self.backend}:{self.name}"


class FastEmbedBM25(SparseEncoder):
    backend = "fastembed"

    def __init__(self, model_name: str):
        from fastembed import SparseTextEmbedding

        self.name = model_name
        self.model = SparseTextEmbedding(model_name=model_name, cache_dir=str(get_settings().model_cache_dir / "fastembed"))

    def encode_documents(self, texts: list[str]) -> list[SparseVec]:
        return [SparseVec(e.indices.tolist(), e.values.tolist()) for e in self.model.embed(texts)]

    def encode_query(self, text: str) -> SparseVec:
        e = next(iter(self.model.query_embed(text)))
        return SparseVec(e.indices.tolist(), e.values.tolist())


class BuiltinBM25(SparseEncoder):
    backend = "builtin"
    name = "bm25-snowball-murmur3"

    def __init__(self, k1: float = 1.2, b: float = 0.75, avg_len: float = 256.0):
        self.k1, self.b, self.avg_len = k1, b, avg_len
        try:
            from py_rust_stemmers import SnowballStemmer

            self._stem = SnowballStemmer("english").stem_word
        except Exception:  # noqa: BLE001
            self._stem = lambda w: w
        try:
            import mmh3

            self._hash = lambda t: abs(mmh3.hash(t))
        except Exception:  # noqa: BLE001
            import zlib

            self._hash = lambda t: zlib.crc32(t.encode())

    def tokens(self, text: str) -> list[str]:
        out = []
        for tok in _TOKEN_RE.findall(text.lower()):
            # keep identifiers like "fin-pol-003" whole AND as parts
            parts = [tok] + (tok.replace(".", "-").split("-") if ("-" in tok or "." in tok) else [])
            for p in parts:
                if p and p not in _STOP and (len(p) > 1 or p.isdigit()):
                    out.append(self._stem(p))
        return out

    def encode_documents(self, texts: list[str]) -> list[SparseVec]:
        res = []
        for text in texts:
            toks = self.tokens(text)
            tf = Counter(self._hash(t) for t in toks)
            dl = len(toks) or 1
            norm = self.k1 * (1 - self.b + self.b * dl / self.avg_len)
            idx = sorted(tf)
            res.append(SparseVec(idx, [tf[i] * (self.k1 + 1) / (tf[i] + norm) for i in idx]))
        return res

    def encode_query(self, text: str) -> SparseVec:
        idx = sorted({self._hash(t) for t in self.tokens(text)})
        return SparseVec(idx, [1.0] * len(idx))


_lock = threading.Lock()


@lru_cache(maxsize=1)
def _load() -> SparseEncoder:
    s = get_settings()
    if s.sparse_backend in ("auto", "fastembed"):
        try:
            enc = FastEmbedBM25(s.sparse_model)
            enc.encode_query("probe")
            log.info("Sparse encoder: fastembed %s", s.sparse_model)
            return enc
        except Exception as exc:  # noqa: BLE001
            if s.sparse_backend == "fastembed" or not s.allow_model_fallback:
                raise
            reason = f"{type(exc).__name__}: {str(exc).splitlines()[0][:200]}" if str(exc) else type(exc).__name__
            log.warning("FALLBACK: FastEmbed %s unavailable (%s); using the built-in BM25 encoder.", s.sparse_model, reason)
            enc = BuiltinBM25()
            enc.fallback_reason = reason
            return enc
    return BuiltinBM25()


def get_sparse_encoder() -> SparseEncoder:
    with _lock:
        return _load()
