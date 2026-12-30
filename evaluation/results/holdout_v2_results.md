# SOPhia evaluation results — holdout_v2 set (2026-12-30T07:14:41Z)

Dataset: SOPhia held-out policy QA set v2 v2.0 — 27 questions (22 with answer-bearing passages). Corpus: 17 documents, 108 chunks.

Models: dense `sentence-transformers:sentence-transformers/all-MiniLM-L6-v2:384`, sparse `fastembed:Qdrant/bm25`, reranker `cross-encoder:cross-encoder/ms-marco-MiniLM-L-6-v2` (cross-encoder: True), LLM provider `none` (extractive answers).

Fallback models in use: {'dense': False, 'sparse': False, 'reranker': False}.

Configuration: chunk 220/40 tokens, dense_top_k 30, sparse_top_k 30, rrf_k 60, fused candidates 20, thresholds {'min_rerank_score_fallback': 0.34, 'min_rerank_score_cross_encoder': -4.0, 'min_relative_rerank_score': 0.55, 'max_rerank_margin_cross_encoder': 6.0, 'min_evidence_coverage': 0.6}. Duration 32.8 s.

Reproduce: `python evaluation/scripts/run_evaluation.py --fresh --dataset holdout_v2`

## Retrieval (mean over questions)

| Configuration | Hit@1 | Hit@5 | MRR | Recall@5 | Precision@5 | nDCG@5 | nDCG@10 | Latency mean (ms) | p95 (ms) |
|---|---|---|---|---|---|---|---|---|---|
| A_vector_only | 0.636 | 0.864 | 0.740 | 0.818 | 0.200 | 0.733 | 0.786 | 22.2 | 30.7 |
| B_bm25_only | 0.727 | 1.000 | 0.864 | 0.977 | 0.245 | 0.888 | 0.902 | 19.6 | 25.0 |
| C_hybrid_rrf | 0.773 | 1.000 | 0.860 | 0.932 | 0.227 | 0.863 | 0.892 | 32.9 | 44.5 |
| D_hybrid_rerank | 0.864 | 1.000 | 0.924 | 0.977 | 0.245 | 0.938 | 0.946 | 407.7 | 524.6 |

Configuration D latency split: search 33.0 ms + reranking 374.7 ms (means, CPU).

## Measured differences

| Comparison | Metric | New | Base | Δ abs | Δ rel |
|---|---|---|---|---|---|
| C_hybrid_rrf vs A_vector_only | mrr | 0.860 | 0.740 | +0.120 | +16.2% |
| C_hybrid_rrf vs A_vector_only | hit@5 | 1.000 | 0.864 | +0.136 | +15.8% |
| C_hybrid_rrf vs A_vector_only | recall@5 | 0.932 | 0.818 | +0.114 | +13.9% |
| C_hybrid_rrf vs A_vector_only | ndcg@5 | 0.863 | 0.733 | +0.129 | +17.6% |
| C_hybrid_rrf vs A_vector_only | precision@5 | 0.227 | 0.200 | +0.027 | +13.7% |
| C_hybrid_rrf vs B_bm25_only | mrr | 0.860 | 0.864 | -0.004 | -0.4% |
| C_hybrid_rrf vs B_bm25_only | hit@5 | 1.000 | 1.000 | +0.000 | +0.0% |
| C_hybrid_rrf vs B_bm25_only | recall@5 | 0.932 | 0.977 | -0.045 | -4.7% |
| C_hybrid_rrf vs B_bm25_only | ndcg@5 | 0.863 | 0.888 | -0.026 | -2.9% |
| C_hybrid_rrf vs B_bm25_only | precision@5 | 0.227 | 0.245 | -0.018 | -7.4% |
| D_hybrid_rerank vs C_hybrid_rrf | mrr | 0.924 | 0.860 | +0.064 | +7.5% |
| D_hybrid_rerank vs C_hybrid_rrf | hit@5 | 1.000 | 1.000 | +0.000 | +0.0% |
| D_hybrid_rerank vs C_hybrid_rrf | recall@5 | 0.977 | 0.932 | +0.045 | +4.9% |
| D_hybrid_rerank vs C_hybrid_rrf | ndcg@5 | 0.938 | 0.863 | +0.075 | +8.7% |
| D_hybrid_rerank vs C_hybrid_rrf | precision@5 | 0.245 | 0.227 | +0.018 | +8.0% |
| D_hybrid_rerank vs A_vector_only | mrr | 0.924 | 0.740 | +0.184 | +24.9% |
| D_hybrid_rerank vs A_vector_only | hit@5 | 1.000 | 0.864 | +0.136 | +15.8% |
| D_hybrid_rerank vs A_vector_only | recall@5 | 0.977 | 0.818 | +0.159 | +19.4% |
| D_hybrid_rerank vs A_vector_only | ndcg@5 | 0.938 | 0.733 | +0.204 | +27.8% |
| D_hybrid_rerank vs A_vector_only | precision@5 | 0.245 | 0.200 | +0.045 | +22.8% |

## MRR by question category

| Category | n | A_vector_only | B_bm25_only | C_hybrid_rrf | D_hybrid_rerank |
|---|---|---|---|---|---|
| citation | 3 | 0.778 | 1.000 | 1.000 | 1.000 |
| direct_factual | 2 | 1.000 | 1.000 | 1.000 | 1.000 |
| historical | 4 | 0.688 | 0.500 | 0.667 | 0.708 |
| multi_document | 1 | 1.000 | 1.000 | 1.000 | 1.000 |
| paraphrase | 2 | 0.312 | 0.750 | 0.750 | 1.000 |
| superseded_trap | 1 | 1.000 | 1.000 | 1.000 | 1.000 |
| table | 4 | 0.775 | 0.875 | 0.812 | 0.875 |
| terminology_variation | 4 | 0.619 | 1.000 | 0.875 | 1.000 |
| version_change | 1 | 1.000 | 1.000 | 1.000 | 1.000 |

## End-to-end answers (hybrid + reranker + context management + citation validation)

| Metric | Value |
|---|---|
| n_questions | 27 |
| abstention_accuracy | 0.5556 |
| answer_rate_on_answerable | 0.5 |
| correct_abstention_rate | 0.8 |
| false_answer_rate | 0.2 |
| unsupported_answer_rate | 0.0 |
| citation_precision | 0.9091 |
| citation_answer_hit_rate | 1.0 |
| key_fact_recall | 1.0 |
| faithfulness | 1.0 |
| verified_rate | 1.0 |
| historical_version_accuracy | 1.0 |
| citation_location_accuracy | 1.0 |
| conflict_detection_rate | None |
| forbidden_content_rate | 0.0 |
| latency_ms_mean | 490.8 |
| latency_ms_p50 | 476.8 |
| latency_ms_p95 | 662.7 |
| false_answers | 1 |
| false_abstentions | 11 |
| unsupported_answers | 0 |
| answered_missing_key_facts | 0 |
| answers_with_forbidden_content | 0 |
| answers_with_invalid_citations_removed | 0 |
| generation_modes | {'extractive': 12} |
| llm_answers_rejected_by_verification | 0 |
| llm_call_errors | 0 |

### Answer-level failures

- **n02** (direct_factual) How many days of marriage leave are provided? — expected answer, answered=False, missing facts=['3 days'], status=abstained
- **n05** (table) Who needs to sign off on a $5,000 software purchase? — expected answer, answered=False, missing facts=['Department head', 'Finance Business Partner'], status=abstained
- **n07** (paraphrase) Do I receive the full daily meal allowance on the day I depart and the day I return? — expected answer, answered=False, missing facts=['75%'], status=abstained
- **n08** (paraphrase) How quickly does my manager have to respond to my time-off request? — expected answer, answered=False, missing facts=['3 business days'], status=abstained
- **n09** (terminology_variation) Can I cash out unused vacation days at the end of the year? — expected answer, answered=False, missing facts=[['up to 5', '5 unused']], status=abstained
- **n10** (terminology_variation) Is there a monthly allowance for my cell phone? — expected answer, answered=False, missing facts=['$50'], status=abstained
- **n11** (terminology_variation) Do I get paid time off to volunteer? — expected answer, answered=False, missing facts=['2 days'], status=abstained
- **n14** (historical) Before the 2025 leave policy took effect, how much paid leave did a primary caregiver get? — expected answer, answered=False, missing facts=['16 weeks'], status=abstained
- **n17** (version_change) How did primary caregiver leave change in the current leave policy compared with the previous version? — expected answer, answered=False, missing facts=['26 weeks'], status=abstained
- **n19** (multi_document) If my company laptop is stolen while I work from home, how quickly must I report it, and who owns the laptop? — expected answer, answered=False, missing facts=['1 hour'], status=abstained
- **n21** (citation) Will the company pay for a parking ticket I get on a business trip? — expected answer, answered=False, missing facts=['parking fines'], status=abstained
- **n25** (insufficient_evidence) Which encryption algorithm is required for laptop full-disk encryption? — expected abstain, answered=True, missing facts=[], status=verified

## Retrieval failures (no answer-bearing passage in top 5)

- A_vector_only: n05, n07, n11
- B_bm25_only: none
- C_hybrid_rrf: none
- D_hybrid_rerank: none
