"""Second-stage reranking.

Primary: Sentence Transformers ``CrossEncoder`` (default
cross-encoder/ms-marco-MiniLM-L-6-v2). Scores are raw logits – they are NOT
probabilities and thresholds on them are backend specific.

Fallback (when cross-encoder weights cannot be downloaded): a query-document
*interaction* scorer built on the WordLlama token space.  It is explicitly
reported as ``fallback-interaction`` everywhere (health page, evaluation
output) and must not be described as a cross-encoder. Its score in [0, 1]
combines:
  * best-sentence semantic similarity (local evidence rather than chunk average)
  * soft term alignment: for each query term, max cosine to any passage term
    (late interaction, ColBERT-style MaxSim over pretrained word vectors)
  * exact coverage of query terms, with numbers/identifiers weighted higher
"""

from __future__ import annotations

import logging
import re
import threading
from functools import lru_cache

import numpy as np

from app.core.config import get_settings
from app.utils.text import content_terms, linearize_tables

log = logging.getLogger(__name__)


class Reranker:
    name: str
    backend: str
    is_cross_encoder: bool = False

    def score(self, query: str, passages: list[str], payloads: list[dict] | None = None) -> list[float]:  # pragma: no cover
        raise NotImplementedError

    @property
    def signature(self) -> str:
        return f"{self.backend}:{self.name}"

    @property
    def min_score(self) -> float:
        s = get_settings()
        return s.min_rerank_score_cross_encoder if self.is_cross_encoder else s.min_rerank_score_fallback


class CrossEncoderReranker(Reranker):
    backend = "cross-encoder"
    is_cross_encoder = True

    def __init__(self, model_name: str):
        from sentence_transformers import CrossEncoder

        self.name = model_name
        self.model = CrossEncoder(model_name, device="cpu", cache_folder=str(get_settings().model_cache_dir / "hf"))

    def score(self, query: str, passages: list[str], payloads: list[dict] | None = None) -> list[float]:
        if not passages:
            return []
        inputs = []
        for i, p in enumerate(passages):
            meta = payloads[i] if payloads else {}
            prefix = f"{meta.get('title', '')} - {meta.get('section', '')}: " if meta else ""
            inputs.append((query, prefix + p))
        return [float(x) for x in self.model.predict(inputs, batch_size=16, show_progress_bar=False)]


def _stem(w: str) -> str:
    for suf in ("ations", "ation", "ments", "ment", "ings", "ing", "ies", "ed", "es", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)]
    return w


class InteractionReranker(Reranker):
    backend = "fallback-interaction"
    name = "wordllama-maxsim+coverage"

    def __init__(self) -> None:
        from app.services.embeddings.dense import WordLlamaEncoder, get_dense_encoder

        enc = get_dense_encoder()
        self.enc = enc if isinstance(enc, WordLlamaEncoder) else WordLlamaEncoder()

    def score(self, query: str, passages: list[str], payloads: list[dict] | None = None) -> list[float]:
        q_terms = list(dict.fromkeys(content_terms(query)))
        if not passages:
            return []
        if not q_terms:
            return [0.0] * len(passages)
        q_vec = self.enc.encode_query(query)
        q_word_vecs = self.enc.word_vectors(q_terms)
        q_stems = [_stem(t) for t in q_terms]
        q_weight = np.array([2.0 if re.search(r"\d", t) else 1.0 for t in q_terms])
        out = []
        for i, passage in enumerate(passages):
            meta = payloads[i] if payloads else {}
            context = f"{meta.get('title', '')} {meta.get('section', '')}"
            sents = [s for s in linearize_tables(passage) if len(s) > 15][:40] or [passage]
            sent_vecs = self.enc.encode_documents(sents)
            best_sent = float(np.max(sent_vecs @ q_vec))
            d_terms = list(dict.fromkeys(content_terms(passage + " " + context)))
            d_word_vecs = self.enc.word_vectors(d_terms)
            soft = float(np.mean(np.max(q_word_vecs @ d_word_vecs.T, axis=1))) if len(d_terms) else 0.0
            d_stems = {_stem(t) for t in d_terms}
            hits = np.array([1.0 if s in d_stems else 0.0 for s in q_stems])
            exact = float((hits * q_weight).sum() / q_weight.sum())
            out.append(0.4 * best_sent + 0.3 * soft + 0.3 * exact)
        return out


class NoReranker(Reranker):
    backend = "none"
    name = "identity"

    def score(self, query: str, passages: list[str], payloads: list[dict] | None = None) -> list[float]:
        return [1.0 / (i + 1) for i in range(len(passages))]


_lock = threading.Lock()


@lru_cache(maxsize=1)
def _load() -> Reranker:
    s = get_settings()
    if s.reranker_backend == "none":
        return NoReranker()
    if s.reranker_backend in ("auto", "cross-encoder"):
        try:
            r = CrossEncoderReranker(s.reranker_model)
            log.info("Reranker: cross-encoder %s", s.reranker_model)
            return r
        except Exception as exc:  # noqa: BLE001
            if s.reranker_backend == "cross-encoder":
                raise
            log.warning("Cross-encoder unavailable (%s); using fallback interaction reranker.", str(exc).splitlines()[0][:160])
    return InteractionReranker()


def get_reranker() -> Reranker:
    with _lock:
        return _load()
