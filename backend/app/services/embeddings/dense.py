"""Dense encoders.

Primary: Sentence Transformers (default all-MiniLM-L6-v2, configurable).
Offline fallback: WordLlama (pretrained, distilled from Llama-2 token
embeddings; ships its weights inside the pip wheel) – used automatically when
the Hugging Face Hub is unreachable so the pipeline stays fully functional.
The active backend is always reported (health endpoint, evaluation results).
"""

from __future__ import annotations

import logging
import threading
from functools import lru_cache

import numpy as np

from app.core.config import get_settings

log = logging.getLogger(__name__)


class DenseEncoder:
    name: str
    backend: str
    dim: int
    # Set when this encoder was loaded because the requested model failed.
    fallback_reason: str | None = None

    @property
    def is_fallback(self) -> bool:
        return self.backend != "sentence-transformers"

    def encode_documents(self, texts: list[str]) -> np.ndarray:  # pragma: no cover - interface
        raise NotImplementedError

    def encode_query(self, text: str) -> np.ndarray:  # pragma: no cover - interface
        raise NotImplementedError

    @property
    def signature(self) -> str:
        return f"{self.backend}:{self.name}:{self.dim}"


class SentenceTransformerEncoder(DenseEncoder):
    backend = "sentence-transformers"

    def __init__(self, model_name: str):
        from sentence_transformers import SentenceTransformer

        self.name = model_name
        cache = get_settings().model_cache_dir / "hf"
        self.model = SentenceTransformer(model_name, device="cpu", cache_folder=str(cache))
        get_dim = getattr(self.model, "get_embedding_dimension", None) or self.model.get_sentence_embedding_dimension
        self.dim = int(get_dim())
        low = model_name.lower()
        if "e5" in low:
            self.q_prefix, self.d_prefix = "query: ", "passage: "
        elif "bge" in low and "m3" not in low:
            self.q_prefix, self.d_prefix = "Represent this sentence for searching relevant passages: ", ""
        else:
            self.q_prefix = self.d_prefix = ""

    def encode_documents(self, texts: list[str]) -> np.ndarray:
        return self.model.encode([self.d_prefix + t for t in texts], batch_size=32, normalize_embeddings=True,
                                 show_progress_bar=False)

    def encode_query(self, text: str) -> np.ndarray:
        return self.model.encode([self.q_prefix + text], normalize_embeddings=True, show_progress_bar=False)[0]


class WordLlamaEncoder(DenseEncoder):
    backend = "wordllama"
    name = "wordllama-l2-supercat-256"

    def __init__(self):
        from wordllama import WordLlama

        cache = get_settings().model_cache_dir / "wordllama"
        self.model = WordLlama.load(cache_dir=str(cache))
        self.dim = int(self.model.embedding.shape[1])
        self._lock = threading.Lock()
        self._word_cache: dict[str, np.ndarray] = {}

    def encode_documents(self, texts: list[str]) -> np.ndarray:
        return np.asarray(self.model.embed(texts, norm=True), dtype=np.float32)

    def encode_query(self, text: str) -> np.ndarray:
        return self.encode_documents([text])[0]

    def word_vectors(self, words: list[str]) -> np.ndarray:
        """Contextless word vectors (cached) – used by the fallback reranker."""
        missing = [w for w in dict.fromkeys(words) if w not in self._word_cache]
        if missing:
            vecs = self.encode_documents(missing)
            with self._lock:
                for w, v in zip(missing, vecs, strict=True):
                    self._word_cache[w] = v
        return np.stack([self._word_cache[w] for w in words]) if words else np.zeros((0, self.dim), dtype=np.float32)


_lock = threading.Lock()


@lru_cache(maxsize=1)
def _load() -> DenseEncoder:
    s = get_settings()
    backend = s.dense_backend
    reason = None
    if backend in ("auto", "sentence-transformers"):
        try:
            enc = SentenceTransformerEncoder(s.dense_model)
            log.info("Dense encoder: sentence-transformers %s (dim=%d)", s.dense_model, enc.dim)
            return enc
        except Exception as exc:  # noqa: BLE001
            if backend == "sentence-transformers" or not s.allow_model_fallback:
                raise
            reason = f"{type(exc).__name__}: {str(exc).splitlines()[0][:200]}" if str(exc) else type(exc).__name__
            log.warning("FALLBACK: Sentence Transformers model %s unavailable (%s); using WordLlama.", s.dense_model, reason)
    enc = WordLlamaEncoder()
    enc.fallback_reason = reason
    log.info("Dense encoder: %s (dim=%d)", enc.name, enc.dim)
    return enc


def get_dense_encoder() -> DenseEncoder:
    with _lock:
        return _load()


def probe() -> dict:
    """Run real inference and check that the embeddings behave like a trained
    model: unit norm, and a paraphrase is closer than an unrelated sentence."""
    import time

    enc = get_dense_encoder()
    t0 = time.perf_counter()
    q = enc.encode_query("How many vacation days do employees get?")
    d = enc.encode_documents(["Employees receive 20 days of annual leave per year.",
                              "Production incidents must be escalated to the on-call engineer."])
    sims = d @ q
    return {"inference_ok": bool(sims[0] > sims[1]) and abs(float(q @ q) - 1.0) < 1e-3,
            "related_sim": round(float(sims[0]), 3), "unrelated_sim": round(float(sims[1]), 3),
            "inference_ms": round((time.perf_counter() - t0) * 1000, 1)}
