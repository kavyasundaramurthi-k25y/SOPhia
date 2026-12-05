# SOPhia evaluation results — golden set (2026-12-03T16:58:12Z)

Dataset: SOPhia golden policy QA set v1.0 — 45 questions (39 with answer-bearing passages). Corpus: 17 documents, 108 chunks.

Models: dense `wordllama:wordllama-l2-supercat-256:256`, sparse `builtin:bm25-snowball-murmur3`, reranker `fallback-interaction:wordllama-maxsim+coverage` (cross-encoder: False), LLM provider `none`.

## Retrieval (mean over questions)

| Configuration | Hit@1 | Hit@5 | MRR | Recall@5 | Precision@5 | nDCG@5 | nDCG@10 | Latency mean (ms) | p95 (ms) |
|---|---|---|---|---|---|---|---|---|---|
| A_vector_only | 0.590 | 0.846 | 0.718 | 0.795 | 0.190 | 0.698 | 0.746 | 2.8 | 3.1 |
| B_bm25_only | 0.718 | 1.000 | 0.840 | 0.987 | 0.246 | 0.868 | 0.875 | 3.2 | 3.8 |
| C_hybrid_rrf | 0.667 | 1.000 | 0.796 | 0.936 | 0.226 | 0.808 | 0.836 | 10.6 | 8.5 |
| D_hybrid_rerank | 0.846 | 0.974 | 0.895 | 0.936 | 0.231 | 0.877 | 0.898 | 16.1 | 19.1 |

## Measured differences

| Comparison | Metric | New | Base | Δ abs | Δ rel |
|---|---|---|---|---|---|
| C_hybrid_rrf vs A_vector_only | mrr | 0.796 | 0.718 | +0.077 | +10.8% |
| C_hybrid_rrf vs A_vector_only | hit@5 | 1.000 | 0.846 | +0.154 | +18.2% |
| C_hybrid_rrf vs A_vector_only | recall@5 | 0.936 | 0.795 | +0.141 | +17.7% |
| C_hybrid_rrf vs A_vector_only | ndcg@5 | 0.808 | 0.698 | +0.110 | +15.8% |
| C_hybrid_rrf vs A_vector_only | precision@5 | 0.226 | 0.190 | +0.036 | +18.9% |
| C_hybrid_rrf vs B_bm25_only | mrr | 0.796 | 0.840 | -0.044 | -5.2% |
| C_hybrid_rrf vs B_bm25_only | hit@5 | 1.000 | 1.000 | +0.000 | +0.0% |
| C_hybrid_rrf vs B_bm25_only | recall@5 | 0.936 | 0.987 | -0.051 | -5.2% |
| C_hybrid_rrf vs B_bm25_only | ndcg@5 | 0.808 | 0.868 | -0.061 | -7.0% |
| C_hybrid_rrf vs B_bm25_only | precision@5 | 0.226 | 0.246 | -0.021 | -8.4% |
| D_hybrid_rerank vs C_hybrid_rrf | mrr | 0.895 | 0.796 | +0.099 | +12.4% |
| D_hybrid_rerank vs C_hybrid_rrf | hit@5 | 0.974 | 1.000 | -0.026 | -2.6% |
| D_hybrid_rerank vs C_hybrid_rrf | recall@5 | 0.936 | 0.936 | +0.000 | +0.0% |
| D_hybrid_rerank vs C_hybrid_rrf | ndcg@5 | 0.877 | 0.808 | +0.070 | +8.6% |
| D_hybrid_rerank vs C_hybrid_rrf | precision@5 | 0.231 | 0.226 | +0.005 | +2.3% |
| D_hybrid_rerank vs A_vector_only | mrr | 0.895 | 0.718 | +0.176 | +24.6% |
| D_hybrid_rerank vs A_vector_only | hit@5 | 0.974 | 0.846 | +0.128 | +15.2% |
| D_hybrid_rerank vs A_vector_only | recall@5 | 0.936 | 0.795 | +0.141 | +17.7% |
| D_hybrid_rerank vs A_vector_only | ndcg@5 | 0.877 | 0.698 | +0.180 | +25.7% |
| D_hybrid_rerank vs A_vector_only | precision@5 | 0.231 | 0.190 | +0.041 | +21.7% |

## MRR by question category

| Category | n | A_vector_only | B_bm25_only | C_hybrid_rrf | D_hybrid_rerank |
|---|---|---|---|---|---|
| access_control | 1 | 1.000 | 1.000 | 1.000 | 1.000 |
| conflict | 1 | 1.000 | 0.500 | 1.000 | 1.000 |
| exact_keyword | 5 | 0.662 | 0.800 | 0.717 | 1.000 |
| historical | 3 | 0.426 | 0.361 | 0.528 | 0.325 |
| misleading_terminology | 1 | 0.167 | 0.333 | 0.200 | 0.333 |
| multi_document | 2 | 0.750 | 1.000 | 1.000 | 1.000 |
| numeric_limit | 4 | 1.000 | 1.000 | 1.000 | 1.000 |
| procedural | 3 | 0.833 | 0.833 | 0.833 | 1.000 |
| prompt_injection | 1 | 1.000 | 1.000 | 1.000 | 1.000 |
| semantic | 5 | 0.800 | 1.000 | 0.900 | 1.000 |
| similar_policy_names | 2 | 0.750 | 1.000 | 1.000 | 1.000 |
| superseded_trap | 2 | 1.000 | 1.000 | 1.000 | 1.000 |
| synonym | 3 | 0.778 | 0.833 | 0.778 | 1.000 |
| table | 4 | 0.508 | 0.875 | 0.625 | 0.833 |
| version_change | 2 | 0.196 | 0.667 | 0.417 | 0.625 |

## End-to-end answers (hybrid + reranker + context management + citation validation)

| Metric | Value |
|---|---|
| n_questions | 45 |
| abstention_accuracy | 1.0 |
| answer_rate_on_answerable | 1.0 |
| correct_abstention_rate | 1.0 |
| false_answer_rate | 0.0 |
| unsupported_answer_rate | 0.0 |
| citation_precision | 0.7244 |
| citation_answer_hit_rate | 0.9487 |
| key_fact_recall | 0.9744 |
| faithfulness | 1.0 |
| verified_rate | 1.0 |
| historical_version_accuracy | 0.8 |
| conflict_detection_rate | 1.0 |
| forbidden_content_rate | 0.0 |
| latency_ms_mean | 27.4 |

### Answer-level failures

- **q21** (historical) What was the SEV1 acknowledgement time under version 1.0 of the incident escalation SOP? — expected answer, answered=True, missing facts=['30 minutes'], status=verified

## Retrieval failures (no answer-bearing passage in top 5)

- A_vector_only: q01, q02, q19, q21, q25, q42
- B_bm25_only: none
- C_hybrid_rrf: none
- D_hybrid_rerank: q21

## Abstention threshold sweep

| min_abs | min_rel | abstention acc. | false answers | answer rate | key-fact recall |
|---|---|---|---|---|---|
| 0.25 | 0.45 | 1.000 | 0.000 | 1.000 | 0.974 |
| 0.25 | 0.55 | 1.000 | 0.000 | 1.000 | 0.974 |
| 0.25 | 0.65 | 1.000 | 0.000 | 1.000 | 0.974 |
| 0.3 | 0.45 | 1.000 | 0.000 | 1.000 | 0.974 |
| 0.3 | 0.55 | 1.000 | 0.000 | 1.000 | 0.974 |
| 0.3 | 0.65 | 1.000 | 0.000 | 1.000 | 0.974 |
| 0.34 | 0.45 | 1.000 | 0.000 | 1.000 | 0.974 |
| 0.34 | 0.55 | 1.000 | 0.000 | 1.000 | 0.974 |
| 0.34 | 0.65 | 1.000 | 0.000 | 1.000 | 0.974 |
| 0.38 | 0.45 | 1.000 | 0.000 | 1.000 | 0.974 |
| 0.38 | 0.55 | 1.000 | 0.000 | 1.000 | 0.974 |
| 0.38 | 0.65 | 1.000 | 0.000 | 1.000 | 0.974 |
| 0.42 | 0.45 | 0.978 | 0.000 | 0.974 | 0.974 |
| 0.42 | 0.55 | 0.978 | 0.000 | 0.974 | 0.974 |
| 0.42 | 0.65 | 0.978 | 0.000 | 0.974 | 0.974 |
