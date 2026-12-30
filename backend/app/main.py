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

from app.api.routes import chat, documents, retrieval, system
from app.core.config import REPO_ROOT, get_settings
from app.core.errors import SophiaError
from app.core.logging import configure_logging
from app.database.session import init_db, session_scope
from app.models.orm import Document
from app.utils import metrics

log = logging.getLogger("sophia")


def bootstrap(seed: bool | None = None) -> None:
    """Create tables and the Qdrant collection; re-index if the embedding
    models changed; optionally load the sample corpus into an empty system."""
    import os

    from app.services.ingestion.pipeline import reindex_all, seed_sample_documents
    from app.services.retrieval.qdrant_store import get_store

    init_db()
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


def _warm_models() -> None:
    try:
        from app.services.retrieval.hybrid import get_retriever

        get_retriever().search("warm up", mode="hybrid_rerank")
    except Exception as exc:  # noqa: BLE001
        log.warning("Model warm-up failed: %s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    configure_logging(s.log_level)
    if s.secret_key == "dev-only-change-me" and s.environment == "production":
        raise RuntimeError("SOPHIA_SECRET_KEY must be set in production")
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
        response = await call_next(request)
        route = request.scope.get("route")
        path = getattr(route, "path", request.url.path)
        metrics.record(f"{request.method} {path}", response.status_code, (time.perf_counter() - t0) * 1000)
        response.headers["X-Response-Time-ms"] = f"{(time.perf_counter() - t0) * 1000:.1f}"
        return response

    @app.exception_handler(SophiaError)
    async def sophia_error(_: Request, exc: SophiaError):
        return JSONResponse(status_code=exc.status_code, content={"error": exc.code, "message": exc.message, "details": exc.details})

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        errs = [{"field": ".".join(str(x) for x in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()]
        return JSONResponse(status_code=422, content={"error": "validation_failed", "message": "Invalid request", "details": errs})

    @app.exception_handler(Exception)
    async def unhandled(_: Request, exc: Exception):
        log.exception("Unhandled error")
        return JSONResponse(status_code=500, content={"error": "internal_error", "message": "Unexpected server error"})

    for r in (system.router, documents.router, chat.router, retrieval.router):
        app.include_router(r, prefix=s.api_prefix)

    @app.get("/", include_in_schema=False)
    def root():
        return {"name": "SOPhia API", "docs": "/docs", "health": f"{s.api_prefix}/system/health"}

    return app


app = create_app()
