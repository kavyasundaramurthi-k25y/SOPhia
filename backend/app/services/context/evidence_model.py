"""The evidence model: does this passage answer this question?

The retrieval reranker orders passages. It was trained on web search queries and
scores informal questions far too low, so its scores are no basis for refusing.
This second, stronger cross-encoder reads only the best few passages and decides
whether they are evidence. Its scores are raw logits, not probabilities; the
threshold was chosen on development questions (evaluation/README.md).
"""

from __future__ import annotations

import logging
import threading
import time
from functools import lru_cache

from app.core.config import get_settings

log = logging.getLogger(__name__)


class EvidenceModel:
    def __init__(self, name: str):
        import torch
        from sentence_transformers import CrossEncoder

        self.name = name
        self._raw = torch.nn.Identity()  # raw logits, whatever activation the model card configures
        self.model = CrossEncoder(name, device="cpu", max_length=512, cache_folder=str(get_settings().model_cache_dir / "hf"))

    def score(self, question: str, texts: list[str]) -> list[float]:
        if not texts:
            return []
        out = self.model.predict([(question, t) for t in texts], batch_size=16, show_progress_bar=False, activation_fn=self._raw)
        return [float(x) for x in out]


_lock = threading.Lock()
_fallback_reason: str | None = None


@lru_cache(maxsize=1)
def _load() -> EvidenceModel | None:
    global _fallback_reason
    _fallback_reason = None
    s = get_settings()
    if s.evidence_backend == "lexical":
        return None
    try:
        return EvidenceModel(s.evidence_model)
    except Exception as exc:  # noqa: BLE001
        if s.evidence_backend == "model" or not s.allow_model_fallback:
            raise
        _fallback_reason = f"{type(exc).__name__}: {str(exc).splitlines()[0][:200] if str(exc) else ''}"
        log.warning("FALLBACK: evidence model %s unavailable (%s); using the word-overlap check.", s.evidence_model, _fallback_reason)
        return None


def get_evidence_model() -> EvidenceModel | None:
    """None = no model: the stricter word-overlap check decides instead."""
    with _lock:
        return _load()


def signature() -> str:
    m = get_evidence_model()
    return f"evidence-model:{m.name}" if m else "word-overlap"


def probe() -> dict:
    """Real inference; reports the word-overlap check as what it is."""
    m = get_evidence_model()
    if m is None:
        return {"backend": "word-overlap", "model": None, "fallback": _fallback_reason is not None, "fallback_reason": _fallback_reason,
                "inference_ok": True}
    t0 = time.perf_counter()
    rel, unrel = m.score("How many vacation days do I get?", ["Employees receive 20 days of annual leave per year.",
                                                             "Production incidents are escalated to the on-call engineer."])
    return {"backend": "cross-encoder", "model": m.name, "fallback": False, "inference_ok": rel > unrel,
            "inference_ms": round((time.perf_counter() - t0) * 1000, 1)}
