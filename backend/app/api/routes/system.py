from __future__ import annotations

import time

from fastapi import APIRouter, Depends
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.deps import current_user, require_admin, require_technical
from app.core.config import get_settings
from app.core.security import DEMO_USERS, User, issue_token
from app.database.session import get_db
from app.models.orm import Document
from app.schemas.api import LoginRequest, LoginResponse, UserOut
from app.services.analytics.service import overview, retrieval_activity
from app.services.generation.llm import get_llm
from app.utils import metrics
from app.utils.text import token_counter_name

router = APIRouter()


# ------------------------------------------------------------------ auth
@router.post("/auth/login", response_model=LoginResponse, tags=["auth"], summary="Demo sign-in (no password)")
def login(body: LoginRequest):
    token = issue_token(body.username)
    return {"token": token, "user": DEMO_USERS[body.username].to_dict()}


@router.get("/auth/me", response_model=UserOut, tags=["auth"])
def me(user: User = Depends(current_user)):
    return user.to_dict()


@router.get("/auth/users", response_model=list[UserOut], tags=["auth"], summary="Demo accounts")
def users():
    return [u.to_dict() for u in DEMO_USERS.values()]


# ------------------------------------------------------------- analytics
@router.get("/analytics/overview", tags=["analytics"])
def analytics_overview(db: Session = Depends(get_db), user: User = Depends(require_admin)):
    return overview(db)


@router.get("/analytics/retrieval", tags=["analytics"])
def analytics_retrieval(db: Session = Depends(get_db), user: User = Depends(require_technical)):
    return retrieval_activity(db)


# ---------------------------------------------------------------- system
def _component(fn) -> dict:
    t0 = time.perf_counter()
    try:
        detail = fn()
        return {"status": "ok", "detail": detail, "latency_ms": round((time.perf_counter() - t0) * 1000, 1)}
    except Exception as exc:  # noqa: BLE001
        return {"status": "error", "detail": str(exc)[:300], "latency_ms": round((time.perf_counter() - t0) * 1000, 1)}


@router.get("/system/health", tags=["system"], summary="Liveness and component health")
def health(db: Session = Depends(get_db)):
    from app.services.embeddings.dense import get_dense_encoder
    from app.services.embeddings.sparse import get_sparse_encoder
    from app.services.reranking.reranker import get_reranker
    from app.services.retrieval.qdrant_store import get_store

    def qdrant():
        ok, detail = get_store().healthy()
        if not ok:
            raise RuntimeError(detail)
        return detail

    def database():
        db.execute(text("SELECT 1"))
        return get_settings().resolved_database_url.split("://")[0]

    def dense():
        e = get_dense_encoder()
        return {"backend": e.backend, "model": e.name, "dim": e.dim,
                "fallback": e.backend != "sentence-transformers"}

    def sparse():
        e = get_sparse_encoder()
        return {"backend": e.backend, "model": e.name}

    def reranker():
        r = get_reranker()
        return {"backend": r.backend, "model": r.name, "is_cross_encoder": r.is_cross_encoder}

    def llm():
        p = get_llm()
        return {"provider": p.name, "model": p.model or None, "configured": p.available,
                "mode": "llm" if p.available else "extractive (retrieval-only)"}

    def indexing():
        docs = list(db.scalars(select(Document)))
        return {"documents": len(docs), "ready": sum(d.processing_status == "ready" for d in docs),
                "in_progress": sum(d.processing_status not in ("ready", "failed") for d in docs),
                "failed": sum(d.processing_status == "failed" for d in docs)}

    comps = {"database": _component(database), "qdrant": _component(qdrant), "embedding_model": _component(dense),
             "sparse_model": _component(sparse), "reranker": _component(reranker), "llm": _component(llm),
             "indexing": _component(indexing)}
    overall = "ok" if all(c["status"] == "ok" for c in comps.values()) else "degraded"
    return {"status": overall, "version": "1.0.0", "token_counter": token_counter_name(), "components": comps}


@router.get("/system/metrics", tags=["system"], summary="Request latency measured by this process")
def system_metrics(user: User = Depends(require_technical)):
    return metrics.snapshot()
