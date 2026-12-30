---
title: SOPhia API
emoji: 📘
colorFrom: blue
colorTo: green
sdk: docker
app_port: 7860
pinned: false
short_description: Hybrid-search policy QA API with verified citations
---

SOPhia backend (FastAPI): Qdrant hybrid retrieval (MiniLM dense + BM25, RRF),
cross-encoder reranking, evidence-grounded answers with citation verification.

- API docs: `/docs` · health: `/api/v1/system/health`
- Secrets: `SOPHIA_SECRET_KEY` (required), `SOPHIA_ADMIN_PASSWORD` (password mode), optional `SOPHIA_LLM_API_KEY`,
  `SOPHIA_QDRANT_URL` / `SOPHIA_QDRANT_API_KEY`.
- Variables: `SOPHIA_AUTH_MODE` (required: `password`, or `demo` for an open demo), `SOPHIA_CORS_ORIGINS` (JSON list, e.g. `["https://<app>.vercel.app"]`),
  optional `SOPHIA_CORS_ORIGIN_REGEX`, `SOPHIA_LLM_PROVIDER`, `SOPHIA_LLM_MODEL`, `SOPHIA_ADMIN_EMAIL`, `SOPHIA_APP_URL` (web UI address for reset links),
  `SOPHIA_SMTP_*` and `SOPHIA_COOKIE_SAMESITE=none` (required when the UI is on another site).

Without `SOPHIA_QDRANT_URL`, Qdrant runs embedded on the Space's ephemeral disk and the
sample corpus is re-indexed on every cold start (uploads do not survive a restart).
See the main repository README for details.
