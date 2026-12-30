# SOPhia evaluation results — golden set (2026-12-30T10:21:50Z)

Dataset: SOPhia golden policy QA set v1.0 — 45 questions (39 with answer-bearing passages). Corpus: 17 documents, 108 chunks.

Models: dense `sentence-transformers:sentence-transformers/all-MiniLM-L6-v2:384`, sparse `fastembed:Qdrant/bm25`, reranker `cross-encoder:cross-encoder/ms-marco-MiniLM-L-6-v2` (cross-encoder: True), LLM provider `none` (extractive answers).

Evidence check: `evidence-model:Alibaba-NLP/gte-reranker-modernbert-base`.

Fallback models in use: {'dense': False, 'sparse': False, 'reranker': False}.

Configuration: chunk 220/40 tokens, dense_top_k 30, sparse_top_k 30, rrf_k 60, fused candidates 20, thresholds {'min_rerank_score_fallback': 0.34, 'min_rerank_score_cross_encoder': -4.0, 'min_relative_rerank_score': 0.55, 'max_rerank_margin_cross_encoder': 6.0, 'min_evidence_coverage': 0.6, 'min_evidence_score': 1.77}. Duration 139.9 s.

Reproduce: `python evaluation/scripts/run_evaluation.py --fresh`

## Retrieval (mean over questions)

| Configuration | Hit@1 | Hit@5 | MRR | Recall@5 | Precision@5 | nDCG@5 | nDCG@10 | Latency mean (ms) | p95 (ms) |
|---|---|---|---|---|---|---|---|---|---|
| A_vector_only | 0.795 | 0.974 | 0.870 | 0.936 | 0.226 | 0.865 | 0.886 | 31.5 | 39.3 |
| B_bm25_only | 0.769 | 1.000 | 0.868 | 0.987 | 0.246 | 0.887 | 0.894 | 32.0 | 40.8 |
| C_hybrid_rrf | 0.795 | 1.000 | 0.882 | 0.974 | 0.241 | 0.892 | 0.903 | 48.9 | 58.1 |
| D_hybrid_rerank | 0.949 | 1.000 | 0.970 | 0.987 | 0.246 | 0.948 | 0.958 | 655.4 | 791.2 |

Configuration D latency split: search 46.6 ms + reranking 608.8 ms (means, CPU).

## Measured differences

| Comparison | Metric | New | Base | Δ abs | Δ rel |
|---|---|---|---|---|---|
| C_hybrid_rrf vs A_vector_only | mrr | 0.882 | 0.870 | +0.013 | +1.5% |
| C_hybrid_rrf vs A_vector_only | hit@5 | 1.000 | 0.974 | +0.026 | +2.6% |
| C_hybrid_rrf vs A_vector_only | recall@5 | 0.974 | 0.936 | +0.038 | +4.1% |
| C_hybrid_rrf vs A_vector_only | ndcg@5 | 0.892 | 0.865 | +0.027 | +3.2% |
| C_hybrid_rrf vs A_vector_only | precision@5 | 0.241 | 0.226 | +0.015 | +6.8% |
| C_hybrid_rrf vs B_bm25_only | mrr | 0.882 | 0.868 | +0.015 | +1.7% |
| C_hybrid_rrf vs B_bm25_only | hit@5 | 1.000 | 1.000 | +0.000 | +0.0% |
| C_hybrid_rrf vs B_bm25_only | recall@5 | 0.974 | 0.987 | -0.013 | -1.3% |
| C_hybrid_rrf vs B_bm25_only | ndcg@5 | 0.892 | 0.887 | +0.005 | +0.6% |
| C_hybrid_rrf vs B_bm25_only | precision@5 | 0.241 | 0.246 | -0.005 | -2.1% |
| D_hybrid_rerank vs C_hybrid_rrf | mrr | 0.970 | 0.882 | +0.088 | +9.9% |
| D_hybrid_rerank vs C_hybrid_rrf | hit@5 | 1.000 | 1.000 | +0.000 | +0.0% |
| D_hybrid_rerank vs C_hybrid_rrf | recall@5 | 0.987 | 0.974 | +0.013 | +1.3% |
| D_hybrid_rerank vs C_hybrid_rrf | ndcg@5 | 0.948 | 0.892 | +0.056 | +6.2% |
| D_hybrid_rerank vs C_hybrid_rrf | precision@5 | 0.246 | 0.241 | +0.005 | +2.2% |
| D_hybrid_rerank vs A_vector_only | mrr | 0.970 | 0.870 | +0.100 | +11.5% |
| D_hybrid_rerank vs A_vector_only | hit@5 | 1.000 | 0.974 | +0.026 | +2.6% |
| D_hybrid_rerank vs A_vector_only | recall@5 | 0.987 | 0.936 | +0.051 | +5.5% |
| D_hybrid_rerank vs A_vector_only | ndcg@5 | 0.948 | 0.865 | +0.083 | +9.6% |
| D_hybrid_rerank vs A_vector_only | precision@5 | 0.246 | 0.226 | +0.021 | +9.1% |

## MRR by question category

| Category | n | A_vector_only | B_bm25_only | C_hybrid_rrf | D_hybrid_rerank |
|---|---|---|---|---|---|
| access_control | 1 | 1.000 | 1.000 | 1.000 | 1.000 |
| conflict | 1 | 1.000 | 0.500 | 1.000 | 1.000 |
| exact_keyword | 5 | 0.867 | 1.000 | 0.900 | 1.000 |
| historical | 3 | 0.611 | 0.389 | 0.611 | 0.778 |
| misleading_terminology | 1 | 1.000 | 0.333 | 1.000 | 1.000 |
| multi_document | 2 | 0.750 | 1.000 | 1.000 | 1.000 |
| numeric_limit | 4 | 1.000 | 1.000 | 1.000 | 1.000 |
| procedural | 3 | 0.750 | 0.833 | 0.833 | 1.000 |
| prompt_injection | 1 | 1.000 | 1.000 | 1.000 | 1.000 |
| semantic | 5 | 1.000 | 1.000 | 1.000 | 1.000 |
| similar_policy_names | 2 | 1.000 | 1.000 | 1.000 | 1.000 |
| superseded_trap | 2 | 1.000 | 1.000 | 1.000 | 1.000 |
| synonym | 3 | 1.000 | 0.833 | 0.833 | 1.000 |
| table | 4 | 0.708 | 0.875 | 0.708 | 0.875 |
| version_change | 2 | 0.583 | 0.667 | 0.625 | 1.000 |

## End-to-end answers (hybrid + reranker + context management + citation validation)

| Metric | Value |
|---|---|
| n_questions | 45 |
| abstention_accuracy | 1.0 |
| answer_rate_on_answerable | 1.0 |
| correct_abstention_rate | 1.0 |
| false_answer_rate | 0.0 |
| unsupported_answer_rate | 0.0 |
| citation_precision | 0.8996 |
| citation_answer_hit_rate | 1.0 |
| key_fact_recall | 1.0 |
| faithfulness | 1.0 |
| verified_rate | 1.0 |
| historical_version_accuracy | 1.0 |
| citation_location_accuracy | 1.0 |
| conflict_detection_rate | 1.0 |
| forbidden_content_rate | 0.0 |
| latency_ms_mean | 2389.8 |
| latency_ms_p50 | 2221.9 |
| latency_ms_p95 | 3463.9 |
| false_refusal_rate | 0.0 |
| evidence_sufficiency_accuracy | 1.0 |
| answerability_class_accuracy | None |
| correct_and_complete_answers | 39 |
| false_answers | 0 |
| false_abstentions | 0 |
| unsupported_answers | 0 |
| answered_missing_key_facts | 0 |
| answers_with_forbidden_content | 0 |
| answers_with_invalid_citations_removed | 0 |
| generation_modes | {'extractive': 39} |
| llm_answers_rejected_by_verification | 0 |
| llm_call_errors | 0 |

## Retrieval failures (no answer-bearing passage in top 5)

- A_vector_only: q25
- B_bm25_only: none
- C_hybrid_rrf: none
- D_hybrid_rerank: none
