"""Dense, BM25 and hybrid (Qdrant-native RRF) retrieval.

Hybrid search is a single Qdrant ``query_points`` call: two ``Prefetch``
branches (dense + sparse BM25, each with its own top-k and the same payload
filter) fused server-side with Reciprocal Rank Fusion:

    RRF(d) = sum_i 1 / (k + rank_i(d))      with rank_i 0-based, as in Qdrant
                                             (the paper's 1-based form shifts every
                                             score but gives the same ordering)

When ``inspect`` is requested (evaluation playground, chat provenance) the
two branches are additionally executed on their own so every fused hit can
be annotated with its dense and BM25 rank.  ``reference_rrf`` re-implements
the formula in Python and is used by the tests to check Qdrant's fusion.
"""

from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass, field

from qdrant_client import models

from app.core.config import get_settings
from app.core.security import User
from app.services.embeddings.dense import get_dense_encoder
from app.services.embeddings.sparse import get_sparse_encoder
from app.services.reranking.reranker import get_reranker
from app.services.retrieval.filters import SearchScope, build_filter
from app.services.retrieval.qdrant_store import DENSE, SPARSE, get_store

MODES = ("dense", "sparse", "hybrid", "hybrid_rerank")


@dataclass
class Hit:
    chunk_id: str
    payload: dict
    score: float
    rank: int
    dense_rank: int | None = None
    dense_score: float | None = None
    sparse_rank: int | None = None
    sparse_score: float | None = None
    fused_rank: int | None = None
    fused_score: float | None = None
    rerank_score: float | None = None
    rerank_rank: int | None = None

    @property
    def text(self) -> str:
        return self.payload.get("text", "")

    def to_dict(self) -> dict:
        p = self.payload
        return {
            "chunk_id": self.chunk_id,
            "document_id": p.get("document_id"),
            "title": p.get("title"),
            "policy_id": p.get("policy_id"),
            "version": p.get("version"),
            "status": p.get("status"),
            "department": p.get("department"),
            "effective_date": p.get("effective_date"),
            "page": p.get("page_number"),
            "page_end": p.get("page_end"),
            "section": p.get("section"),
            "text": p.get("text"),
            "score": self.score,
            "rank": self.rank,
            "dense_rank": self.dense_rank,
            "dense_score": self.dense_score,
            "sparse_rank": self.sparse_rank,
            "sparse_score": self.sparse_score,
            "fused_rank": self.fused_rank,
            "fused_score": self.fused_score,
            "rerank_score": self.rerank_score,
            "rerank_rank": self.rerank_rank,
        }


@dataclass
class RetrievalResult:
    query: str
    mode: str
    final: list[Hit]
    dense: list[Hit] = field(default_factory=list)
    sparse: list[Hit] = field(default_factory=list)
    fused: list[Hit] = field(default_factory=list)
    reranked: list[Hit] = field(default_factory=list)
    timings_ms: dict = field(default_factory=dict)
    config: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "query": self.query,
            "mode": self.mode,
            "final": [h.to_dict() for h in self.final],
            "dense": [h.to_dict() for h in self.dense],
            "sparse": [h.to_dict() for h in self.sparse],
            "fused": [h.to_dict() for h in self.fused],
            "reranked": [h.to_dict() for h in self.reranked],
            "timings_ms": self.timings_ms,
            "config": self.config,
        }


def reference_rrf(rankings: list[list[str]], k: int = 60) -> list[tuple[str, float]]:
    """Pure-Python RRF using Qdrant's convention (0-based ranks)."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, cid in enumerate(ranking):
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))


def _to_hits(points) -> list[Hit]:
    return [Hit(p.payload["chunk_id"], p.payload, float(p.score), i) for i, p in enumerate(points, start=1)]


def _dedupe(hits: list[Hit]) -> list[Hit]:
    """Remove repeated identical passages of the same policy (e.g. an unchanged
    "Purpose" clause present in two versions); keep the better ranked one."""
    seen, out = set(), []
    for h in hits:
        key = (h.payload.get("policy_id"), hashlib.sha1(re.sub(r"\W+", " ", h.text.lower()).encode()).hexdigest())
        if key in seen:
            continue
        seen.add(key)
        out.append(h)
    for i, h in enumerate(out, start=1):
        h.rank = i
    return out


class HybridRetriever:
    def __init__(self) -> None:
        self.store = get_store()

    def _encode(self, query: str):
        t0 = time.perf_counter()
        dv = [float(x) for x in get_dense_encoder().encode_query(query)]
        t1 = time.perf_counter()
        sv = get_sparse_encoder().encode_query(query)
        t2 = time.perf_counter()
        return dv, models.SparseVector(indices=sv.indices, values=sv.values), (t1 - t0) * 1000, (t2 - t1) * 1000

    def search(
        self,
        query: str,
        *,
        user: User | None = None,
        scope: SearchScope | None = None,
        mode: str = "hybrid_rerank",
        dense_k: int | None = None,
        sparse_k: int | None = None,
        rrf_k: int | None = None,
        fused_limit: int | None = None,
        rerank_top_n: int | None = None,
        inspect: bool = False,
    ) -> RetrievalResult:
        if mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        s = get_settings()
        dense_k = dense_k or s.dense_top_k
        sparse_k = sparse_k or s.sparse_top_k
        rrf_k = rrf_k or s.rrf_k
        fused_limit = fused_limit or s.fused_candidates
        rerank_top_n = rerank_top_n or s.rerank_top_n
        flt = build_filter(user, scope or SearchScope())
        client, col = self.store.client, self.store.collection
        timings: dict[str, float] = {}

        t_start = time.perf_counter()
        dv, sv, t_de, t_se = self._encode(query)
        timings["encode_dense"], timings["encode_sparse"] = round(t_de, 2), round(t_se, 2)

        dense_hits: list[Hit] = []
        sparse_hits: list[Hit] = []
        if mode == "dense" or inspect:
            t0 = time.perf_counter()
            dense_hits = _to_hits(client.query_points(col, query=dv, using=DENSE, limit=dense_k, query_filter=flt,
                                                      with_payload=True).points)
            timings["dense_search"] = round((time.perf_counter() - t0) * 1000, 2)
        if mode == "sparse" or inspect:
            t0 = time.perf_counter()
            sparse_hits = _to_hits(client.query_points(col, query=sv, using=SPARSE, limit=sparse_k, query_filter=flt,
                                                       with_payload=True).points)
            timings["sparse_search"] = round((time.perf_counter() - t0) * 1000, 2)

        fused: list[Hit] = []
        if mode in ("hybrid", "hybrid_rerank"):
            t0 = time.perf_counter()
            res = client.query_points(
                col,
                prefetch=[
                    models.Prefetch(query=dv, using=DENSE, limit=dense_k, filter=flt),
                    models.Prefetch(query=sv, using=SPARSE, limit=sparse_k, filter=flt),
                ],
                query=models.RrfQuery(rrf=models.Rrf(k=rrf_k)),
                limit=fused_limit,
                query_filter=flt,
                with_payload=True,
            )
            fused = _to_hits(res.points)
            timings["hybrid_rrf_search"] = round((time.perf_counter() - t0) * 1000, 2)
            dmap = {h.chunk_id: h for h in dense_hits}
            smap = {h.chunk_id: h for h in sparse_hits}
            for h in fused:
                h.fused_rank, h.fused_score = h.rank, h.score
                if h.chunk_id in dmap:
                    h.dense_rank, h.dense_score = dmap[h.chunk_id].rank, dmap[h.chunk_id].score
                if h.chunk_id in smap:
                    h.sparse_rank, h.sparse_score = smap[h.chunk_id].rank, smap[h.chunk_id].score
            fused = _dedupe(fused)
            for h in fused:
                h.fused_rank = h.rank

        for h in dense_hits:
            h.dense_rank, h.dense_score = h.rank, h.score
        for h in sparse_hits:
            h.sparse_rank, h.sparse_score = h.rank, h.score

        reranked: list[Hit] = []
        if mode == "hybrid_rerank" and fused:
            t0 = time.perf_counter()
            reranker = get_reranker()
            scores = reranker.score(query, [h.text for h in fused], [h.payload for h in fused])
            for h, sc in zip(fused, scores, strict=True):
                h.rerank_score = float(sc)
            order = sorted(fused, key=lambda h: (-(h.rerank_score or 0.0), h.fused_rank or 0))
            reranked = [
                Hit(h.chunk_id, h.payload, h.rerank_score or 0.0, i, h.dense_rank, h.dense_score, h.sparse_rank,
                    h.sparse_score, h.fused_rank, h.fused_score, h.rerank_score, i)
                for i, h in enumerate(order, start=1)
            ]
            timings["rerank"] = round((time.perf_counter() - t0) * 1000, 2)

        if mode == "dense":
            final = _dedupe(dense_hits)
        elif mode == "sparse":
            final = _dedupe(sparse_hits)
        elif mode == "hybrid":
            final = fused
        else:
            final = reranked[:rerank_top_n]
        timings["total"] = round((time.perf_counter() - t_start) * 1000, 2)

        return RetrievalResult(
            query=query,
            mode=mode,
            final=final,
            dense=dense_hits,
            sparse=sparse_hits,
            fused=fused,
            reranked=reranked,
            timings_ms=timings,
            config={"dense_k": dense_k, "sparse_k": sparse_k, "rrf_k": rrf_k, "fused_limit": fused_limit,
                    "rerank_top_n": rerank_top_n, "reranker": get_reranker().signature if mode == "hybrid_rerank" else None,
                    "dense_model": get_dense_encoder().signature, "sparse_model": get_sparse_encoder().signature},
        )


_retriever: HybridRetriever | None = None


def get_retriever() -> HybridRetriever:
    global _retriever
    if _retriever is None:
        _retriever = HybridRetriever()
    return _retriever


def reset_retriever() -> None:
    global _retriever
    _retriever = None
