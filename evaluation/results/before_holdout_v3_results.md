# SOPhia evaluation results — holdout_v3 set (2026-12-30T10:36:13Z)

Dataset: SOPhia held-out policy QA set v3 v3.0 — 40 questions (28 with answer-bearing passages). Corpus: 17 documents, 108 chunks.

Models: dense `sentence-transformers:sentence-transformers/all-MiniLM-L6-v2:384`, sparse `fastembed:Qdrant/bm25`, reranker `cross-encoder:cross-encoder/ms-marco-MiniLM-L-6-v2` (cross-encoder: True), LLM provider `none` (extractive answers).

Fallback models in use: {'dense': False, 'sparse': False, 'reranker': False}.

Configuration: chunk 220/40 tokens, dense_top_k 30, sparse_top_k 30, rrf_k 60, fused candidates 20, thresholds {'min_rerank_score_fallback': 0.34, 'min_rerank_score_cross_encoder': -4.0, 'min_relative_rerank_score': 0.55, 'max_rerank_margin_cross_encoder': 6.0, 'min_evidence_coverage': 0.6}. Duration 26.5 s.

Reproduce: `python evaluation/scripts/run_evaluation.py --fresh --dataset holdout_v3`

## Retrieval (mean over questions)

| Configuration | Hit@1 | Hit@5 | MRR | Recall@5 | Precision@5 | nDCG@5 | nDCG@10 | Latency mean (ms) | p95 (ms) |
|---|---|---|---|---|---|---|---|---|---|
| A_vector_only | 0.821 | 0.964 | 0.889 | 0.893 | 0.207 | 0.847 | 0.866 | 12.3 | 15.3 |
| B_bm25_only | 0.536 | 0.857 | 0.666 | 0.804 | 0.186 | 0.672 | 0.711 | 12.9 | 17.2 |
| C_hybrid_rrf | 0.821 | 1.000 | 0.893 | 0.946 | 0.221 | 0.878 | 0.885 | 21.4 | 24.7 |
| D_hybrid_rerank | 0.786 | 1.000 | 0.866 | 0.964 | 0.229 | 0.879 | 0.887 | 341.8 | 408.4 |

Configuration D latency split: search 24.9 ms + reranking 317.0 ms (means, CPU).

## Measured differences

| Comparison | Metric | New | Base | Δ abs | Δ rel |
|---|---|---|---|---|---|
| C_hybrid_rrf vs A_vector_only | mrr | 0.893 | 0.889 | +0.004 | +0.4% |
| C_hybrid_rrf vs A_vector_only | hit@5 | 1.000 | 0.964 | +0.036 | +3.7% |
| C_hybrid_rrf vs A_vector_only | recall@5 | 0.946 | 0.893 | +0.053 | +6.0% |
| C_hybrid_rrf vs A_vector_only | ndcg@5 | 0.878 | 0.847 | +0.031 | +3.6% |
| C_hybrid_rrf vs A_vector_only | precision@5 | 0.221 | 0.207 | +0.014 | +6.9% |
| C_hybrid_rrf vs B_bm25_only | mrr | 0.893 | 0.666 | +0.227 | +34.1% |
| C_hybrid_rrf vs B_bm25_only | hit@5 | 1.000 | 0.857 | +0.143 | +16.7% |
| C_hybrid_rrf vs B_bm25_only | recall@5 | 0.946 | 0.804 | +0.143 | +17.8% |
| C_hybrid_rrf vs B_bm25_only | ndcg@5 | 0.878 | 0.672 | +0.206 | +30.6% |
| C_hybrid_rrf vs B_bm25_only | precision@5 | 0.221 | 0.186 | +0.036 | +19.2% |
| D_hybrid_rerank vs C_hybrid_rrf | mrr | 0.866 | 0.893 | -0.027 | -3.0% |
| D_hybrid_rerank vs C_hybrid_rrf | hit@5 | 1.000 | 1.000 | +0.000 | +0.0% |
| D_hybrid_rerank vs C_hybrid_rrf | recall@5 | 0.964 | 0.946 | +0.018 | +1.9% |
| D_hybrid_rerank vs C_hybrid_rrf | ndcg@5 | 0.879 | 0.878 | +0.001 | +0.2% |
| D_hybrid_rerank vs C_hybrid_rrf | precision@5 | 0.229 | 0.221 | +0.007 | +3.2% |
| D_hybrid_rerank vs A_vector_only | mrr | 0.866 | 0.889 | -0.023 | -2.6% |
| D_hybrid_rerank vs A_vector_only | hit@5 | 1.000 | 0.964 | +0.036 | +3.7% |
| D_hybrid_rerank vs A_vector_only | recall@5 | 0.964 | 0.893 | +0.071 | +8.0% |
| D_hybrid_rerank vs A_vector_only | ndcg@5 | 0.879 | 0.847 | +0.032 | +3.8% |
| D_hybrid_rerank vs A_vector_only | precision@5 | 0.229 | 0.207 | +0.021 | +10.4% |

## MRR by question category

| Category | n | A_vector_only | B_bm25_only | C_hybrid_rrf | D_hybrid_rerank |
|---|---|---|---|---|---|
| direct_factual | 8 | 0.938 | 0.854 | 1.000 | 0.917 |
| historical | 2 | 1.000 | 0.750 | 1.000 | 0.667 |
| paraphrase | 9 | 0.944 | 0.537 | 0.889 | 0.889 |
| procedural | 1 | 0.500 | 0.143 | 0.333 | 0.250 |
| table | 3 | 0.714 | 0.778 | 0.778 | 0.778 |
| terminology_variation | 4 | 1.000 | 0.625 | 1.000 | 1.000 |
| version_change | 1 | 0.250 | 0.500 | 0.333 | 1.000 |

## End-to-end answers (hybrid + reranker + context management + citation validation)

| Metric | Value |
|---|---|
| n_questions | 40 |
| abstention_accuracy | 0.55 |
| answer_rate_on_answerable | 0.3571 |
| correct_abstention_rate | 1.0 |
| false_answer_rate | 0.0 |
| unsupported_answer_rate | 0.0 |
| citation_precision | 0.9167 |
| citation_answer_hit_rate | 1.0 |
| key_fact_recall | 1.0 |
| faithfulness | 1.0 |
| verified_rate | 1.0 |
| historical_version_accuracy | 1.0 |
| citation_location_accuracy | None |
| conflict_detection_rate | None |
| forbidden_content_rate | 0.0 |
| latency_ms_mean | 364.4 |
| latency_ms_p50 | 335.6 |
| latency_ms_p95 | 483.9 |
| false_answers | 0 |
| false_abstentions | 18 |
| unsupported_answers | 0 |
| answered_missing_key_facts | 0 |
| answers_with_forbidden_content | 0 |
| answers_with_invalid_citations_removed | 0 |
| generation_modes | {'extractive': 10} |
| llm_answers_rejected_by_verification | 0 |
| llm_call_errors | 0 |

### Answer-level failures

- **p01** (paraphrase) How long do I get off if my father passes away? — expected answer, answered=False, missing facts=['5 days'], status=abstained
- **p02** (paraphrase) I've been here six years, how much vacation am I owed each year? — expected answer, answered=False, missing facts=['22 days'], status=abstained
- **p03** (paraphrase) When do I need a doctor's note? — expected answer, answered=False, missing facts=[['3 consecutive', 'more than 3']], status=abstained
- **p04** (terminology_variation) Can I fly business on a 12-hour flight? — expected answer, answered=False, missing facts=[['VP approval', '10 hours']], status=abstained
- **p05** (terminology_variation) Is it OK to have wine with dinner on expenses? — expected answer, answered=False, missing facts=['Alcohol'], status=abstained
- **p07** (paraphrase) Can I work from Spain for a month? — expected answer, answered=False, missing facts=['20 working days'], status=abstained
- **p10** (terminology_variation) Who do I tell if I clicked on a suspicious email link? — expected answer, answered=False, missing facts=[['Security Operations Centre', 'Report Phish']], status=abstained
- **p11** (paraphrase) Do I have to change my password every few months? — expected answer, answered=False, missing facts=[['not changed on a fixed schedule']], status=abstained
- **p13** (terminology_variation) May I install Spotify from its website on my work laptop? — expected answer, answered=False, missing facts=['self-service catalogue'], status=abstained
- **p15** (paraphrase) Can I break a big order into smaller ones to avoid extra sign-off? — expected answer, answered=False, missing facts=['prohibited'], status=abstained
- **p17** (paraphrase) What happens if I accidentally buy something personal on the company card? — expected answer, answered=False, missing facts=['15 days'], status=abstained
- **p18** (direct_factual) What yearly budget is there for books and courses? — expected answer, answered=False, missing facts=['$300'], status=abstained
- **p19** (direct_factual) When does a new hire's email account have to be ready? — expected answer, answered=False, missing facts=['24 hours'], status=abstained
- **p21** (direct_factual) For how long is temporary production access granted? — expected answer, answered=False, missing facts=['8 hours'], status=abstained
- **p22** (table) How fast must someone pick up a SEV2 page? — expected answer, answered=False, missing facts=['30 minutes'], status=abstained
- **p23** (procedural) A SEV1 has been going for over an hour with no fix, who gets pulled in next? — expected answer, answered=False, missing facts=['Director of Engineering'], status=abstained
- **p24** (paraphrase) Can we ship a routine release in the week after Christmas? — expected answer, answered=False, missing facts=[['last two weeks of December', 'change freeze']], status=abstained
- **p27** (historical) What was the domestic hotel limit on 1 June 2024? — expected answer, answered=False, missing facts=['150'], status=abstained

## Retrieval failures (no answer-bearing passage in top 5)

- A_vector_only: p22
- B_bm25_only: p01, p03, p23, p24
- C_hybrid_rrf: none
- D_hybrid_rerank: none
