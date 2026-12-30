"""Central application configuration.

Every tunable (models, retrieval depth, thresholds, LLM provider) is read from
environment variables so that the same image can run in CI, locally and in a
free-tier deployment without code changes.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_ROOT.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(REPO_ROOT / ".env"), ".env"), env_prefix="SOPHIA_", extra="ignore"
    )

    @model_validator(mode="before")
    @classmethod
    def _drop_comment_values(cls, data):
        """Docker Compose passes ``KEY=   # note`` in an env file as the value
        "# note". Treat it as unset: a published comment must never become a
        password, an API key or a URL."""
        if not isinstance(data, dict):
            return data
        return {k: v for k, v in data.items() if not (isinstance(v, str) and v.lstrip().startswith("#"))}

    app_name: str = "SOPhia"
    environment: str = "development"
    log_level: str = "INFO"
    api_prefix: str = "/api/v1"
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://localhost:3000", "http://localhost:8080"]
    )
    # e.g. https://sophia(-[a-z0-9-]+)?\.vercel\.app to allow a Vercel deployment and its previews
    cors_origin_regex: str = ""
    # Secret used to sign session tokens. MUST be overridden outside development.
    secret_key: str = "dev-only-change-me"
    access_token_minutes: int = Field(default=15, ge=1, le=1440)
    refresh_token_days: int = Field(default=7, ge=1, le=90)
    # The refresh cookie. "none" is needed when the UI is on another site than
    # the API; it requires HTTPS. Empty cookie_secure = on in production.
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    cookie_secure: bool | None = None
    # demo     – named accounts without passwords (local evaluation, public demos)
    # password – accounts in the database, Argon2id-hashed passwords
    # Empty means "demo" in development; production must choose explicitly.
    auth_mode: str = ""
    # First administrator, created at start-up in password mode if missing.
    admin_username: str = "admin"
    admin_password: str | None = None
    admin_email: str | None = None
    # Password mode only: a "try the demo" button that opens a read-only guest
    # session limited to the public documents of one department.
    demo_access_enabled: bool = False
    demo_department: str = "HR & Benefits"
    lockout_attempts: int = 10  # wrong passwords in a row before an account is locked
    lockout_minutes: int = 15
    reset_token_minutes: int = 30
    # Tell users when a refusal is due to a document they may not open. Off by
    # default: even without a title, this reveals that such a document exists.
    disclose_restricted_matches: bool = False

    # ---- mail (password reset) ---------------------------------------------
    app_url: str = "http://localhost:8080"  # address of the web UI, used in reset links
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "sophia@localhost"
    smtp_starttls: bool = True

    # ---- rate limits (requests per minute; 0 = unlimited) ------------------
    rate_limit_enabled: bool = True
    rate_limit_chat_per_min: int = 30
    rate_limit_upload_per_min: int = 20
    rate_limit_evaluate_per_min: int = 3
    rate_limit_login_ip_per_min: int = 60
    rate_limit_login_user_per_min: int = 8
    rate_limit_reset_per_min: int = 5

    # ---- storage -----------------------------------------------------------
    data_dir: Path = BACKEND_ROOT / "data"
    database_url: str = ""  # defaults to sqlite in data_dir
    upload_dir: Path | None = None
    max_upload_mb: int = 25
    max_docx_unpacked_mb: int = 200  # zip-bomb guard
    max_pdf_pages: int = 1000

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
    # Judges whether the best passages answer the question (see answerability.py).
    # auto = the model, or the word-overlap check if it cannot be loaded
    evidence_backend: str = "auto"  # auto | model | lexical
    evidence_model: str = "Alibaba-NLP/gte-reranker-modernbert-base"
    model_cache_dir: Path = REPO_ROOT.parent / ".model_cache"
    # With "auto" backends, a model that fails to load falls back to the offline
    # implementation. The fallback is always reported (health, evaluation), but
    # setting this to false makes a failed load an error instead (recommended in
    # Docker / production, where the real models are expected).
    allow_model_fallback: bool = True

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
    min_relative_rerank_score: float = 0.55  # fallback reranker: score >= rel * best score
    # cross-encoder logits: keep passages within this margin of the best logit
    max_rerank_margin_cross_encoder: float = 6.0
    min_fused_rank_for_evidence: int = 20
    # Evidence model logit a passage needs to count as an answer, chosen on the
    # development sets; how many of the best passages it reads.
    min_evidence_score: float = 1.77
    evidence_passages: int = 3
    evidence_sentences: int = 8  # sentences it reads to choose what to quote
    evidence_sentence_weight: float = 4.0
    strong_evidence_margin: float = 0.25  # this far above the minimum counts as strong evidence
    follow_up_allowance: float = 0.7  # lower bar for "... and who approves it?"
    evidence_margin: float = 0.4  # passages this far below still support an answer that another passage gives
    # ---- word-overlap check, only used without the evidence model ----
    # IDF-weighted share of specific query terms that must appear in evidence
    min_evidence_coverage: float = 0.6
    # A cross-encoder judges meaning, so a passage it scores clearly as an answer
    # needs less word overlap with the question. Chosen on the golden, held-out
    # and v2 sets (development data); measured on the frozen v3 set.
    strong_rerank_score_cross_encoder: float = 1.25
    min_evidence_coverage_strong: float = 0.35

    # ---- LLM ---------------------------------------------------------------
    llm_provider: str = "none"  # none | groq | gemini | openai
    llm_model: str = ""
    llm_api_key: str | None = None
    llm_base_url: str | None = None  # OpenAI-compatible endpoint (OpenAI, Ollama, vLLM...); groq has its own default
    llm_temperature: float = 0.0
    llm_timeout_s: float = 30.0
    llm_max_retries: int = 2
    # Output budget. Current Groq/Gemini defaults are reasoning models whose
    # hidden reasoning counts towards it, so it is larger than the answer needs.
    llm_max_tokens: int = 2000
    # An LLM answer is shown only if every factual sentence passes citation
    # verification; otherwise the verbatim extractive answer is used instead
    # (the reason is recorded in generation.fallback_reason).
    llm_require_verified: bool = True

    @property
    def secure_cookies(self) -> bool:
        return self.environment == "production" if self.cookie_secure is None else self.cookie_secure

    @property
    def resolved_auth_mode(self) -> str:
        return (self.auth_mode or "demo").lower().strip()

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
