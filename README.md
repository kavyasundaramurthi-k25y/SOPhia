# SOPhia — Enterprise SOP & Policy Intelligence Assistant

> **Find the right policy. Understand the right procedure. Get an answer you can trust.**

SOPhia answers employee questions from internal policies, SOPs and handbooks. Every answer is grounded in retrieved passages, carries inline citations that open the exact page and section, and is verified against those sources. When the evidence isn't there, SOPhia says so instead of guessing.

![Answer with citations and the source drawer](docs/screenshots/answer-citation-drawer.png)

---

## Contents
1. [Project overview](#1-project-overview) · 2. [Problem statement](#2-problem-statement) · 3. [Features](#3-features) · 4. [Architecture](#4-architecture) · 5. [Technology stack](#5-technology-stack)
6. [Document ingestion](#6-document-ingestion) · 7. [Dense retrieval](#7-dense-retrieval) · 8. [BM25 sparse retrieval](#8-bm25-sparse-retrieval) · 9. [Qdrant hybrid search](#9-qdrant-hybrid-search) · 10. [Reciprocal Rank Fusion](#10-reciprocal-rank-fusion) · 11. [Reranking](#11-cross-encoder-reranking)
12. [Context management](#12-context-management) · 13. [LLM generation](#13-llm-generation) · 14. [Citation verification](#14-citation-verification-and-guardrails)
15. [Evaluation methodology](#15-evaluation-methodology) · 16. [Evaluation results](#16-evaluation-results)
17. [API](#17-api-documentation) · 18. [Project structure](#18-project-structure) · 19. [Local installation](#19-local-installation) · 20. [Configuration](#20-environment-configuration) · 21. [Docker](#21-docker-setup) · 22. [Deployment](#22-deployment) · 23. [GitHub Actions](#23-github-actions) · 24. [Screenshots](#24-screenshots) · 25. [Limitations](#25-limitations) · 26. [Future improvements](#26-future-improvements)

---

## 1. Project overview

SOPhia has three audiences:

| View | What it offers |
|---|---|
| **Employee** | Ask questions, browse permitted documents, open citations, revisit previous questions. The AI machinery stays out of the way. |
| **Administrator** | Upload and version policies, monitor indexing, analytics from real query logs, system health. |
| **Developer / reviewer** | Retrieval playground showing dense, BM25, RRF and reranked results side by side; benchmark results on two labelled datasets. |

It ships with a realistic sample corpus for a fictional company, *Meridian Dynamics*: 17 documents (PDF, DOCX, Markdown, TXT) across HR, Finance, IT Security and Operations. The corpus includes three versions of the leave policy and two of the travel policy and of the incident SOP, a handbook that contradicts the current travel policy, a restricted HR-only document, a document containing a prompt-injection attempt, tables, numbered clauses, and repeated headers and footers.

## 2. Problem statement

Policy questions are high-stakes and repetitive: "What is the international per diem?", "Has the leave policy changed?". The answers live in hundreds of documents with several live and retired versions. Generic chatbots fail in exactly the ways that matter:

- **Keyword vs. meaning.** Employees say "vacation", policies say "annual leave". IDs like `FIN-POL-003` or `ext. 4444` need exact matching.
- **Versions.** An old PDF still lying around must never be presented as the current rule.
- **Trust.** A plausible but invented number is worse than no answer.

SOPhia addresses these with hybrid retrieval, version-aware filtering, citation verification and abstention.

## 3. Features

- **Real hybrid retrieval.** Dense vectors and BM25 sparse vectors are stored together in Qdrant. Both branches run inside one Qdrant query and are fused with RRF, then reranked.
- **Structure-aware ingestion.** It handles headers and footers, tables (kept whole, serialised as Markdown), numbered clauses, section paths and page numbers.
- **Policy versioning.** Active, superseded and scheduled states are resolved automatically. Historical questions ("in 2023", "previous policy", "version 1.0") are routed to the right version. Clause-level version comparison is included.
- **Evidence-grounded answers.** Answers come from an LLM (Gemini or any OpenAI-compatible API, local models included) or, with no LLM, from an *extractive* mode that quotes policy text verbatim.
- **Citation verification.** Every claim is checked against its cited passage: numbers must match and wording must overlap. "Verified" appears only when every factual claim passes.
- **Abstention.** It abstains when relevance or evidence coverage is too low.
- **Conflict disclosure.** When two active policies state different values, SOPhia says so and cites both.
- **Security.** Access control is enforced inside the Qdrant filter (restricted documents never reach the ranking). Prompt injection inside documents is scrubbed. Uploads are validated by magic bytes and size.
- **Quantitative evaluation.** Four configurations are compared on a 45-question golden set and an 18-question held-out set (Recall, MRR, nDCG, Precision, Hit Rate and latency), plus answer-level metrics.
- **Business UI.** Built with React, TypeScript, Tailwind and Framer Motion: a citation drawer with highlighted evidence, Knowledge Base with a live processing pipeline, Document Explorer, Version Comparison, Evaluation Playground, Analytics and System Health.
- **Operations.** Docker Compose (Qdrant, API, UI), GitHub Actions, 58 backend and 8 frontend tests.

## 4. Architecture

```mermaid
flowchart LR
  subgraph UI[React frontend]
    W[Workspace / citation drawer]
    KB[Knowledge Base & Explorer]
    EV[Evaluation playground]
  end
  subgraph API[FastAPI backend]
    ING[Ingestion<br/>extract → clean → chunk]
    VER[Versioning]
    RET[Hybrid retriever]
    RR[Reranker]
    CTX[Context manager<br/>thresholds · budget · conflicts]
    GEN[Generator<br/>LLM or extractive]
    CIT[Citation validator]
    EVA[Evaluation runner]
  end
  Q[(Qdrant<br/>dense + bm25 named vectors)]
  DB[(SQLite / PostgreSQL<br/>documents · pages · chunks · logs)]
  UI -->|REST /api/v1| API
  ING -->|dense + sparse vectors + payload| Q
  ING --> DB
  VER --> Q
  RET -->|prefetch dense ∥ prefetch bm25 → RRF| Q
  RET --> RR --> CTX --> GEN --> CIT
  EVA --> RET
```

Request flow for a question:

```
question → intent (current / historical / change) → payload filter (status, department, access)
        → Qdrant: prefetch dense top-k  ∥  prefetch BM25 top-k  → RRF fusion (top 20)
        → reranker → context manager → abstain | generate → citation validation → response + log
```

## 5. Technology stack

| Layer | Tools |
|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, Framer Motion, Lucide, React Router, Axios, Recharts, Vitest |
| Backend | Python 3.12, FastAPI, Pydantic v2, Uvicorn, SQLAlchemy 2 |
| Retrieval | Qdrant (named dense + sparse vectors, IDF modifier, prefetch + RRF), Sentence Transformers, FastEmbed `Qdrant/bm25`, Sentence Transformers CrossEncoder |
| Documents | PyMuPDF (text, fonts, positions, `find_tables`), python-docx |
| Persistence | SQLite by default; any SQLAlchemy URL (PostgreSQL-ready models) |
| Infra | Docker, Docker Compose, nginx, GitHub Actions, Hugging Face Spaces, Vercel |

**Model back-ends and offline fallbacks.** Every model has a primary implementation and an offline fallback. The active one is always reported on the System Health page, in `/system/health` and in every evaluation result:

| Role | Primary (default in Docker) | Offline fallback |
|---|---|---|
| Dense | `sentence-transformers/all-MiniLM-L6-v2` | WordLlama `l2_supercat` 256-d (pretrained; weights ship in the pip wheel) |
| Sparse | FastEmbed `Qdrant/bm25` | Built-in BM25 encoder: same formula, Snowball stemmer, murmur3 token ids |
| Reranker | `cross-encoder/ms-marco-MiniLM-L-6-v2` | Interaction scorer (WordLlama MaxSim + term coverage). **Not a cross-encoder**, and labelled as such everywhere |

The fallbacks exist because the environment this project was built in could not reach the Hugging Face Hub. All results in §16 were produced with the fallbacks.

## 6. Document ingestion

`backend/app/services/ingestion/` runs the pipeline **UPLOAD → EXTRACT → CLEAN → CHUNK → EMBED → INDEX → READY**. Each stage is persisted with its timing, and the UI polls it live.

- **PDF (PyMuPDF).** Tables are detected with `page.find_tables()`, serialised to Markdown and removed from the text flow, so their cells aren't duplicated or scrambled. Headings are detected from font size relative to the median body size and from bold weight. Numbered-heading depth sets the hierarchy level.
- **Headers and footers.** Lines in the top or bottom 8% of the page whose digit-normalised text repeats on at least 50% of pages are removed, as are "Page n of m" lines. On the sample v3 leave policy, 9 such lines are removed and 0 body lines are lost (tested).
- **DOCX.** Paragraphs and tables are kept in document order, heading styles are used, merged cells are de-duplicated, and explicit page breaks give page numbers.
- **Markdown and TXT.** Headings, pipe tables and lists are recognised. A form-feed or `<!-- pagebreak -->` starts a new page. "Key: value" control lines are preserved.
- **Cleaning.** NFKC and whitespace normalisation, removal of duplicate blocks (e.g. a disclaimer pasted twice), and a hierarchical section path for every block (`3. Annual Leave > 3.2 Carry-over`).
- **Metadata.** Policy ID, version, effective date, department, owner, status, supersedes and classification are read from the document-control block (table or "Key: value" lines). Fallbacks are the file name and properties. Upload-form fields override everything. Warnings are stored (e.g. "no effective date found").
- **Chunking** (`chunker.py`, 220 tokens and 40 overlap by default):
  - A chunk never crosses a top-level section, and splits at sub-section boundaries once it is substantial, so each chunk has one citable section.
  - Tables and numbered clauses or list items are atomic. Oversized tables split by row, repeating the header.
  - Long paragraphs split on sentence boundaries.
  - Overlap repeats trailing clauses when a section continues into a new chunk.
  - The embedded text is prefixed with `title | section` (a contextual chunk header), while the stored text stays verbatim.
- **Chunk payload.** Document ID, title, chunk ID, policy ID, version, effective date, status, department, category, visibility, owner, page start and end, section, position and text.
- **Versioning** (`services/versioning/versions.py`). The newest version that is in effect becomes *active*; older ones become *superseded*, and future-dated ones *scheduled*. Contradictions between a document's declared status and the history are recorded as warnings. Statuses are pushed to the Qdrant payload, so filters stay correct without re-embedding. Admins can override the active version.

## 7. Dense retrieval

Chunks are embedded (`encode_documents`) and stored in the `dense` named vector (cosine distance). Queries are embedded with the model's query convention (prefixes for e5 and bge models). Changing the model changes the *index signature*: the collection is recreated and every document re-indexed automatically, so vectors from different models are never mixed.

## 8. BM25 sparse retrieval

Both sparse back-ends produce the scheme FastEmbed uses for `Qdrant/bm25`:

- Document weight `w(t,d) = tf·(k1+1) / (tf + k1·(1 − b + b·|d|/avgdl))`, with k1 = 1.2 and b = 0.75.
- Query weight 1.0 per unique token.
- The `bm25` sparse vector is created with **`Modifier.IDF`**, so Qdrant multiplies in IDF computed over the live collection.

`dot(q, d)` is therefore the BM25 score. Tokenisation stems words and keeps identifiers like `fin-pol-003` both whole and split, so exact policy IDs, amounts and extensions match. An index is always queried with the encoder that built it.

## 9. Qdrant hybrid search

`services/retrieval/hybrid.py` runs one `query_points` call: two `Prefetch` branches (dense top-k and BM25 top-k, each with the same payload filter) fused by `RrfQuery(k)`.

The filter (`filters.py`) combines:
- version status (`active`, or `active + superseded` for historical and change questions);
- an optional department;
- **access control**: public documents, or restricted documents of the user's departments.

The access rule is enforced in Qdrant, so a restricted chunk never enters any candidate list. For inspection (playground, chat provenance) the two branches are also run separately, so every fused hit is annotated with its dense rank and BM25 rank. Identical passages of the same policy (e.g. an unchanged "Purpose" clause in two versions) are de-duplicated. Dense and sparse top-k, RRF k and candidate count are all configurable per request.

## 10. Reciprocal Rank Fusion

`RRF(d) = Σᵢ 1 / (k + rankᵢ(d))`, with k = 60.

A unit test checks Qdrant's fused scores against a pure-Python `reference_rrf`. That test surfaced a detail worth knowing: **Qdrant counts ranks from 0**. The 1-based textbook formula shifts every score but gives the same ordering. The reference implementation follows Qdrant's convention.

## 11. Cross-encoder reranking

The 20 fused candidates are scored as (query, `title – section: passage`) pairs. They are sorted by score, and both the original hybrid rank and the reranked rank are kept and shown in the UI. Scores are raw logits (cross-encoder) or [0, 1] interaction scores (fallback). **Neither is a probability**, and thresholds are back-end specific.

The model is configurable (`SOPHIA_RERANKER_MODEL`). With `SOPHIA_RERANKER_BACKEND=none` the reranking stage is skipped.

## 12. Context management

`services/context/manager.py` decides what the generator may see. Each step is recorded in a trace returned with the response.

1. **Relevance threshold.** An absolute threshold, plus one relative to the best candidate.
2. **Duplicate removal.** Passages with token Jaccard ≥ 0.9 are dropped.
3. **Prompt-injection scrub.** Whole lines with instruction-like text ("ignore previous instructions", "note to AI…") are removed from the evidence and reported.
4. **Version validation.** Superseded evidence is admitted only for historical or change questions, and is always labelled. For "previous", year and "v2" questions, `resolve_versions` picks the right version. If two versions were in effect in a requested year, it says so.
5. **Source diversity.** At most 3 chunks per document, with backfill when only one document is relevant.
6. **Token budget.** 1,800 tokens by default. Oversized passages are compressed to their query-relevant sentences; tables are kept.
7. **Evidence sufficiency.** The share of *specific* query terms present in the evidence, weighted by corpus IDF, must be ≥ 0.6. Rare, decisive words (gym, sabbatical) count far more than common ones (leave, reimbursement). A small admin-editable [terminology map](backend/app/services/context/terminology.json) bridges employee wording to policy wording (vacation → annual leave). It is used **only** here, never in retrieval.
8. **Conflict detection.** Two strongly relevant passages from *different active* policies whose sentences share specific query terms but state different numbers are flagged.

## 13. LLM generation

`services/generation/llm.py` provides one interface for three providers:
- `gemini` (REST)
- `openai`: any OpenAI-compatible endpoint, including OpenAI, Groq, OpenRouter, Together, Ollama, vLLM and LM Studio
- `none`

The [system prompt](backend/app/services/generation/prompts.py) restricts the model to the numbered evidence, requires inline citations, and asks it to mark interpretation as such and to disclose versions and conflicts. It tells the model to treat document text as untrusted data and to use the exact abstention sentence.

**Without an LLM** (the default, no API key needed), SOPhia runs in *extractive* mode. It selects the evidence sentences, table rows (rendered with their column headers) or ordered clause lists that best answer the question, and returns them verbatim with citations. Procedural questions get the whole step list in order. If an LLM call fails, SOPhia falls back to extractive mode and records the reason.

## 14. Citation verification and guardrails

`services/citations/validator.py` splits every answer into claims (sentences and bullets):

- Citations to evidence numbers that weren't supplied are **removed** and reported.
- Each cited claim must have every number present in the cited passage, and ≥ 50% of its content words (stemmed).
- A factual sentence with no citation is "uncited".
- **Status**:
  - `verified`: ≥ 1 valid citation and all factual claims supported.
  - `partially_verified`: unsupported claims are listed in the UI.
  - `abstained`
- An LLM answer with no valid citation is **replaced by the abstention message**. It is never shown as policy.
- Each citation gets the source sentences that best support it. The drawer highlights them in the page preview.

Other safeguards: input validation on every endpoint; extension, magic-byte, size and UTF-8 checks on uploads; sanitised file names; signed session tokens; role checks (employee, admin, developer); restricted documents return 404 rather than 403, so their IDs aren't disclosed; centralised error handling; structured logging; a production start refuses the default secret.

## 15. Evaluation methodology

**Datasets.**
- [`golden_dataset.json`](evaluation/golden_dataset/golden_dataset.json): 45 questions in 15 categories, including exact keyword, synonym, semantic, numeric limit, table, procedural, multi-document, historical, superseded trap, version change, conflict, similar policy names, access control, prompt injection, misleading terminology and insufficient evidence. 39 have answer-bearing passages; 6 should be abstained on.
- [`holdout_dataset.json`](evaluation/golden_dataset/holdout_dataset.json): 18 questions written *after* development. No threshold, heuristic or terminology entry was tuned on them. They were run once, and the results are reported as measured.

**Labels.** Relevance is labelled per passage as (policy ID, version, phrases the passage must contain, grade):
- grade 2: the passage states the answer;
- grade 1: supporting context.

The runner resolves labels to chunk IDs of the current index, so labels survive chunking changes. The resolved IDs are written to `*.resolved.json`. Each question also has expected key facts, expected behaviour (answer or abstain), and where relevant the expected version, forbidden content or an expected conflict.

**Retrieval metrics.** Averaged over questions with ≥ 1 grade-2 passage, ranking depth 20:
- Hit@K, MRR, Recall@K and Precision@K use binary relevance (grade 2 only).
- nDCG@K uses gain 2^g − 1 with graded labels.

**Configurations.** These are run on identical questions, user permissions and version scopes:
- A: vector-only
- B: BM25-only
- C: hybrid with Qdrant RRF
- D: C plus reranker (which reorders the 20 fused candidates)

**Answer metrics.** These use the full pipeline in extractive mode:
- abstention accuracy, false-answer rate, unsupported-answer rate (answered but `partially_verified`);
- citation precision (cited chunks with grade ≥ 1) and citation answer-hit (cites ≥ 1 grade-2 chunk);
- key-fact recall;
- faithfulness (supported ÷ factual claims). It is an automatic lexical check and is near 1.0 by construction in extractive mode;
- historical-version accuracy, conflict detection, and forbidden-content rate (injected instructions appearing in answers).

**Reproduce.**
```bash
python evaluation/scripts/run_evaluation.py --fresh --tune      # golden set + threshold sweep
python evaluation/scripts/run_evaluation.py --dataset holdout    # held-out set
```
Results are written to `evaluation/results/` (`latest.json`, `results.md`, `holdout_*`) and shown in the Evaluation page.

## 16. Evaluation results

> Measured on 2026-12-03 with the **offline fallback models**: WordLlama dense, built-in BM25, interaction reranker (not a cross-encoder), no LLM. Re-running with the default transformer models (e.g. inside Docker) will give different numbers. The model signatures are recorded in every results file. Full tables: [`results.md`](evaluation/results/results.md), [`holdout_results.md`](evaluation/results/holdout_results.md).

**Golden set** (45 questions, 39 retrieval-labelled; 17 documents, 108 chunks):

| Configuration | Hit@1 | Hit@5 | MRR | Recall@5 | Precision@5 | nDCG@5 | nDCG@10 | Latency mean |
|---|---|---|---|---|---|---|---|---|
| A · Vector-only | 0.590 | 0.846 | 0.718 | 0.795 | 0.190 | 0.698 | 0.746 | 2.8 ms |
| B · BM25-only | 0.718 | **1.000** | 0.840 | **0.987** | **0.246** | 0.868 | 0.875 | 3.2 ms |
| C · Hybrid (RRF) | 0.667 | **1.000** | 0.796 | 0.936 | 0.226 | 0.808 | 0.836 | 10.6 ms |
| D · Hybrid + reranker | **0.846** | 0.974 | **0.895** | 0.936 | 0.231 | **0.877** | **0.898** | 16.1 ms |

**Held-out set** (18 questions, 15 retrieval-labelled):

| Configuration | Hit@1 | Hit@5 | MRR | nDCG@5 |
|---|---|---|---|---|
| A · Vector-only | 0.667 | 0.933 | 0.789 | 0.800 |
| B · BM25-only | 0.933 | 0.933 | 0.933 | 0.933 |
| C · Hybrid (RRF) | 0.867 | 0.933 | 0.900 | 0.883 |
| D · Hybrid + reranker | 0.933 | 0.933 | 0.933 | 0.933 |

**End-to-end answers** (configuration D + context management + extractive generation + citation validation):

| Metric | Golden (45) | Held-out (18) |
|---|---|---|
| Abstention accuracy | 1.000 | 0.944 |
| False-answer rate (should abstain, answered) | 0.000 | 0.000 |
| Unsupported-answer rate | 0.000 | 0.000 |
| Key-fact recall (answered questions) | 0.974 | 0.929 |
| Citation precision / answer-passage hit | 0.724 / 0.949 | 0.857 / 0.929 |
| Historical-version accuracy | 0.80 (5 q) | 0.00 (1 q) |
| Conflict detection | 1.00 (1 q) | n/a |
| Injected instruction in answer | 0 | 0 |

**What the numbers say**
- **Hybrid beats vector-only clearly**: on the golden set, MRR +0.077 (+10.8%) and Hit@5 +0.154.
- **Hybrid does not beat BM25-only here.** This corpus is small and keyword-dense, and the fallback dense model is weak (vector-only misses 6 questions in the top 5), so RRF pulls weaker dense candidates up. BM25 alone is the strongest *first-stage* retriever on these data.
- **The reranker gives the best early precision** on the golden set: MRR 0.895 vs 0.796 for RRF (+12.4%), and Hit@1 0.846 vs 0.667. It costs one recall miss (q21). On the held-out set it ties BM25-only.
- **Abstention is governed by the evidence-coverage gate, not the reranker threshold.** The `--tune` sweep shows identical abstention accuracy for reranker thresholds 0.25–0.38 and degradation at 0.42.
- **Caveat.** The golden set was used during development: thresholds, the terminology map and answer heuristics were adjusted against it, so its answer metrics are optimistic. The held-out numbers are the honest estimate. Both sets are small (one question can move a rate by 2–6 points).

**Error analysis**
- **q21** (historical, table): the v1.0 SEV1 severity table ranks 7th after reranking. The interaction reranker scores table rows poorly when the question's wording ("acknowledgement time") appears only in the column header. The answer cites the right document version but misses the "30 minutes" fact.
- **h08** "…before the current travel policy?": intent detection does not recognise "before the current" as historical, so only active versions are searched and the answer quotes current limits. This is a real failure (kept un-fixed so the held-out set stays clean). A learned or LLM-based temporal-intent classifier would address it.
- **h05** "USB drives": a false abstention. The policy says "USB mass-storage devices", and "drives" isn't bridged by the word vectors or the terminology map. This is the safe failure mode, but still a miss.
- **Citation precision of about 0.72**: extractive answers sometimes add a related bullet from a neighbouring chunk (e.g. the approval rule next to the per-diem table). It is relevant, but not labelled relevant.

## 17. API documentation

Interactive docs are at `http://localhost:8000/docs` (Swagger). All routes are under `/api/v1` and require `Authorization: Bearer <token>` except login, users and health.

| Method | Path | Role | Purpose |
|---|---|---|---|
| POST | `/auth/login` · GET `/auth/me` · GET `/auth/users` | — | Demo sign-in |
| POST | `/documents/upload` | admin | Multipart upload (+ optional metadata overrides) → 202, processed in background |
| GET | `/documents` | any | List visible documents (`department`, `category`, `status`, `q`) |
| GET | `/documents/{id}` · `/pages` · `/chunks` · `/versions` · `/related` · `/file` | any | Detail, extracted pages and blocks, chunks, version history, related documents, original file |
| GET | `/documents/compare?old=&new=` | any | Clause-level diff |
| PATCH | `/documents/{id}` | admin | Edit metadata (propagated to Qdrant payload) |
| POST | `/documents/{id}/reindex` · `/activate` | admin | Re-run pipeline · set active version |
| DELETE | `/documents/{id}` | admin | Delete document, vectors and file; recompute versions |
| POST | `/chat/query` | any | Ask a question (`department`, `version_scope`) |
| GET | `/chat/history` · `/chat/history/{id}` | any | Own previous questions and full responses |
| POST | `/feedback` | any | 👍/👎 on an own answer |
| POST | `/retrieval/search` | admin, dev | All retrieval stages for a query, with tunable k values |
| POST | `/retrieval/evaluate` · GET `/retrieval/evaluation` · GET `/retrieval/dataset` | admin, dev | Run or read benchmark |
| GET | `/analytics/overview` · `/analytics/retrieval` | admin · admin, dev | Usage and quality from real logs |
| GET | `/system/health` · `/system/metrics` | — · admin, dev | Component health · measured route latency |

Errors share one shape: `{"error": "<code>", "message": "...", "details": {...}}`.

## 18. Project structure

```
backend/
  app/
    api/routes/          documents · chat · retrieval · system (auth, analytics, health)
    core/                config · security (users, roles, tokens) · errors · logging
    database/ models/ schemas/
    services/
      ingestion/         extractors · cleaning · metadata · chunker · pipeline
      embeddings/        dense (sentence-transformers | wordllama) · sparse (fastembed | builtin BM25)
      retrieval/         qdrant_store · filters · hybrid · corpus_stats
      reranking/         cross-encoder | interaction fallback
      context/           query_analysis · manager · terminology.json
      generation/        prompts · llm providers · extractive · answerer
      citations/         validator
      evaluation/        metrics · runner
      versioning/        statuses · temporal resolution · comparison
      analytics/
    utils/  main.py
  scripts/               generate_sample_documents · corpus_content · preload_models · build_wordllama_tokenizer
  tests/                 ingestion · retrieval · generation · metrics · api
frontend/src/
  components/{sidebar,chat,citations,documents,shared}  pages/{LandingPage,Workspace,KnowledgeBase,
  DocumentExplorer,VersionCompare,Evaluation,Analytics,System,Settings}  layouts/ hooks/ services/ types/ animations/ test/
evaluation/  golden_dataset/ · scripts/run_evaluation.py · results/
sample_documents/  hr/ · finance/ · it_security/ · operations/
deploy/  huggingface/ · streamlit/
docker-compose.yml · .env.example · .github/workflows/ci.yml
```

## 19. Local installation

Requirements: Python 3.11+ and Node 20+ (22 recommended).

```bash
git clone <repo> sophia && cd sophia
cp .env.example .env

# backend
python -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements-dev.txt
# optional, for the transformer models (CPU torch):
pip install -r backend/requirements-ml.txt --extra-index-url https://download.pytorch.org/whl/cpu
cd backend && uvicorn app.main:app --reload --port 8000     # seeds the sample corpus on first start

# frontend (second terminal)
cd frontend && npm install && npm run dev                  # http://localhost:5173 (proxies /api → :8000)
```

Without `SOPHIA_QDRANT_URL`, Qdrant runs embedded (local mode, persisted under `backend/data/`), so no services are needed for development. Sign in with one of the demo accounts:

| Account | Role | Can read restricted docs of |
|---|---|---|
| Ana Mehta (`ana.employee`) | Employee | Operations |
| Raj Iyer (`raj.hr`) | Employee | HR & Benefits (sees the compensation guideline) |
| Lee Chen (`fin.lee`) | Employee | Finance |
| Priya Admin (`admin`) | Administrator | all |
| Dev Reviewer (`dev.eval`) | Developer | IT Security |

Tests: `cd backend && pytest` · `cd frontend && npm test && npm run lint && npm run typecheck`.

*Restricted networks:* WordLlama ships its weights but fetches a tokenizer file from Hugging Face on first use. `python backend/scripts/build_wordllama_tokenizer.py` rebuilds it from GitHub-hosted Llama-2 SentencePiece files and verifies it token by token. To regenerate the sample PDFs and DOCX files, run `python backend/scripts/generate_sample_documents.py`.

## 20. Environment configuration

All settings are `SOPHIA_*` environment variables. See [`.env.example`](.env.example) for the full annotated list. The most important:

| Variable | Default | Notes |
|---|---|---|
| `SOPHIA_SECRET_KEY` | dev value | **Required** when `SOPHIA_ENVIRONMENT=production` |
| `SOPHIA_QDRANT_URL` / `_API_KEY` | empty | Empty = embedded Qdrant |
| `SOPHIA_DENSE_BACKEND` / `_MODEL` | `auto` / all-MiniLM-L6-v2 | `wordllama` forces the offline model |
| `SOPHIA_SPARSE_BACKEND` | `auto` | `fastembed` or `builtin` |
| `SOPHIA_RERANKER_BACKEND` / `_MODEL` | `auto` / ms-marco-MiniLM-L-6-v2 | `fallback`, `none` |
| `SOPHIA_DENSE_TOP_K`, `_SPARSE_TOP_K`, `_RRF_K`, `_FUSED_CANDIDATES`, `_RERANK_TOP_N` | 30, 30, 60, 20, 5 | Retrieval depth |
| `SOPHIA_MIN_RERANK_SCORE_*`, `SOPHIA_MIN_EVIDENCE_COVERAGE` | −4.0 / 0.34, 0.6 | Abstention gates; re-tune with `--tune` after changing models |
| `SOPHIA_LLM_PROVIDER`, `_MODEL`, `_API_KEY`, `_BASE_URL` | `none` | `gemini` or `openai` (any compatible endpoint) |
| `SOPHIA_DATABASE_URL` | SQLite in data dir | e.g. `postgresql+psycopg://…` |

## 21. Docker setup

```bash
cp .env.example .env
docker compose up --build
```

| Service | URL | Notes |
|---|---|---|
| UI | http://localhost:8080 | nginx, proxies `/api` |
| API | http://localhost:8000/docs | non-root user, health check, CPU torch |
| Qdrant | http://localhost:6333/dashboard | Persistent `qdrant_storage` volume |

Volumes `app_data` (SQLite and uploads) and `model_cache` (models) persist across restarts. On the first start the backend downloads the transformer models (about 200 MB) and indexes the sample corpus. Build with `--build-arg PRELOAD_MODELS=true` to bake the models into the image instead. No secrets are copied into images; configuration comes from `.env`.

## 22. Deployment

| Component | Free-tier option | How |
|---|---|---|
| Frontend | **Vercel** | Import `frontend/` (has `vercel.json`); set `VITE_API_URL=https://<your-space>.hf.space` |
| Backend | **Hugging Face Spaces** (Docker SDK) | Copy `deploy/huggingface/Dockerfile` and `README.md` (Space metadata) to the Space root with `backend/`, `sample_documents/`, `evaluation/`; set secrets `SOPHIA_SECRET_KEY`, `SOPHIA_CORS_ORIGINS=["https://<app>.vercel.app"]` |
| Vector DB | Embedded Qdrant on the Space disk, or **Qdrant Cloud** free cluster | Set `SOPHIA_QDRANT_URL`, `SOPHIA_QDRANT_API_KEY` |
| LLM | none (extractive), Gemini free tier, Groq, or local Ollama | `SOPHIA_LLM_*` |
| Lightweight alternative | **Streamlit Community Cloud** | `deploy/streamlit/streamlit_app.py` runs the real pipeline in-process |

Honest limits of free tiers:
- Free Spaces sleep when idle, and their disk is **ephemeral** unless persistent storage is enabled. Embedded Qdrant and SQLite are rebuilt from the sample corpus on restart, and uploads are lost. Use Qdrant Cloud plus an external Postgres for durability.
- CPU-only free hardware makes the first request slow while models load.
- Vercel hosts only the static UI.

## 23. GitHub Actions

`.github/workflows/ci.yml` runs on every push and pull request:
- **backend**: install, Ruff, pytest (58 tests on real embedded Qdrant and real offline models), and an evaluation smoke run;
- **frontend**: `npm ci`, ESLint, `tsc`, Vitest (8 tests), production build;
- **docker**: `docker compose config` and image builds.

## 24. Screenshots

| | |
|---|---|
| ![Workspace](docs/screenshots/workspace.png) Welcome workspace | ![Answer](docs/screenshots/answer-citation-drawer.png) Verified answer, conflict disclosure, source drawer |
| ![Knowledge base](docs/screenshots/knowledge-base.png) Knowledge Base | ![Explorer](docs/screenshots/document-explorer.png) Document Explorer |
| ![Compare](docs/screenshots/version-compare.png) Version comparison | ![Inspector](docs/screenshots/retrieval-inspector.png) Retrieval inspector (dense ∥ BM25 → RRF → rerank) |
| ![Benchmark](docs/screenshots/benchmark.png) Benchmark results | ![Health](docs/screenshots/system-health.png) System health |

(Screenshots were taken in a sandbox without access to Google Fonts, so system fallback fonts are shown.)

## 25. Limitations

- **Reported results use the offline fallbacks.** The cross-encoder and Sentence Transformers paths are implemented but were not executed in the build environment (no Hugging Face access). Run `python evaluation/scripts/run_evaluation.py --fresh` with the default settings to measure them. Thresholds may need re-tuning (`--tune`).
- **Not run in the build environment:**
  - The Docker images and the Compose stack were written and `docker compose config`-validated, but not built or started there (no Docker daemon).
  - Server-mode Qdrant was not exercised; all tests use embedded Qdrant, which shares the client API.
  - The LLM providers were tested with mocked responses only.
- **Small evaluation sets.** They are synthetic but realistic, and the golden set was used during development (see §16).
- **Heuristic intent detection.** Temporal and version-change intent is regex-based (see h08).
- **Lexical verification.** Citation checks are lexical and numeric. They catch invented numbers and off-topic citations, not subtle paraphrase errors; an NLI model would be stronger.
- **Unsupported content.** No OCR (scanned PDFs are rejected with a clear message); no images or charts inside documents.
- **Demo authentication.** Passwordless demo users, not SSO. Single-process background ingestion (no task queue).

## 26. Future improvements

- An NLI or LLM-judge faithfulness check, and an LLM-based sufficiency and temporal-intent classifier, evaluated on the held-out set.
- Query expansion from the terminology map for BM25 (with an ablation), learned sparse models (SPLADE), and per-collection RRF weighting.
- OCR for scanned PDFs (Tesseract or docTR); layout-aware table extraction for borderless tables.
- SSO (OIDC), a document-level ACL editor, an audit log, and Postgres with Alembic migrations.
- A task queue (RQ or Celery) for ingestion, incremental re-embedding, and Qdrant snapshots.
- A larger human-labelled evaluation set with inter-annotator agreement, and CI regression gates on MRR and abstention.
