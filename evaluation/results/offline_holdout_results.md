# SOPhia evaluation results — holdout set (2026-12-03T16:58:38Z)

Dataset: SOPhia held-out policy QA set v1.0 — 18 questions (15 with answer-bearing passages). Corpus: 17 documents, 108 chunks.

Models: dense `wordllama:wordllama-l2-supercat-256:256`, sparse `builtin:bm25-snowball-murmur3`, reranker `fallback-interaction:wordllama-maxsim+coverage` (cross-encoder: False), LLM provider `none`.

## Retrieval (mean over questions)

| Configuration | Hit@1 | Hit@5 | MRR | Recall@5 | Precision@5 | nDCG@5 | nDCG@10 | Latency mean (ms) | p95 (ms) |
|---|---|---|---|---|---|---|---|---|---|
| A_vector_only | 0.667 | 0.933 | 0.789 | 0.900 | 0.200 | 0.800 | 0.800 | 3.1 | 3.5 |
| B_bm25_only | 0.933 | 0.933 | 0.933 | 0.933 | 0.213 | 0.933 | 0.933 | 3.1 | 3.6 |
| C_hybrid_rrf | 0.867 | 0.933 | 0.900 | 0.900 | 0.200 | 0.883 | 0.897 | 8.2 | 9.9 |
| D_hybrid_rerank | 0.933 | 0.933 | 0.933 | 0.933 | 0.213 | 0.933 | 0.933 | 18.9 | 24.0 |

## Measured differences

| Comparison | Metric | New | Base | Δ abs | Δ rel |
|---|---|---|---|---|---|
| C_hybrid_rrf vs A_vector_only | mrr | 0.900 | 0.789 | +0.111 | +14.1% |
| C_hybrid_rrf vs A_vector_only | hit@5 | 0.933 | 0.933 | +0.000 | +0.0% |
| C_hybrid_rrf vs A_vector_only | recall@5 | 0.900 | 0.900 | +0.000 | +0.0% |
| C_hybrid_rrf vs A_vector_only | ndcg@5 | 0.883 | 0.800 | +0.083 | +10.3% |
| C_hybrid_rrf vs A_vector_only | precision@5 | 0.200 | 0.200 | +0.000 | +0.0% |
| C_hybrid_rrf vs B_bm25_only | mrr | 0.900 | 0.933 | -0.033 | -3.6% |
| C_hybrid_rrf vs B_bm25_only | hit@5 | 0.933 | 0.933 | +0.000 | +0.0% |
| C_hybrid_rrf vs B_bm25_only | recall@5 | 0.900 | 0.933 | -0.033 | -3.6% |
| C_hybrid_rrf vs B_bm25_only | ndcg@5 | 0.883 | 0.933 | -0.050 | -5.4% |
| C_hybrid_rrf vs B_bm25_only | precision@5 | 0.200 | 0.213 | -0.013 | -6.2% |
| D_hybrid_rerank vs C_hybrid_rrf | mrr | 0.933 | 0.900 | +0.033 | +3.7% |
| D_hybrid_rerank vs C_hybrid_rrf | hit@5 | 0.933 | 0.933 | +0.000 | +0.0% |
| D_hybrid_rerank vs C_hybrid_rrf | recall@5 | 0.933 | 0.900 | +0.033 | +3.7% |
| D_hybrid_rerank vs C_hybrid_rrf | ndcg@5 | 0.933 | 0.883 | +0.050 | +5.7% |
| D_hybrid_rerank vs C_hybrid_rrf | precision@5 | 0.213 | 0.200 | +0.013 | +6.7% |
| D_hybrid_rerank vs A_vector_only | mrr | 0.933 | 0.789 | +0.144 | +18.3% |
| D_hybrid_rerank vs A_vector_only | hit@5 | 0.933 | 0.933 | +0.000 | +0.0% |
| D_hybrid_rerank vs A_vector_only | recall@5 | 0.933 | 0.900 | +0.033 | +3.7% |
| D_hybrid_rerank vs A_vector_only | ndcg@5 | 0.933 | 0.800 | +0.133 | +16.6% |
| D_hybrid_rerank vs A_vector_only | precision@5 | 0.213 | 0.200 | +0.013 | +6.7% |

## MRR by question category

| Category | n | A_vector_only | B_bm25_only | C_hybrid_rrf | D_hybrid_rerank |
|---|---|---|---|---|---|
| exact_keyword | 2 | 1.000 | 1.000 | 1.000 | 1.000 |
| historical | 1 | 0.000 | 0.000 | 0.000 | 0.000 |
| numeric_limit | 4 | 0.833 | 1.000 | 1.000 | 1.000 |
| procedural | 1 | 1.000 | 1.000 | 1.000 | 1.000 |
| semantic | 3 | 0.667 | 1.000 | 0.833 | 1.000 |
| synonym | 2 | 1.000 | 1.000 | 1.000 | 1.000 |
| table | 2 | 0.750 | 1.000 | 1.000 | 1.000 |

## End-to-end answers (hybrid + reranker + context management + citation validation)

| Metric | Value |
|---|---|
| n_questions | 18 |
| abstention_accuracy | 0.9444 |
| answer_rate_on_answerable | 0.9333 |
| correct_abstention_rate | 1.0 |
| false_answer_rate | 0.0 |
| unsupported_answer_rate | 0.0 |
| citation_precision | 0.8571 |
| citation_answer_hit_rate | 0.9286 |
| key_fact_recall | 0.9286 |
| faithfulness | 1.0 |
| verified_rate | 1.0 |
| historical_version_accuracy | 0.0 |
| conflict_detection_rate | None |
| forbidden_content_rate | 0.0 |
| latency_ms_mean | 45.5 |

### Answer-level failures

- **h05** (synonym) Are USB drives allowed on company laptops? — expected answer, answered=False, missing facts=['blocked'], status=abstained
- **h08** (historical) What was the hotel cap for international travel before the current travel policy? — expected answer, answered=True, missing facts=['220'], status=verified

## Retrieval failures (no answer-bearing passage in top 5)

- A_vector_only: h08
- B_bm25_only: h08
- C_hybrid_rrf: h08
- D_hybrid_rerank: h08
