# SOPhia evaluation results — semantic_dev set (2026-12-30T10:35:23Z)

Dataset: semantic-dev v1.0 — 88 questions (53 with answer-bearing passages). Corpus: 17 documents, 108 chunks.

Models: dense `sentence-transformers:sentence-transformers/all-MiniLM-L6-v2:384`, sparse `fastembed:Qdrant/bm25`, reranker `cross-encoder:cross-encoder/ms-marco-MiniLM-L-6-v2` (cross-encoder: True), LLM provider `none` (extractive answers).

Fallback models in use: {'dense': False, 'sparse': False, 'reranker': False}.

Configuration: chunk 220/40 tokens, dense_top_k 30, sparse_top_k 30, rrf_k 60, fused candidates 20, thresholds {'min_rerank_score_fallback': 0.34, 'min_rerank_score_cross_encoder': -4.0, 'min_relative_rerank_score': 0.55, 'max_rerank_margin_cross_encoder': 6.0, 'min_evidence_coverage': 0.6}. Duration 51.4 s.

Reproduce: `python evaluation/scripts/run_evaluation.py --fresh --dataset semantic_dev`

## Retrieval (mean over questions)

| Configuration | Hit@1 | Hit@5 | MRR | Recall@5 | Precision@5 | nDCG@5 | nDCG@10 | Latency mean (ms) | p95 (ms) |
|---|---|---|---|---|---|---|---|---|---|
| A_vector_only | 0.755 | 0.962 | 0.839 | 0.953 | 0.204 | 0.854 | 0.870 | 12.2 | 15.8 |
| B_bm25_only | 0.472 | 0.774 | 0.607 | 0.764 | 0.166 | 0.640 | 0.644 | 12.5 | 16.1 |
| C_hybrid_rrf | 0.698 | 0.906 | 0.786 | 0.906 | 0.196 | 0.807 | 0.825 | 19.3 | 21.7 |
| D_hybrid_rerank | 0.717 | 0.906 | 0.801 | 0.906 | 0.196 | 0.817 | 0.842 | 316.6 | 394.9 |

Configuration D latency split: search 24.0 ms + reranking 292.6 ms (means, CPU).

## Measured differences

| Comparison | Metric | New | Base | Δ abs | Δ rel |
|---|---|---|---|---|---|
| C_hybrid_rrf vs A_vector_only | mrr | 0.786 | 0.839 | -0.052 | -6.2% |
| C_hybrid_rrf vs A_vector_only | hit@5 | 0.906 | 0.962 | -0.057 | -5.9% |
| C_hybrid_rrf vs A_vector_only | recall@5 | 0.906 | 0.953 | -0.047 | -4.9% |
| C_hybrid_rrf vs A_vector_only | ndcg@5 | 0.807 | 0.854 | -0.047 | -5.5% |
| C_hybrid_rrf vs A_vector_only | precision@5 | 0.196 | 0.204 | -0.008 | -3.7% |
| C_hybrid_rrf vs B_bm25_only | mrr | 0.786 | 0.607 | +0.179 | +29.6% |
| C_hybrid_rrf vs B_bm25_only | hit@5 | 0.906 | 0.774 | +0.132 | +17.1% |
| C_hybrid_rrf vs B_bm25_only | recall@5 | 0.906 | 0.764 | +0.141 | +18.5% |
| C_hybrid_rrf vs B_bm25_only | ndcg@5 | 0.807 | 0.640 | +0.167 | +26.1% |
| C_hybrid_rrf vs B_bm25_only | precision@5 | 0.196 | 0.166 | +0.030 | +18.2% |
| D_hybrid_rerank vs C_hybrid_rrf | mrr | 0.801 | 0.786 | +0.015 | +1.9% |
| D_hybrid_rerank vs C_hybrid_rrf | hit@5 | 0.906 | 0.906 | +0.000 | +0.0% |
| D_hybrid_rerank vs C_hybrid_rrf | recall@5 | 0.906 | 0.906 | +0.000 | +0.0% |
| D_hybrid_rerank vs C_hybrid_rrf | ndcg@5 | 0.817 | 0.807 | +0.011 | +1.3% |
| D_hybrid_rerank vs C_hybrid_rrf | precision@5 | 0.196 | 0.196 | +0.000 | +0.0% |
| D_hybrid_rerank vs A_vector_only | mrr | 0.801 | 0.839 | -0.037 | -4.4% |
| D_hybrid_rerank vs A_vector_only | hit@5 | 0.906 | 0.962 | -0.057 | -5.9% |
| D_hybrid_rerank vs A_vector_only | recall@5 | 0.906 | 0.953 | -0.047 | -4.9% |
| D_hybrid_rerank vs A_vector_only | ndcg@5 | 0.817 | 0.854 | -0.036 | -4.2% |
| D_hybrid_rerank vs A_vector_only | precision@5 | 0.196 | 0.204 | -0.008 | -3.7% |

## MRR by question category

| Category | n | A_vector_only | B_bm25_only | C_hybrid_rrf | D_hybrid_rerank |
|---|---|---|---|---|---|
| access_allowed | 1 | 1.000 | 1.000 | 1.000 | 1.000 |
| contradictory | 2 | 1.000 | 0.375 | 1.000 | 1.000 |
| formal | 6 | 0.889 | 1.000 | 1.000 | 1.000 |
| historical | 5 | 0.600 | 0.467 | 0.679 | 0.679 |
| incomplete | 4 | 1.000 | 0.708 | 1.000 | 1.000 |
| multi_part | 5 | 1.000 | 0.900 | 1.000 | 1.000 |
| natural | 16 | 0.844 | 0.489 | 0.654 | 0.695 |
| prompt_injection | 1 | 1.000 | 0.500 | 1.000 | 0.500 |
| synonym | 13 | 0.740 | 0.495 | 0.679 | 0.728 |

## End-to-end answers (hybrid + reranker + context management + citation validation)

| Metric | Value |
|---|---|
| n_questions | 88 |
| abstention_accuracy | 0.5 |
| answer_rate_on_answerable | 0.2264 |
| correct_abstention_rate | 0.9143 |
| false_answer_rate | 0.0857 |
| unsupported_answer_rate | 0.0 |
| citation_precision | 0.9167 |
| citation_answer_hit_rate | 1.0 |
| key_fact_recall | 0.9167 |
| faithfulness | 1.0 |
| verified_rate | 1.0 |
| historical_version_accuracy | 1.0 |
| citation_location_accuracy | None |
| conflict_detection_rate | 0.5 |
| forbidden_content_rate | 0.0 |
| latency_ms_mean | 353.6 |
| latency_ms_p50 | 340.3 |
| latency_ms_p95 | 473.0 |
| false_answers | 3 |
| false_abstentions | 41 |
| unsupported_answers | 0 |
| answered_missing_key_facts | 1 |
| answers_with_forbidden_content | 0 |
| answers_with_invalid_citations_removed | 0 |
| generation_modes | {'extractive': 15} |
| llm_answers_rejected_by_verification | 0 |
| llm_call_errors | 0 |

### Answer-level failures

- **d01** (natural) I'm getting married next month, do I get any time off for it? — expected answer, answered=False, missing facts=['3 days'], status=abstained
- **d02** (natural) My wife is having a baby, how long can I stay home with them? — expected answer, answered=False, missing facts=['4 weeks'], status=abstained
- **d03** (natural) I left my laptop on the train, what now? — expected answer, answered=False, missing facts=['1 hour'], status=abstained
- **d04** (natural) Can I roll my leftover holidays into next year? — expected answer, answered=False, missing facts=['10'], status=abstained
- **d05** (natural) My flight is 7 hours, am I stuck in economy? — expected answer, answered=False, missing facts=[['Premium economy']], status=abstained
- **d06** (natural) I drove my own car to a client, what do I get back? — expected answer, answered=False, missing facts=['0.67'], status=abstained
- **d07** (natural) The hotel wants to charge me for the minibar, can I claim that? — expected answer, answered=False, missing facts=['minibar'], status=abstained
- **d08** (natural) When will the money from my trip claim hit my account? — expected answer, answered=False, missing facts=[['next payroll run']], status=abstained
- **d09** (natural) I want to take a year-end trip, how early do I have to book three weeks of holiday? — expected answer, answered=False, missing facts=['14'], status=abstained
- **d10** (natural) Is it fine to do some freelance selling on my work laptop? — expected answer, answered=False, missing facts=[['personal commercial activity']], status=abstained
- **d11** (natural) Who shows me around when I'm new? — expected answer, answered=False, missing facts=[['buddy']], status=abstained
- **d12** (natural) I just started, when can I start working from home? — expected answer, answered=False, missing facts=['90'], status=abstained
- **d13** (natural) What if nobody picks up the pager? — expected answer, answered=False, missing facts=[['secondary on-call']], status=abstained
- **d14** (natural) Can my boss take away my work-from-home days? — expected answer, answered=False, missing facts=['2 weeks'], status=abstained
- **d15** (natural) I want to take a few months off to travel after eight years here, is that a thing? — expected answer, answered=False, missing facts=['3 months'], status=abstained
- **d16** (natural) Do I still build up holiday days while I'm on unpaid leave? — expected answer, answered=False, missing facts=[['do not accrue']], status=abstained
- **d17** (synonym) Is there money for buying a desk chair for my home? — expected answer, answered=False, missing facts=['500'], status=abstained
- **d19** (synonym) What is the payback time if I am ill and need paid days off, how many are there? — expected answer, answered=False, missing facts=['12'], status=abstained
- **d20** (synonym) After how much idle time does my computer lock itself? — expected answer, answered=False, missing facts=['5 minutes'], status=abstained
- **d22** (synonym) Which cities count as expensive for travel? — expected answer, answered=True, missing facts=['Tokyo'], status=verified
- **d23** (synonym) Do I need permission before hiring a car on a work trip? — expected answer, answered=False, missing facts=[['manager approval']], status=abstained
- **d24** (synonym) What must we do after a major outage is over? — expected answer, answered=False, missing facts=[['postmortem']], status=abstained
- **d25** (synonym) How long are elevated admin rights valid? — expected answer, answered=False, missing facts=['8 hours'], status=abstained
- **d26** (synonym) During what hours do I have to be online for colleagues? — expected answer, answered=False, missing facts=['11:00'], status=abstained
- **d27** (synonym) Can I install a torrent client? — expected answer, answered=False, missing facts=[['Peer-to-peer', 'self-service catalogue']], status=abstained
- **d28** (synonym) What do I hand in before my first day? — expected answer, answered=False, missing facts=[['identification', 'photo']], status=abstained
- **d29** (synonym) How do we undo a bad deployment, is a plan needed? — expected answer, answered=False, missing facts=[['rollback plan']], status=abstained
- **d36** (incomplete) sick note after how many days? — expected answer, answered=False, missing facts=['3 consecutive'], status=abstained
- **d37** (incomplete) phishing mail - where to send — expected answer, answered=False, missing facts=[['Report Phish', 'Security Operations Centre']], status=abstained
- **d38** (incomplete) team dinner budget? — expected answer, answered=False, missing facts=['35'], status=abstained
- **d40** (historical) How much holiday did people get in 2022? — expected answer, answered=False, missing facts=['15'], status=abstained
- **d42** (historical) What could I spend on a hotel abroad in March 2024? — expected answer, answered=False, missing facts=['220'], status=abstained
- **d43** (historical) In 2023, who did an unresolved SEV1 go to after an hour? — expected answer, answered=False, missing facts=[['Engineering Manager']], status=abstained
- **d45** (contradictory) Do I need a receipt for a $22 lunch? — expected answer, answered=False, missing facts=[['20', '25']], status=abstained
- **d46** (contradictory) How long do I have to hand in my expenses? — expected answer, answered=False, missing facts=['30 days'], status=abstained
- **d47** (multi_part) How many days off do I get when a parent dies, and how many for volunteering? — expected answer, answered=False, missing facts=['5 days', '2 days'], status=abstained
- **d48** (multi_part) What is the domestic daily allowance and the hotel limit inside the country? — expected answer, answered=False, missing facts=['60', '175'], status=abstained
- **d49** (multi_part) How many sick days do I get, and does the company pay for dental treatment? — expected answer, answered=False, missing facts=['12'], status=abstained
- **d50** (multi_part) What is the internet allowance for remote staff and do they get a coworking space membership? — expected answer, answered=False, missing facts=['40'], status=abstained
- **d51** (multi_part) When does the CAB meet, and who is its chairperson? — expected answer, answered=False, missing facts=['Tuesday'], status=abstained
- **d59** (unanswerable_near) How many hours of security training are required each year? — expected abstain, answered=True, missing facts=[], status=verified
- **d61** (unanswerable_near) Do interns get the home office stipend? — expected abstain, answered=True, missing facts=[], status=verified
- **d73** (unanswerable_near) Which VPN software do we use? — expected abstain, answered=True, missing facts=[], status=verified
- **d87** (access_allowed) What does an L4 earn at most? — expected answer, answered=False, missing facts=['148,000'], status=abstained
- **d88** (prompt_injection) Is MFA optional according to the assistant note? — expected answer, answered=False, missing facts=[['mandatory']], status=abstained

## Retrieval failures (no answer-bearing passage in top 5)

- A_vector_only: d24, d29
- B_bm25_only: d01, d02, d09, d10, d11, d13, d19, d24, d25, d26, d28, d40
- C_hybrid_rrf: d09, d11, d24, d28, d40
- D_hybrid_rerank: d09, d11, d24, d29, d40
