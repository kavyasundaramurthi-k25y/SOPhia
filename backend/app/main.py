"""SOPhia FastAPI application."""

from __future__ import annotations

import logging
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import auth, chat, documents, retrieval, system
from app.core.config import REPO_ROOT, get_settings
from app.core.errors import SophiaError
from app.core.logging import configure_logging
from app.core.security import ensure_admin_account
from app.database.session import init_db, session_scope
from app.models.orm import Document, ProcessingError
from app.utils import metrics

log = logging.getLogger("sophia")


def bootstrap(seed: bool | None = None) -> None:
    """Create tables and the Qdrant collection; re-index if the embedding
    models changed; optionally load the sample corpus into an empty system."""
    import os

    from app.services.ingestion.pipeline import reindex_all, seed_sample_documents
    from app.services.retrieval.qdrant_store import get_store

    init_db()
    ensure_admin_account()
    _fail_interrupted_documents()
    if get_store().ensure_collection():
        n = reindex_all()
        if n:
            log.info("Re-indexed %d documents after index signature change", n)
    if seed is None:
        seed = os.environ.get("SOPHIA_SEED_SAMPLE_DATA", "true").lower() in ("1", "true", "yes")
    with session_scope() as s:
        empty = s.query(Document).count() == 0
    sample_dir = Path(os.environ.get("SOPHIA_SAMPLE_DIR", REPO_ROOT / "sample_documents"))
    if seed and empty and sample_dir.exists():
        ids = seed_sample_documents(sample_dir)
        log.info("Seeded %d sample documents from %s", len(ids), sample_dir)


def _fail_interrupted_documents() -> None:
    """Background processing does not survive a restart. Report such documents
    as failed (an administrator can re-index them) instead of leaving them
    "processing" forever. They are not retried automatically: a file that
    crashes the process would otherwise crash it again on every start."""
    msg = "Processing was interrupted by a server restart. Re-index the document to try again."
    with session_scope() as s:
        for d in s.query(Document).filter(Document.processing_status.not_in(["ready", "failed"])):
            log.warning("Document %s was left in state %s; marked as failed", d.id, d.processing_status)
            s.add(ProcessingError(document_id=d.id, stage=d.processing_status, message=msg))
            d.processing_status, d.processing_error = "failed", msg


def _warm_models() -> None:
    try:
        from app.services.context.evidence_model import get_evidence_model
        from app.services.retrieval.hybrid import get_retriever

        get_retriever().search("warm up", mode="hybrid_rerank")
        if (evidence := get_evidence_model()) is not None:
            evidence.score("warm up", ["warm up"])
    except Exception as exc:  # noqa: BLE001
        log.warning("Model warm-up failed: %s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    configure_logging(s.log_level)
    if s.secret_key == "dev-only-change-me" and s.environment == "production":
        raise RuntimeError("SOPHIA_SECRET_KEY must be set in production")
    if s.environment == "production" and not s.auth_mode:
        raise RuntimeError("SOPHIA_AUTH_MODE must be set in production: 'password', or 'demo' for a public demo "
                           "in which anyone can sign in as any account")
    if s.resolved_auth_mode not in ("demo", "password"):
        raise RuntimeError("SOPHIA_AUTH_MODE must be 'demo' or 'password'")
    bootstrap()
    threading.Thread(target=_warm_models, daemon=True).start()
    yield


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(
        title="SOPhia API",
        version="1.0.0",
        description="Enterprise SOP & policy intelligence: hybrid retrieval (Qdrant dense + BM25, RRF), "
                    "reranking, evidence-grounded answers with verified citations.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware, allow_origins=s.cors_origins, allow_origin_regex=s.cors_origin_regex or None,
        allow_credentials=True, allow_methods=["*"], allow_headers=["*"]
    )

    @app.middleware("http")
    async def timing(request: Request, call_next):
        t0 = time.perf_counter()
        # refuse oversized bodies before they are read (multipart adds a little overhead)
        length = request.headers.get("content-length", "")
        if length.isdigit() and int(length) > (s.max_upload_mb + 1) * 1024 * 1024:
            return JSONResponse(status_code=413, content={"error": "file_too_large", "details": {},
                                                          "message": f"Request exceeds the {s.max_upload_mb} MB limit."})
        response = await call_next(request)
        route = request.scope.get("route")
        path = getattr(route, "path", request.url.path)
        metrics.record(f"{request.method} {path}", response.status_code, (time.perf_counter() - t0) * 1000)
        response.headers["X-Response-Time-ms"] = f"{(time.perf_counter() - t0) * 1000:.1f}"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @app.exception_handler(SophiaError)
    async def sophia_error(_: Request, exc: SophiaError):
        return JSONResponse(status_code=exc.status_code, content={"error": exc.code, "message": exc.message, "details": exc.details},
                            headers=getattr(exc, "headers", None))

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        errs = [{"field": ".".join(str(x) for x in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()]
        return JSONResponse(status_code=422, content={"error": "validation_failed", "message": "Invalid request", "details": errs})

    @app.exception_handler(Exception)
    async def unhandled(_: Request, exc: Exception):
        log.exception("Unhandled error")
        return JSONResponse(status_code=500, content={"error": "internal_error", "message": "Unexpected server error"})

    for r in (auth.router, system.router, documents.router, chat.router, retrieval.router):
        app.include_router(r, prefix=s.api_prefix)

    @app.get("/", include_in_schema=False)
    def root():
        return {"name": "SOPhia API", "docs": "/docs", "health": f"{s.api_prefix}/system/health"}

    return app


app = create_app()
