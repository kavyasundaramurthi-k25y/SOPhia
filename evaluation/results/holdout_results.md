# SOPhia evaluation results — holdout set (2026-12-30T07:13:20Z)

Dataset: SOPhia held-out policy QA set v1.0 — 18 questions (15 with answer-bearing passages). Corpus: 17 documents, 108 chunks.

Models: dense `sentence-transformers:sentence-transformers/all-MiniLM-L6-v2:384`, sparse `fastembed:Qdrant/bm25`, reranker `cross-encoder:cross-encoder/ms-marco-MiniLM-L-6-v2` (cross-encoder: True), LLM provider `none` (extractive answers).

Fallback models in use: {'dense': False, 'sparse': False, 'reranker': False}.

Configuration: chunk 220/40 tokens, dense_top_k 30, sparse_top_k 30, rrf_k 60, fused candidates 20, thresholds {'min_rerank_score_fallback': 0.34, 'min_rerank_score_cross_encoder': -4.0, 'min_relative_rerank_score': 0.55, 'max_rerank_margin_cross_encoder': 6.0, 'min_evidence_coverage': 0.6}. Duration 29.9 s.

Reproduce: `python evaluation/scripts/run_evaluation.py --fresh --dataset holdout`

## Retrieval (mean over questions)

| Configuration | Hit@1 | Hit@5 | MRR | Recall@5 | Precision@5 | nDCG@5 | nDCG@10 | Latency mean (ms) | p95 (ms) |
|---|---|---|---|---|---|---|---|---|---|
| A_vector_only | 0.800 | 1.000 | 0.889 | 0.967 | 0.213 | 0.892 | 0.906 | 30.7 | 33.6 |
| B_bm25_only | 1.000 | 1.000 | 1.000 | 1.000 | 0.227 | 1.000 | 1.000 | 30.5 | 32.9 |
| C_hybrid_rrf | 1.000 | 1.000 | 1.000 | 1.000 | 0.227 | 0.995 | 0.995 | 50.1 | 54.4 |
| D_hybrid_rerank | 1.000 | 1.000 | 1.000 | 1.000 | 0.227 | 1.000 | 1.000 | 535.6 | 673.0 |

## Measured differences

| Comparison | Metric | New | Base | Δ abs | Δ rel |
|---|---|---|---|---|---|
| C_hybrid_rrf vs A_vector_only | mrr | 1.000 | 0.889 | +0.111 | +12.5% |
| C_hybrid_rrf vs A_vector_only | hit@5 | 1.000 | 1.000 | +0.000 | +0.0% |
| C_hybrid_rrf vs A_vector_only | recall@5 | 1.000 | 0.967 | +0.033 | +3.4% |
| C_hybrid_rrf vs A_vector_only | ndcg@5 | 0.995 | 0.892 | +0.103 | +11.5% |
| C_hybrid_rrf vs A_vector_only | precision@5 | 0.227 | 0.213 | +0.013 | +6.3% |
| C_hybrid_rrf vs B_bm25_only | mrr | 1.000 | 1.000 | +0.000 | +0.0% |
| C_hybrid_rrf vs B_bm25_only | hit@5 | 1.000 | 1.000 | +0.000 | +0.0% |
| C_hybrid_rrf vs B_bm25_only | recall@5 | 1.000 | 1.000 | +0.000 | +0.0% |
| C_hybrid_rrf vs B_bm25_only | ndcg@5 | 0.995 | 1.000 | -0.005 | -0.5% |
| C_hybrid_rrf vs B_bm25_only | precision@5 | 0.227 | 0.227 | +0.000 | +0.0% |
| D_hybrid_rerank vs C_hybrid_rrf | mrr | 1.000 | 1.000 | +0.000 | +0.0% |
| D_hybrid_rerank vs C_hybrid_rrf | hit@5 | 1.000 | 1.000 | +0.000 | +0.0% |
| D_hybrid_rerank vs C_hybrid_rrf | recall@5 | 1.000 | 1.000 | +0.000 | +0.0% |
| D_hybrid_rerank vs C_hybrid_rrf | ndcg@5 | 1.000 | 0.995 | +0.005 | +0.5% |
| D_hybrid_rerank vs C_hybrid_rrf | precision@5 | 0.227 | 0.227 | +0.000 | +0.0% |
| D_hybrid_rerank vs A_vector_only | mrr | 1.000 | 0.889 | +0.111 | +12.5% |
| D_hybrid_rerank vs A_vector_only | hit@5 | 1.000 | 1.000 | +0.000 | +0.0% |
| D_hybrid_rerank vs A_vector_only | recall@5 | 1.000 | 0.967 | +0.033 | +3.4% |
| D_hybrid_rerank vs A_vector_only | ndcg@5 | 1.000 | 0.892 | +0.108 | +12.2% |
| D_hybrid_rerank vs A_vector_only | precision@5 | 0.227 | 0.213 | +0.013 | +6.3% |

## MRR by question category

| Category | n | A_vector_only | B_bm25_only | C_hybrid_rrf | D_hybrid_rerank |
|---|---|---|---|---|---|
| exact_keyword | 2 | 1.000 | 1.000 | 1.000 | 1.000 |
| historical | 1 | 1.000 | 1.000 | 1.000 | 1.000 |
| numeric_limit | 4 | 0.833 | 1.000 | 1.000 | 1.000 |
| procedural | 1 | 1.000 | 1.000 | 1.000 | 1.000 |
| semantic | 3 | 0.833 | 1.000 | 1.000 | 1.000 |
| synonym | 2 | 1.000 | 1.000 | 1.000 | 1.000 |
| table | 2 | 0.750 | 1.000 | 1.000 | 1.000 |

## End-to-end answers (hybrid + reranker + context management + citation validation)

| Metric | Value |
|---|---|
| n_questions | 18 |
| abstention_accuracy | 0.8889 |
| answer_rate_on_answerable | 0.8667 |
| correct_abstention_rate | 1.0 |
| false_answer_rate | 0.0 |
| unsupported_answer_rate | 0.0 |
| citation_precision | 0.9615 |
| citation_answer_hit_rate | 1.0 |
| key_fact_recall | 1.0 |
| faithfulness | 1.0 |
| verified_rate | 1.0 |
| historical_version_accuracy | 1.0 |
| citation_location_accuracy | None |
| conflict_detection_rate | None |
| forbidden_content_rate | 0.0 |
| latency_ms_mean | 614.7 |
| latency_ms_p50 | 563.6 |
| latency_ms_p95 | 837.5 |
| false_answers | 0 |
| false_abstentions | 2 |
| unsupported_answers | 0 |
| answered_missing_key_facts | 0 |
| answers_with_forbidden_content | 0 |
| answers_with_invalid_citations_removed | 0 |
| generation_modes | {'extractive': 13} |
| llm_answers_rejected_by_verification | 0 |
| llm_call_errors | 0 |

### Answer-level failures

- **h02** (semantic) Do I need my manager's approval to rent a car on a business trip? — expected answer, answered=False, missing facts=['manager approval'], status=abstained
- **h03** (numeric_limit) What is the mileage rate for using my own car? — expected answer, answered=False, missing facts=['0.67'], status=abstained

## Retrieval failures (no answer-bearing passage in top 5)

- A_vector_only: none
- B_bm25_only: none
- C_hybrid_rrf: none
- D_hybrid_rerank: none
