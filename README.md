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
| **Developer / reviewer** | Retrieval playground showing dense, BM25, RRF and reranked results side by side; benchmark results on five labelled datasets. |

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
- **Policy versioning.** Active, superseded and scheduled states are resolved automatically. Historical questions ("on 1 March 2024", "in 2023", "previous policy", "version 1.0") are routed to the version in effect at that time. Clause-level version comparison is included.
- **Evidence-grounded answers.** Answers come from an LLM (Gemini or any OpenAI-compatible API, local models included) or, with no LLM, from an *extractive* mode that quotes policy text verbatim.
- **Citation verification.** Every claim is checked against its cited passage: numbers must match and wording must overlap. "Verified" appears only when every factual claim passes.
- **Refusal by meaning.** A relevance model judges whether a passage *answers* the question, not whether it shares its words. Every reply carries one of six states (answerable, partially answerable, unanswerable, conflicted, wrong version, no access). A refusal says what is missing and shows the closest passages, marked as not a confirmed answer.
- **Streaming progress.** Answers arrive over server-sent events with the real pipeline stages. The answer text itself is sent only after verification.
- **Conflict disclosure.** When two active policies state different values, SOPhia says so and cites both.
- **Security.** Access control is enforced inside the Qdrant filter (restricted documents never reach the ranking). Prompt injection inside documents is scrubbed. Uploads are validated by magic bytes, size, page count and unpacked size. Sign-in is either an open demo or real accounts: Argon2id password hashes, short-lived access tokens, revocable sessions, lockout and self-service password reset. Requests are rate limited.
- **Quantitative evaluation.** Four configurations are compared on a 45-question golden set and three held-out sets of 18, 27 and 40 questions and an 88-question semantic set (Recall, MRR, nDCG, Precision, Hit Rate and latency), plus answer-level metrics.
- **Business UI.** Built with React, TypeScript, Tailwind and Framer Motion, for desktop and mobile: a Dashboard, a citation drawer with highlighted evidence, Knowledge Base with a live processing pipeline, Document Explorer, Version Comparison, Evaluation Playground, Analytics and System Health.
- **Operations.** Docker Compose (Qdrant, API, UI), GitHub Actions, 217 backend and 34 frontend tests.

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
  DB[(SQLite / PostgreSQL<br/>documents · chunks · accounts · logs)]
  UI -->|REST + SSE /api/v1| API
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
        → reranker → version check → evidence model → answer | partly answer | refuse
        → generate → citation validation → response + log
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
| Evidence check | `Alibaba-NLP/gte-reranker-modernbert-base` (Apache-2.0, about 575 MB) | The stricter word-overlap check (§12) |

The fallbacks are a **recovery mode only**. With `auto` backends a model that fails to load falls back, logs a `FALLBACK:` warning with the reason, and is reported as `degraded` on `/system/health` and in the UI (the top bar then reads "Fallback Reranker"). With `SOPHIA_ALLOW_MODEL_FALLBACK=false` (the Docker Compose and Hugging Face Space default) a failed load is a startup error instead. `/system/health` also runs a real **inference probe** on the dense model and the cross-encoder (a paraphrase must outscore an unrelated sentence) and reports the measured scores, so "active" means the model actually produced sensible output, not merely that the package imported.

The results in §16 were produced with the **real models** (`sentence-transformers/all-MiniLM-L6-v2`, FastEmbed `Qdrant/bm25`, `cross-encoder/ms-marco-MiniLM-L-6-v2`); the earlier fallback-model results are kept for comparison (`evaluation/results/offline_*`). Library versions are pinned in [`backend/constraints.txt`](backend/constraints.txt) so the numbers are reproducible.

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
7. **Evidence sufficiency.** See below.
8. **Conflict detection.** Two strongly relevant passages from *different active* policies whose sentences share specific query terms but state different values of the same kind are flagged. The evidence model must judge both sentences relevant to the question.

**Can the evidence answer the question?** ([answerability.py](backend/app/services/context/answerability.py)) No single similarity score decides. The checks run in this order, and a later one can never undo an earlier one:

| Step | Check |
|---|---|
| Access | Passages the user may not read are filtered out inside Qdrant, so they are never scored or sent to an LLM |
| Version | Passages from a document that was not in effect on the date asked about are removed |
| Relevance | The evidence model reads the question with the 3 best passages. One must score at least 1.77 (a raw model score, chosen on development data). It also tries the question in policy wording ("vacation" → "annual leave", from the admin-editable [terminology map](backend/app/services/context/terminology.json)) |
| Parts | "How many sick days do I get, and is dental covered?" is judged as two questions |
| Form | A question for hours or an amount of money needs a passage that states one |
| Conflict | Active policies that disagree are both shown; none is chosen |
| Citations | After generation, every sentence is still checked against its source (§14) |

| State | Meaning |
|---|---|
| `ANSWERABLE` | Answered from the policy in effect, with citations |
| `PARTIALLY_ANSWERABLE` | One part is answered; the part no policy covers is named |
| `UNANSWERABLE` | Refused; the closest passages are listed as unconfirmed |
| `CONFLICTED` | Both values are shown, each with its source |
| `WRONG_VERSION` | No version was in effect on the date asked about |
| `UNAUTHORIZED` | Only used if an administrator allows disclosing that a restricted document may match. By default the user sees an ordinary refusal and only administrators see the count |

If the evidence model cannot be loaded and fallbacks are allowed, the older word-overlap check decides: the share of specific question words found in the evidence, weighted by rarity, must reach 0.6. It refuses far more paraphrased questions, and System Health reports it as degraded.

## 13. LLM generation

`services/generation/llm.py` provides one interface for four providers:
- `groq`: Groq's OpenAI-compatible API (default model `openai/gpt-oss-120b`)
- `gemini`: Google Gemini REST API (default `gemini-3.6-flash`)
- `openai`: any OpenAI-compatible endpoint, including OpenAI, OpenRouter, Together, Ollama, vLLM and LM Studio
- `none` (default): extractive answers

The API key is read only from `SOPHIA_LLM_API_KEY` (`.env` locally, a secret on the Space). It is sent in a request header, never in a URL, and is redacted from every error message, so it cannot reach logs, API responses or the browser. Calls have a bounded timeout (`SOPHIA_LLM_TIMEOUT_S`, default 30 s) and retry rate limits and transient errors with backoff (`SOPHIA_LLM_MAX_RETRIES`, honouring `Retry-After`).

The LLM path was tried end to end with a small local model (Qwen2.5 1.5B on a llama.cpp server) and six questions: correctly cited answers were shown, and a wrong one (it gave the hotel cap as the per diem) was rejected and replaced by the quoted policy. Groq and Gemini have only been tested against mocked responses.

**The LLM never decides whether to answer.** Retrieval, reranking and the context manager's abstention gates run first; the LLM is called only when the evidence is sufficient, and it sees only the numbered, verified evidence. Its draft then goes through the same citation verification as every other answer (§14). With `SOPHIA_LLM_REQUIRE_VERIFIED=true` (default) a draft in which any factual sentence is uncited or unsupported is discarded and the verbatim extractive answer is shown instead; the reason is recorded in `generation.fallback_reason`. An LLM abstention is always respected. So "Verified" in the UI still means "every factual claim matched its cited passage", with or without an LLM.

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
- An LLM draft that is not fully verified is **never shown**: it is replaced by the verbatim extractive answer (`SOPHIA_LLM_REQUIRE_VERIFIED=true`, default) or, with that setting off, an answer with no valid citation is replaced by the abstention message.
- Each citation gets the source sentences that best support it. The drawer highlights them in the page preview.

Other safeguards: input validation on every endpoint; extension, magic-byte, size and UTF-8 checks on uploads; sanitised file names; signed access tokens and revocable sessions (§17); role checks on every protected endpoint; restricted documents return 404 rather than 403, so their IDs aren't disclosed; per-user and per-address rate limits; security headers; centralised error handling; structured logging; a production start refuses the default secret and requires an explicit `SOPHIA_AUTH_MODE`.

## 15. Evaluation methodology

**Datasets.**
- [`golden_dataset.json`](evaluation/golden_dataset/golden_dataset.json): 45 questions in 15 categories, including exact keyword, synonym, semantic, numeric limit, table, procedural, multi-document, historical, superseded trap, version change, conflict, similar policy names, access control, prompt injection, misleading terminology and insufficient evidence. 39 have answer-bearing passages; 6 should be abstained on.
- [`holdout_dataset.json`](evaluation/golden_dataset/holdout_dataset.json): 18 questions written *after* development and originally run once. **No longer fully clean:** three of its misses (h05, h08, plus golden q21) were fixed deliberately in the real-model update (§16), so its numbers after that update are partly tuned.
- [`holdout_v2_dataset.json`](evaluation/golden_dataset/holdout_v2_dataset.json): 27 questions (22 answerable, 5 abstention), **frozen before any prediction was made on them** and run once. That run exposed too many refusals. The set was then used to adjust the evidence gate, so it is now development data; the published numbers are from the single run before that change.
- [`holdout_v3_dataset.json`](evaluation/golden_dataset/holdout_v3_dataset.json): 40 questions (28 answerable, 12 abstention), mostly paraphrases in employees' own words. Written and frozen before the first gate change. Each version of the system was run on it **once**, and its questions, thresholds or wordings were never tuned on. Its results were known when the semantic check was designed, so it is not a blind test of that design, but it is **the most honest estimate here**.
- [`semantic_dev_dataset.json`](evaluation/golden_dataset/semantic_dev_dataset.json): 88 questions (53 answerable, 35 not) written to develop the semantic check, each labelled with the expected state. **Development data:** the model, threshold and synonyms were chosen on it.

The SHA-256 of both frozen files is checked by the test suite.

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

**Answer metrics.** These use the full pipeline (extractive mode, or the configured LLM):
- abstention accuracy, false-answer rate, unsupported-answer rate (answered but `partially_verified`), and the same as absolute **counts** (false answers, false abstentions, unsupported answers, answered-but-missing-key-facts);
- citation location accuracy (a relevant cited passage has the expected section and page, where labelled);
- for LLM runs: answers generated by the LLM vs. replaced by the verbatim answer after failing verification, and LLM call errors;
- citation precision (cited chunks with grade ≥ 1) and citation answer-hit (cites ≥ 1 grade-2 chunk);
- key-fact recall;
- faithfulness (supported ÷ factual claims). It is an automatic lexical check and is near 1.0 by construction in extractive mode;
- historical-version accuracy, conflict detection, and forbidden-content rate (injected instructions appearing in answers).

**Reproduce** (real models: `pip install -c backend/constraints.txt -r backend/requirements-ml.txt --extra-index-url https://download.pytorch.org/whl/cpu`):
```bash
SOPHIA_ALLOW_MODEL_FALLBACK=false python evaluation/scripts/run_evaluation.py --fresh --tune   # golden set + threshold sweep + gate margins
SOPHIA_ALLOW_MODEL_FALLBACK=false python evaluation/scripts/run_evaluation.py --dataset holdout
SOPHIA_ALLOW_MODEL_FALLBACK=false python evaluation/scripts/run_evaluation.py --dataset holdout_v2
SOPHIA_ALLOW_MODEL_FALLBACK=false python evaluation/scripts/run_evaluation.py --dataset holdout_v3
SOPHIA_ALLOW_MODEL_FALLBACK=false python evaluation/scripts/run_evaluation.py --dataset semantic_dev
python evaluation/scripts/plot_results.py   # redraw the charts in §16
# LLM-enabled run (needs SOPHIA_LLM_PROVIDER / SOPHIA_LLM_API_KEY in .env), written with an llm_ prefix:
python evaluation/scripts/run_evaluation.py --prefix llm_
```
`--tune` refuses to run on a held-out set. Results are written to `evaluation/results/` (`latest.json`, `results.md`, `<dataset>_*`, plus a timestamped JSON per run) and shown in the Evaluation page.

## 16. Evaluation results

> Measured on 2026-12-30 with the **real models** (MiniLM dense, FastEmbed BM25, MiniLM cross-encoder; fallbacks disabled) and **no LLM**, on a laptop CPU. No LLM-generated answers have been evaluated yet. Corpus: 17 documents, 108 chunks. Full reports: [golden](evaluation/results/results.md), [held-out v1](evaluation/results/holdout_results.md), [v2](evaluation/results/holdout_v2_results.md), [v3](evaluation/results/holdout_v3_results.md), [semantic dev](evaluation/results/semantic_dev_results.md). The search latencies in the two tables below are from an earlier run of the same search code.

**In short:** search finds the right passage, and judging meaning instead of shared words almost doubled the answers on unseen paraphrases (10 → 18 of 28) with no wrong answer to an unanswerable question. It still refuses 10 of 28, and answers take longer.

![MRR by search method and question set](docs/evaluation/mrr.svg)

**Golden set** (39 retrieval questions, development data):

| Configuration | Hit@1 | Hit@5 | MRR | Recall@5 | Precision@5 | nDCG@5 | nDCG@10 | Latency mean |
|---|---|---|---|---|---|---|---|---|
| A · Vector-only | 0.795 | 0.974 | 0.870 | 0.936 | 0.226 | 0.865 | 0.886 | 16.6 ms |
| B · BM25-only | 0.769 | **1.000** | 0.868 | **0.987** | **0.246** | 0.887 | 0.894 | 17.4 ms |
| C · Hybrid (RRF) | 0.795 | **1.000** | 0.882 | 0.974 | 0.241 | 0.892 | 0.903 | 24.9 ms |
| D · Hybrid + reranker | **0.949** | **1.000** | **0.970** | **0.987** | **0.246** | **0.948** | **0.958** | 359.6 ms |

**Held-out v3** (28 retrieval questions, frozen, single run):

| Configuration | Hit@1 | Hit@5 | MRR | Recall@5 | Precision@5 | nDCG@5 | nDCG@10 | Latency mean |
|---|---|---|---|---|---|---|---|---|
| A · Vector-only | **0.821** | 0.964 | 0.889 | 0.893 | 0.207 | 0.847 | 0.866 | 16.7 ms |
| B · BM25-only | 0.536 | 0.857 | 0.666 | 0.804 | 0.186 | 0.672 | 0.711 | 16.8 ms |
| C · Hybrid (RRF) | **0.821** | **1.000** | **0.893** | 0.946 | 0.221 | 0.878 | 0.885 | 25.3 ms |
| D · Hybrid + reranker | 0.786 | **1.000** | 0.866 | **0.964** | **0.229** | **0.879** | **0.887** | 363.5 ms |

MRR (A / B / C / D) on the other sets: held-out v1 0.889 / 1.000 / 1.000 / 1.000, held-out v2 0.740 / 0.864 / 0.860 / 0.924, semantic dev 0.839 / 0.607 / 0.786 / 0.801.

![Answer outcomes by question set](docs/evaluation/answer-outcomes.svg)

**End-to-end answers, before and after the semantic evidence check** (configuration D + quoted answers + citation validation). Both versions ran on the same questions, index and laptop on the same day; "before" is commit `6f6bd52` (reports: `evaluation/results/before_*`). Search is unchanged, so its metrics are identical.

| Metric (before → now) | Golden (45) | Held-out v1 (18) | Held-out v2 (27) | Semantic dev (88) | **Held-out v3 (40)** |
|---|---|---|---|---|---|
| Role of the set | development | development | development | development | **never tuned on** |
| Answerable questions answered | 39 → 39 / 39 | 14 → 14 / 15 | 16 → 19 / 22 | 12 → 35 / 53 | **10 → 18 / 28** |
| … correct and complete | 39 → 39 | 14 → 14 | 16 → 19 | 11 → 33 | **10 → 17** |
| False refusals | 0 → 0 | 1 → 1 | 6 → 3 | 41 → 18 | **18 → 10** |
| False-refusal rate | 0% → 0% | 7% → 7% | 27% → 14% | 77% → 34% | **64% → 36%** |
| False answers | 0 → 0 / 6 | 0 → 0 / 3 | 1 → 0 / 5 | 3 → 3 / 35 | **0 → 0 / 12** |
| Evidence decision correct, now | 1.000 | 0.944 | 0.889 | 0.761 | **0.750** |
| Citation precision | 0.840 → 0.900 | 0.964 → 0.929 | 0.896 → 0.904 | 0.917 → 0.819 | **0.917 → 0.898** |
| Mean latency, s | 0.7 → 2.4 | 0.7 → 2.2 | 0.4 → 1.3 | 0.4 → 1.3 | **0.4 → 2.0** |

In all runs every answer passed the citation check, historical-version accuracy was 1.0, and no injected instruction reached an answer. The expected state was predicted for 75% of the semantic dev questions, and one of its two expected conflicts was detected. Laptop speed varied between runs, so read the latencies as rough.

**What the numbers say**
- **Hybrid search is the robust choice.** BM25 falls to MRR 0.666 when employees use their own words (v3); vector-only is weakest on v2. Hybrid had the answer in the top 5 for every question of the first four sets, and for 91% of the semantic dev set, where vector-only did better (96%).
- **The reranker helps on golden and v2, makes no difference on v1, and slightly hurts on v3.** Golden MRR rises from 0.882 to 0.970 and v2 from 0.860 to 0.924, while v3 drops from 0.893 to 0.866. It also takes over 90% of search time (about 337 of 364 ms).
- **Judging meaning works, on development and unseen questions alike.** False refusals fell from 64% to 36% on v3. The gain on the semantic dev set (77% to 34%) is optimistic, because the model and threshold were chosen there.
- **Not everything answered is right.** Three unanswerable semantic dev questions still get a related but wrong passage, and one v3 answer omits the fact that was asked for. Raising the threshold to 2.0 removed all false answers on the development sets, but answered 93 instead of 107 of their 129 questions.
- **Faithfulness is near 1.0 by construction** without an LLM, because answers are quotations.
- The sets are small and written by the project itself: one question moves a rate by 2–7 points.

**Compared with the lightweight fallback models** (golden set, 2026-12-03, [report](evaluation/results/offline_results.md)): MRR of configuration D rose from 0.895 to 0.970 and vector-only from 0.718 to 0.870, while latency of D rose from 16 to 360 ms.

## 17. Accounts, roles and API

**Sign-in modes** (`SOPHIA_AUTH_MODE`): `demo` offers named accounts without passwords, for local evaluation. `password` uses real accounts.

| Role | Can do |
|---|---|
| **Administrator** | Everything: documents, user management, sign-in settings, analytics, evaluation. Reads all departments |
| **Employee** | Ask, browse and compare documents, own history and feedback. Reads public documents, and restricted ones of their own department |
| **Demo user** | Guest session, off by default. Reads only the public documents of one department; cannot upload, administer or change a password |
| **Developer** | Employee rights plus the retrieval inspector and evaluation |

- **Passwords** are hashed with Argon2id (12+ characters, common ones refused). Older scrypt hashes keep working and are upgraded at the next sign-in.
- **Sessions.** The access token lives 15 minutes and is kept in browser memory only. A rotating refresh token sits in an HttpOnly, SameSite cookie; the database holds only its SHA-256. Reusing an old refresh token ends the session. Signing out, deactivating an account or changing its password takes effect at once.
- **Brute force.** Per-address and per-account rate limits, a temporary lock after 10 wrong passwords, and the same message for every failed sign-in.
- **Password reset.** One-time links, valid 30 minutes (24 hours when an administrator creates one). The reply is the same whether or not the address exists. Without SMTP, development writes the message to `<data dir>/outbox`; in production an administrator creates the link in User Management.
- **Department access** is enforced by the server for listings, files, search (both Qdrant branches), LLM context, citations, comparisons and history. Changing a document ID in a request returns 404.


Interactive docs are at `http://localhost:8000/docs` (Swagger). All routes are under `/api/v1` and require `Authorization: Bearer <token>` except login, users and health.

| Method | Path | Role | Purpose |
|---|---|---|---|
| POST | `/auth/login` · `/auth/refresh` · `/auth/logout` · `/auth/demo` | — | Sign in, renew, sign out, guest session (if enabled) |
| GET | `/auth/config` · `/auth/users` · `/auth/me` | — · — · any | Sign-in mode · demo accounts (demo mode only) · own profile |
| POST | `/auth/change-password` · `/auth/forgot-password` · `/auth/reset-password` | any · — · — | Password self-service |
| GET, POST | `/auth/accounts` | admin | Search and filter, or create accounts |
| PATCH | `/auth/accounts/{username}` | admin | Edit details, role, department, status or password |
| POST | `/auth/accounts/{username}/reset-link` · `/sign-out` | admin | One-time reset link · end all sessions |
| GET, PATCH | `/auth/settings` | admin | Session length, lockout, demo access |
| POST | `/documents/upload` | admin | Multipart upload (+ optional metadata overrides) → 202, processed in background |
| GET | `/documents` | any | List visible documents (`department`, `category`, `status`, `q`) |
| GET | `/documents/{id}` · `/pages` · `/chunks` · `/versions` · `/related` · `/file` | any | Detail, extracted pages and blocks, chunks, version history, related documents, original file |
| GET | `/documents/compare?old=&new=` | any | Clause-level diff |
| PATCH | `/documents/{id}` | admin | Edit metadata (propagated to Qdrant payload) |
| POST | `/documents/{id}/reindex` · `/activate` | admin | Re-run pipeline · set active version |
| DELETE | `/documents/{id}` | admin | Delete document, vectors and file; recompute versions |
| POST | `/chat/query` | any | Ask a question (`department`, `version_scope`) |
| POST | `/chat/stream` | any | Same, as server-sent events: `stage` events, then `answer` or `error` |
| GET | `/chat/history` · `/chat/history/{id}` | any | Own previous questions and full responses |
| POST | `/feedback` | any | 👍/👎 on an own answer |
| POST | `/retrieval/search` | admin, dev | All retrieval stages for a query, with tunable k values |
| POST | `/retrieval/evaluate` · GET `/retrieval/evaluation` · GET `/retrieval/dataset` | admin, dev | Run or read benchmark |
| GET | `/analytics/dashboard` | any | Dashboard figures: whole system for administrators, own questions otherwise |
| GET | `/analytics/overview` · `/analytics/retrieval` | admin · admin, dev | Usage and quality from real logs |
| GET | `/system/health` · `/system/metrics` | — · admin, dev | Component health · measured route latency |

Errors share one shape: `{"error": "<code>", "message": "...", "details": {...}}`.

## 18. Project structure

```
backend/
  app/
    api/routes/          documents · chat · retrieval · system (auth, analytics, health)
    core/                config · security (users, roles, passwords) · sessions · auth_settings · mailer · ratelimit · errors · logging
    database/ models/ schemas/
    services/
      ingestion/         extractors · cleaning · metadata · chunker · pipeline
      embeddings/        dense (sentence-transformers | wordllama) · sparse (fastembed | builtin BM25)
      retrieval/         qdrant_store · filters · hybrid · corpus_stats
      reranking/         cross-encoder | interaction fallback
      context/           query_analysis · dates · manager · answerability · evidence_model · terminology.json
      generation/        prompts · llm providers · extractive · answerer
      citations/         validator
      evaluation/        metrics · runner
      versioning/        statuses · temporal resolution · comparison
      analytics/
    utils/  main.py
  scripts/               generate_sample_documents · corpus_content · preload_models · build_wordllama_tokenizer
  tests/                 auth · answerability · ingestion · retrieval · generation · metrics · api · platform · regressions
frontend/src/
  components/{sidebar,chat,citations,documents,shared}  pages/{LandingPage,Dashboard,Workspace,KnowledgeBase,
  DocumentExplorer,VersionCompare,Evaluation,Analytics,System,Settings,Users,Auth}  layouts/ hooks/ services/ types/ animations/ test/
evaluation/  golden_dataset/ · scripts/{run_evaluation,plot_results}.py · results/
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
| `SOPHIA_AUTH_MODE` | `demo` (**required** in production) | `demo`: anyone can sign in as any demo account. `password`: real accounts |
| `SOPHIA_ADMIN_USERNAME`, `_ADMIN_PASSWORD` | `admin`, empty | First administrator in password mode (12+ characters) |
| `SOPHIA_ADMIN_EMAIL`, `SOPHIA_APP_URL` | empty, localhost:8080 | Needed for "Forgot your password?" and its links |
| `SOPHIA_ACCESS_TOKEN_MINUTES`, `_REFRESH_TOKEN_DAYS` | 15, 7 | Access token and session length |
| `SOPHIA_LOCKOUT_ATTEMPTS`, `_LOCKOUT_MINUTES` | 10, 15 | Temporary lock after wrong passwords |
| `SOPHIA_COOKIE_SAMESITE` | `lax` | `none` when UI and API are on different sites (needs HTTPS) |
| `SOPHIA_DEMO_ACCESS_ENABLED`, `_DEMO_DEPARTMENT` | `false`, HR & Benefits | Guest sessions in password mode |
| `SOPHIA_SMTP_HOST`, `_PORT`, `_USERNAME`, `_PASSWORD`, `_FROM` | empty | Mail server for reset links |
| `SOPHIA_RATE_LIMIT_ENABLED`, `_RATE_LIMIT_*_PER_MIN` | `true` | Limits for sign-in, chat, upload and evaluation |
| `SOPHIA_QDRANT_URL` / `_API_KEY` | empty | Empty = embedded Qdrant |
| `SOPHIA_DENSE_BACKEND` / `_MODEL` | `auto` / all-MiniLM-L6-v2 | `wordllama` forces the offline model |
| `SOPHIA_SPARSE_BACKEND` | `auto` | `fastembed` or `builtin` |
| `SOPHIA_RERANKER_BACKEND` / `_MODEL` | `auto` / ms-marco-MiniLM-L-6-v2 | `fallback`, `none` |
| `SOPHIA_EVIDENCE_BACKEND`, `_EVIDENCE_MODEL` | `auto`, gte-reranker-modernbert-base | `lexical` = word-overlap check only |
| `SOPHIA_MIN_EVIDENCE_SCORE` | 1.77 | Higher = safer but more refusals. Specific to the model; re-tune on development data only |
| `SOPHIA_ALLOW_MODEL_FALLBACK` | `true` (Compose / Space: `false`) | `false` = a model that fails to load is an error, never a silent fallback |
| `SOPHIA_DENSE_TOP_K`, `_SPARSE_TOP_K`, `_RRF_K`, `_FUSED_CANDIDATES`, `_RERANK_TOP_N` | 30, 30, 60, 20, 5 | Retrieval depth |
| `SOPHIA_MIN_RERANK_SCORE_*`, `SOPHIA_MIN_EVIDENCE_COVERAGE` | −4.0 / 0.34, 0.6 | Fallback word-overlap check only (relaxed by `SOPHIA_STRONG_RERANK_SCORE_CROSS_ENCODER` 1.25 and `SOPHIA_MIN_EVIDENCE_COVERAGE_STRONG` 0.35); re-tune with `--tune` after changing models |
| `SOPHIA_LLM_PROVIDER`, `_MODEL`, `_API_KEY`, `_BASE_URL` | `none` | `groq`, `gemini` or `openai` (any compatible endpoint); the key is a secret, never sent to the frontend |
| `SOPHIA_LLM_TIMEOUT_S`, `_MAX_RETRIES`, `_REQUIRE_VERIFIED` | 30, 2, `true` | Timeout, retries with backoff, verified-only LLM answers |
| `SOPHIA_CORS_ORIGINS`, `SOPHIA_CORS_ORIGIN_REGEX` | localhost | JSON list of frontend origins; regex e.g. for Vercel preview URLs |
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
| Qdrant | http://localhost:6333/dashboard | Qdrant **server** container (`qdrant/qdrant:v1.20.4`, matching `qdrant-client` 1.20), persistent `qdrant_storage` volume |

The API and Qdrant ports are bound to this machine only. If a port is taken, set `SOPHIA_UI_PORT`, `SOPHIA_API_PORT` or `SOPHIA_QDRANT_PORT`. The backend reaches Qdrant by its Compose service name (`SOPHIA_QDRANT_URL=http://qdrant:6333`), not embedded mode, and starts only after Qdrant's health check passes; the UI starts only after the backend's. Volumes `app_data` (SQLite and uploads) and `model_cache` (models) persist across restarts. On the first start the backend downloads the transformer models (about 800 MB) and indexes the sample corpus (the health check allows 15 minutes for this). Build with `--build-arg PRELOAD_MODELS=true` to bake the models into the image instead. In Compose, `SOPHIA_ALLOW_MODEL_FALLBACK` defaults to `false`: the stack runs the real models or fails loudly. No secrets are copied into images (`.env*` is docker-ignored); configuration, including `SOPHIA_LLM_API_KEY`, comes from `.env` at run time.

## 22. Deployment

| Component | Free-tier option | How |
|---|---|---|
| Backend | **Hugging Face Spaces** (Docker SDK) | `HF_TOKEN=… SOPHIA_ADMIN_PASSWORD=… python deploy/huggingface/deploy_space.py <user>/<space> --cors-origin https://<app>.vercel.app` (or `--demo-auth` instead of the password, for an open demo) assembles the Space (Dockerfile with the models baked in, metadata README, `backend/`, `sample_documents/`, `evaluation/`), uploads it through the Hub API, and sets the secrets (`SOPHIA_SECRET_KEY` generated, optional `SOPHIA_LLM_API_KEY`, `SOPHIA_QDRANT_*` taken from your environment) and the CORS variables. `--dry-run` shows the bundle without uploading |
| Frontend | **Vercel** | Project root `frontend/` (has `vercel.json`); set `VITE_API_URL=https://<user>-<space>.hf.space` at build time. The UI only ever holds the API URL, never a key |
| Vector DB | Embedded Qdrant on the Space disk, or **Qdrant Cloud** free cluster | Set `SOPHIA_QDRANT_URL`, `SOPHIA_QDRANT_API_KEY` |
| LLM | none (extractive), Gemini free tier, Groq, or local Ollama | `SOPHIA_LLM_*` |
| Lightweight alternative | **Streamlit Community Cloud** | `deploy/streamlit/streamlit_app.py` runs the real pipeline in-process |

**Status:** not deployed yet; this needs a Hugging Face token and a Vercel account. Set `VITE_API_URL` on Vercel after the Space is running, then redeploy the Space with the final `--cors-origin`.

Honest limits of free tiers:
- Free Spaces sleep when idle, and their disk is **ephemeral** unless persistent storage is enabled. Embedded Qdrant and SQLite are rebuilt from the sample corpus on restart, and uploads are lost. Use Qdrant Cloud plus an external Postgres for durability.
- CPU-only free hardware makes the first request slow while models load.
- Vercel hosts only the static UI.

## 23. GitHub Actions

`.github/workflows/ci.yml` runs on every push and pull request:
- **backend**: pinned install (`-c constraints.txt`, no torch), Ruff (backend, evaluation and deploy scripts), pytest on real embedded Qdrant with the small offline models (no transformer downloads; the LLM is mocked), an evaluation smoke run, and a dry run of the Space bundle. The frozen held-out sets' checksums are part of pytest. `SOPHIA_TEST_REAL_MODELS=1 pytest` runs the same suite, plus the real-model regression tests, on the transformer models locally;
- **frontend**: `npm ci`, ESLint, `tsc`, Vitest, production build;
- **docker**: `docker compose config`, `docker build --check` on all three Dockerfiles, image builds, and a smoke test that starts the backend image and checks `/system/health`.

## 24. Screenshots

| | |
|---|---|
| ![Workspace](docs/screenshots/workspace.png) Welcome workspace | ![Answer](docs/screenshots/answer-citation-drawer.png) Verified answer, conflict disclosure, source drawer |
| ![Knowledge base](docs/screenshots/knowledge-base.png) Knowledge Base | ![Explorer](docs/screenshots/document-explorer.png) Document Explorer |
| ![Compare](docs/screenshots/version-compare.png) Version comparison | ![Inspector](docs/screenshots/retrieval-inspector.png) Retrieval inspector (dense ∥ BM25 → RRF → rerank) |
| ![Benchmark](docs/screenshots/benchmark.png) Benchmark results | ![Health](docs/screenshots/system-health.png) System health |
| ![Conflict](docs/screenshots/conflict.png) Conflicting policies: both sides shown | ![Wrong version](docs/screenshots/wrong-version.png) No version for that date: refused, with the reason |
| ![Partial](docs/screenshots/partial-answer.png) Partly answered: the open part is named | ![Users](docs/screenshots/user-management.png) User management |


## 25. Limitations

- **Small evaluation sets.** They are synthetic but realistic. The golden set was used during development, and the original held-out set has been partly tuned on since (h05, h08); v2 became development data after its single run; only v3 (40 questions) was never tuned on. One question moves a rate by 2–6 points.
- **CPU latency.** The cross-encoder reranks 20 candidates per query on CPU; on the development laptop that is the dominant cost (§16). A GPU, fewer candidates (`SOPHIA_FUSED_CANDIDATES`) or a smaller reranker reduce it.
- **Still too many refusals on indirect wording.** 10 of 28 answerable v3 questions were refused although the passage was in the top 5 (§16), e.g. "Is it OK to have wine with dinner on expenses?". A lower `SOPHIA_MIN_EVIDENCE_SCORE` answers more, at the price of wrong answers. A configured LLM does not change this, because the check runs first.
- **An answer can be verified and still incomplete.** One v3 answer (p23) quotes the right SOP but not the sentence that was asked for. Citation checks prove that a sentence is in the source, not that it answers the question.
- **The evidence model costs time.** An answer takes about 1.3–2.4 s on the development laptop instead of 0.4–0.7 s.
- **The evidence model reads only the 3 best passages.** With very indirect wording ("My stomach hurts, may I stay in bed?") the reranker may not rank the right passage among them, so the question is refused.
- **Heuristic intent detection.** Temporal and version-change intent is regex-based (extended for "before the current …" phrasing); unusual phrasings can still be missed.
- **Lexical verification.** Citation checks are lexical and numeric. They catch invented numbers, uncited statements and off-topic citations, not subtle paraphrase errors; an NLI model would be stronger. LLM drafts that fail them are replaced by the verbatim answer, so an LLM never lowers the verification bar, but it can only help as far as its drafts pass the lexical check.
- **Free-tier hosting.** A Hugging Face Space has one container, so Qdrant runs embedded there unless `SOPHIA_QDRANT_URL` points at Qdrant Cloud; its disk is ephemeral (the sample corpus is re-indexed on cold start, uploads are lost).
- **Unsupported content.** No OCR (scanned PDFs are rejected with a clear message); no images or charts inside documents.
- **Authentication.** Local accounts only: no SSO and no second factor. Reset links need an SMTP server or an administrator. Rate limits are kept in process memory.
- **Public documents are public.** Employees can read unrestricted documents of every department; only documents marked restricted are limited to their department.
- Single-process background ingestion (no task queue).

## 26. Future improvements

- An NLI or LLM-judge faithfulness check, and a learned temporal-intent classifier.
- Query expansion from the terminology map for BM25 (with an ablation), learned sparse models (SPLADE), and per-collection RRF weighting.
- OCR for scanned PDFs (Tesseract or docTR); layout-aware table extraction for borderless tables.
- SSO (OIDC), multi-factor sign-in, a document-level ACL editor, an audit log, and Postgres with Alembic migrations.
- A task queue (RQ or Celery) for ingestion, incremental re-embedding, and Qdrant snapshots.
- A larger human-labelled evaluation set with inter-annotator agreement, and CI regression gates on MRR and abstention.
