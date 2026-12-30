from __future__ import annotations

import time

from fastapi import APIRouter, Depends
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.deps import current_user, optional_user, require_admin, require_technical
from app.core import ratelimit
from app.core.config import get_settings
from app.core.errors import Conflict, NotFoundError, ValidationFailed
from app.core.security import DEMO_USERS, User, authenticate, hash_password, issue_token
from app.database.session import get_db
from app.models.orm import Document, UserAccount
from app.schemas.api import AccountCreate, AccountPatch, LoginRequest, LoginResponse, UserOut
from app.services.analytics.service import dashboard, overview, retrieval_activity
from app.services.generation.llm import get_llm, last_call
from app.utils import metrics
from app.utils.text import token_counter_name

router = APIRouter()


# ------------------------------------------------------------------ auth
@router.post("/auth/login", response_model=LoginResponse, tags=["auth"], summary="Sign in",
             dependencies=[Depends(ratelimit.limit_login)])
def login(body: LoginRequest):
    if get_settings().resolved_auth_mode == "password":
        ratelimit.check(f"login-user:{body.username.lower()}", get_settings().rate_limit_login_user_per_min)
    user = authenticate(body.username, body.password)
    return {"token": issue_token(user.username), "user": user.to_dict()}


@router.get("/auth/config", tags=["auth"], summary="How users sign in to this server")
def auth_config():
    return {"mode": get_settings().resolved_auth_mode}


@router.get("/auth/me", response_model=UserOut, tags=["auth"])
def me(user: User = Depends(current_user)):
    return user.to_dict()


@router.get("/auth/users", response_model=list[UserOut], tags=["auth"], summary="Demo accounts (empty in password mode)")
def users():
    if get_settings().resolved_auth_mode == "password":
        return []
    return [u.to_dict() for u in DEMO_USERS.values()]


def _require_password_mode() -> None:
    if get_settings().resolved_auth_mode != "password":
        raise Conflict("Accounts can only be managed when SOPHIA_AUTH_MODE=password")


def _account(a: UserAccount) -> dict:
    return {"username": a.username, "display_name": a.display_name, "role": a.role, "department": a.department,
            "departments": a.departments, "active": a.active}


@router.get("/auth/accounts", tags=["auth"], summary="All accounts (admin, password mode)")
def accounts(db: Session = Depends(get_db), user: User = Depends(require_admin)):
    _require_password_mode()
    return [_account(a) for a in db.scalars(select(UserAccount).order_by(UserAccount.username))]


@router.post("/auth/accounts", status_code=201, tags=["auth"], summary="Create an account (admin, password mode)")
def create_account(body: AccountCreate, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    _require_password_mode()
    if db.get(UserAccount, body.username):
        raise Conflict(f"Account '{body.username}' already exists")
    a = UserAccount(username=body.username, display_name=body.display_name, role=body.role, department=body.department,
                    departments=list(body.departments), password_hash=hash_password(body.password), active=True)
    db.add(a)
    return _account(a)


@router.patch("/auth/accounts/{username}", tags=["auth"], summary="Deactivate or reset an account (admin, password mode)")
def patch_account(username: str, body: AccountPatch, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    _require_password_mode()
    a = db.get(UserAccount, username)
    if a is None:
        raise NotFoundError("Account not found")
    if body.active is False and username == user.username:
        raise ValidationFailed("You cannot deactivate your own account")
    if body.active is not None:
        a.active = body.active
    if body.password:
        a.password_hash = hash_password(body.password)
    return _account(a)


# ------------------------------------------------------------- analytics
@router.get("/analytics/dashboard", tags=["analytics"], summary="Dashboard figures for the signed-in user")
def analytics_dashboard(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return dashboard(db, user)


@router.get("/analytics/overview", tags=["analytics"])
def analytics_overview(db: Session = Depends(get_db), user: User = Depends(require_admin)):
    return overview(db)


@router.get("/analytics/retrieval", tags=["analytics"])
def analytics_retrieval(db: Session = Depends(get_db), user: User = Depends(require_technical)):
    return retrieval_activity(db)


# ---------------------------------------------------------------- system
def _component(fn) -> dict:
    """Run one health check. A check may report ``status`` itself (e.g.
    "degraded" for a model that runs in fallback mode); exceptions are errors."""
    t0 = time.perf_counter()
    try:
        detail = fn()
        status = detail.pop("_status", "ok") if isinstance(detail, dict) else "ok"
        return {"status": status, "detail": detail, "latency_ms": round((time.perf_counter() - t0) * 1000, 1)}
    except Exception as exc:  # noqa: BLE001
        return {"status": "error", "detail": str(exc)[:300], "latency_ms": round((time.perf_counter() - t0) * 1000, 1)}


_PROBE_CACHE: dict[str, tuple[float, dict]] = {}
_PROBE_TTL_S = 60.0


def _cached_probe(key: str, fn) -> dict:
    """Inference probes run real model calls; cache them briefly so frequent
    health polling (Docker healthcheck, UI) stays cheap."""
    now = time.monotonic()
    hit = _PROBE_CACHE.get(key)
    if hit and now - hit[0] < _PROBE_TTL_S:
        return hit[1]
    res = fn()
    _PROBE_CACHE[key] = (now, res)
    return res


def _model_detail(model, probe_fn, key: str) -> dict:
    fallback = bool(getattr(model, "is_fallback", False))
    detail = {"backend": model.backend, "model": model.name, "active": True, "fallback": fallback}
    if getattr(model, "fallback_reason", None):
        detail["fallback_reason"] = model.fallback_reason
    if probe_fn is not None:
        probe = _cached_probe(key, probe_fn)
        detail.update(probe)
        if not probe.get("inference_ok"):
            detail["_status"] = "error"
            return detail
    if fallback:
        detail["_status"] = "degraded"
    return detail


@router.get("/system/health", tags=["system"], summary="Liveness and component health")
def health(db: Session = Depends(get_db), user: User | None = Depends(optional_user)):
    from app.models.orm import Chunk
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
        from app.services.embeddings.dense import probe

        e = get_dense_encoder()
        return {**_model_detail(e, probe, "dense"), "dim": e.dim}

    def sparse():
        def probe():
            v = get_sparse_encoder().encode_query("annual leave carry-over")
            return {"inference_ok": len(v.indices) > 0}

        return _model_detail(get_sparse_encoder(), probe, "sparse")

    def hybrid():
        """Run a real fused query against the live index."""
        from app.services.retrieval.hybrid import get_retriever

        chunks = db.scalar(select(func.count(Chunk.id))) or 0
        if not chunks:
            return {"fusion": "reciprocal rank fusion", "note": "the index is empty; nothing to query"}

        def probe():
            res = get_retriever().search("policy", mode="hybrid", inspect=True)
            return {"inference_ok": bool(res.fused), "dense_hits": len(res.dense), "bm25_hits": len(res.sparse),
                    "fused_hits": len(res.fused)}

        d = _cached_probe("hybrid", probe)
        cfg = get_settings()
        out = {"fusion": "reciprocal rank fusion", "rrf_k": cfg.rrf_k, **{k: v for k, v in d.items() if k != "inference_ok"}}
        if not d["inference_ok"]:
            out["_status"] = "error"
        return out

    def reranker():
        from app.services.reranking.reranker import probe

        r = get_reranker()
        d = _model_detail(r, probe if r.backend != "none" else None, "reranker")
        d["is_cross_encoder"] = r.is_cross_encoder
        return d

    def llm():
        p = get_llm()
        d = {"provider": p.name, "model": p.model or None, "configured": p.available,
             "mode": "llm" if p.available else "extractive (retrieval-only)"}
        if not p.available:
            d["_status"] = "not_configured"
        elif not last_call:
            d["last_call"] = "none since start"
        elif last_call["ok"]:
            d["last_call"] = "ok"
        else:
            d.update(last_call="failed", error=last_call["error"], _status="degraded")
        return d

    def indexing():
        docs = list(db.scalars(select(Document)))
        failed = sum(d.processing_status == "failed" for d in docs)
        return {"_status": "degraded" if failed else "ok", "documents": len(docs), "ready": sum(d.processing_status == "ready" for d in docs),
                "in_progress": sum(d.processing_status not in ("ready", "failed") for d in docs),
                "failed": failed}

    def api():
        return {"uptime_s": round(time.time() - metrics.STARTED_AT), "environment": get_settings().environment}

    comps = {"api": _component(api), "database": _component(database), "qdrant": _component(qdrant), "embedding_model": _component(dense),
             "sparse_model": _component(sparse), "hybrid_retrieval": _component(hybrid), "reranker": _component(reranker), "llm": _component(llm),
             "indexing": _component(indexing)}
    overall = "ok" if all(c["status"] in ("ok", "not_configured") for c in comps.values()) else "degraded"
    real = (comps["embedding_model"]["status"] == "ok" and comps["reranker"]["status"] == "ok"
            and isinstance(comps["reranker"]["detail"], dict) and comps["reranker"]["detail"].get("is_cross_encoder"))
    if user is None or not user.is_technical:
        # error texts can contain hosts, paths and provider messages
        for c in comps.values():
            if c["status"] == "error":
                c["detail"] = "unavailable"
            elif isinstance(c["detail"], dict):
                for k in ("error", "fallback_reason"):
                    c["detail"].pop(k, None)
    return {"status": overall, "version": "1.0.0", "token_counter": token_counter_name(),
            "models": "real" if real else "fallback", "components": comps}


@router.get("/system/metrics", tags=["system"], summary="Request latency measured by this process")
def system_metrics(user: User = Depends(require_technical)):
    return metrics.snapshot()
