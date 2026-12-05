"""Central application configuration.

Every tunable (models, retrieval depth, thresholds, LLM provider) is read from
environment variables so that the same image can run in CI, locally and in a
free-tier deployment without code changes.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_ROOT.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(REPO_ROOT / ".env"), ".env"), env_prefix="SOPHIA_", extra="ignore"
    )

    app_name: str = "SOPhia"
    environment: str = "development"
    log_level: str = "INFO"
    api_prefix: str = "/api/v1"
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://localhost:3000", "http://localhost:8080"]
    )
    # Secret used to sign session tokens. MUST be overridden outside development.
    secret_key: str = "dev-only-change-me"
    token_ttl_hours: int = 12

    # ---- storage -----------------------------------------------------------
    data_dir: Path = BACKEND_ROOT / "data"
    database_url: str = ""  # defaults to sqlite in data_dir
    upload_dir: Path | None = None
    max_upload_mb: int = 25

    # ---- qdrant ------------------------------------------------------------
    # If qdrant_url is set we talk to a Qdrant server; otherwise we use the
    # embedded local mode (same API, persisted at qdrant_path) – handy for tests.
    qdrant_url: str | None = None
    qdrant_api_key: str | None = None
    qdrant_path: Path | None = None
    qdrant_collection: str = "sophia_chunks"

    # ---- models ------------------------------------------------------------
    # "auto" tries sentence-transformers first, then the offline WordLlama model.
    dense_backend: str = "auto"  # auto | sentence-transformers | wordllama
    dense_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    sparse_backend: str = "auto"  # auto | fastembed | builtin
    sparse_model: str = "Qdrant/bm25"
    reranker_backend: str = "auto"  # auto | cross-encoder | fallback | none
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    model_cache_dir: Path = REPO_ROOT.parent / ".model_cache"

    # ---- chunking ----------------------------------------------------------
    chunk_max_tokens: int = 220
    chunk_overlap_tokens: int = 40

    # ---- retrieval ---------------------------------------------------------
    dense_top_k: int = 30
    sparse_top_k: int = 30
    rrf_k: int = 60
    fused_candidates: int = 20
    rerank_top_n: int = 5

    # ---- context & guardrails ---------------------------------------------
    context_max_tokens: int = 1800
    max_context_chunks: int = 5
    max_chunks_per_document: int = 3
    # Reranker scores are NOT probabilities; these thresholds are tuned by
    # evaluation/scripts/run_evaluation.py --tune and are backend specific.
    min_rerank_score_cross_encoder: float = -4.0
    min_rerank_score_fallback: float = 0.34
    min_relative_rerank_score: float = 0.55
    min_fused_rank_for_evidence: int = 20
    # IDF-weighted share of specific query terms that must appear in evidence
    min_evidence_coverage: float = 0.6

    # ---- LLM ---------------------------------------------------------------
    llm_provider: str = "none"  # none | gemini | openai
    llm_model: str = ""
    llm_api_key: str | None = None
    llm_base_url: str | None = None  # OpenAI-compatible endpoint (OpenAI, Groq, Ollama, vLLM...)
    llm_temperature: float = 0.0
    llm_timeout_s: float = 60.0

    @property
    def sqlite_path(self) -> Path:
        return self.data_dir / "sophia.db"

    @property
    def resolved_database_url(self) -> str:
        return self.database_url or f"sqlite:///{self.sqlite_path}"

    @property
    def resolved_upload_dir(self) -> Path:
        return self.upload_dir or (self.data_dir / "uploads")

    @property
    def resolved_qdrant_path(self) -> Path:
        return self.qdrant_path or (self.data_dir / "qdrant_local")


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    s.resolved_upload_dir.mkdir(parents=True, exist_ok=True)
    return s
