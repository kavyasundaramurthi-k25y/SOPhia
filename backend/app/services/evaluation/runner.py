"""Evaluation runner shared by the CLI script and the /retrieval/evaluate API.

1. resolve passage-level labels to chunk IDs of the *current* index
2. run the four retrieval configurations on every labelled question:
      A dense (vector-only)   B sparse (BM25-only)
      C hybrid (Qdrant RRF)   D hybrid + reranker
3. run the full answer pipeline (configuration D + context management +
   generation + citation validation) for answer-level metrics
4. aggregate, compare and collect failure cases
"""

from __future__ import annotations

import json
import re
import time
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select

from app.core.config import REPO_ROOT, get_settings
from app.core.security import DEFAULT_USER, DEMO_USERS
from app.database.session import session_scope
from app.models.orm import Chunk, Document
from app.services.context.query_analysis import analyse
from app.services.evaluation.metrics import mean, percentile, retrieval_metrics
from app.services.retrieval.filters import SearchScope
from app.services.retrieval.hybrid import get_retriever

DATASET_PATH = REPO_ROOT / "evaluation" / "golden_dataset" / "golden_dataset.json"
HOLDOUT_PATH = REPO_ROOT / "evaluation" / "golden_dataset" / "holdout_dataset.json"
RESULTS_DIR = REPO_ROOT / "evaluation" / "results"
CONFIGS = {
    "A_vector_only": "dense",
    "B_bm25_only": "sparse",
    "C_hybrid_rrf": "hybrid",
    "D_hybrid_rerank": "hybrid_rerank",
}
KS = (1, 3, 5, 10)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower())


def load_dataset(path: Path = DATASET_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def resolve_labels(dataset: dict) -> tuple[dict[str, dict[str, int]], list[str]]:
    """Return ({question_id: {chunk_id: grade}}, problems)."""
    problems: list[str] = []
    out: dict[str, dict[str, int]] = {}
    with session_scope() as s:
        docs = {(d.policy_id, d.version): d.id for d in s.scalars(select(Document))}
        chunks_by_doc: dict[str, list[Chunk]] = {}
        for c in s.scalars(select(Chunk)):
            chunks_by_doc.setdefault(c.document_id, []).append(c)
        for q in dataset["questions"]:
            grades: dict[str, int] = {}
            for rel in q.get("relevant", []):
                doc_id = docs.get((rel["policy_id"], rel["version"]))
                if not doc_id:
                    problems.append(f"{q['id']}: document {rel['policy_id']} v{rel['version']} not indexed")
                    continue
                matched = [c for c in chunks_by_doc.get(doc_id, [])
                           if all(_norm(m) in _norm(c.text) for m in rel["must_contain"])]
                if not matched:
                    problems.append(f"{q['id']}: no chunk of {doc_id} contains {rel['must_contain']}")
                for c in matched:
                    grades[c.id] = max(grades.get(c.id, 0), rel["grade"])
            out[q["id"]] = grades
    return out, problems


def _user(q: dict):
    return DEMO_USERS[q.get("user", DEFAULT_USER)]


def run_retrieval(dataset: dict, labels: dict[str, dict[str, int]], configs: dict[str, str] | None = None,
                  depth: int = 20) -> dict:
    configs = configs or CONFIGS
    retriever = get_retriever()
    # warm-up so model loading is not counted as query latency
    retriever.search("warm up", mode="hybrid_rerank")
    results: dict = {}
    for name, mode in configs.items():
        per_query = []
        latencies = []
        stages: dict[str, list[float]] = {}
        for q in dataset["questions"]:
            grades = labels.get(q["id"], {})
            if not any(g >= 2 for g in grades.values()):
                continue
            scope = SearchScope(version_scope=analyse(q["query"]).version_scope)
            t0 = time.perf_counter()
            res = retriever.search(q["query"], user=_user(q), scope=scope, mode=mode,
                                   fused_limit=depth, rerank_top_n=depth, dense_k=max(depth, 30), sparse_k=max(depth, 30))
            latency = (time.perf_counter() - t0) * 1000
            latencies.append(latency)
            for stage, ms in res.timings_ms.items():
                stages.setdefault(stage, []).append(ms)
            ranked_hits = res.reranked if mode == "hybrid_rerank" else res.final
            ranked = [h.chunk_id for h in ranked_hits][:depth]
            m = retrieval_metrics(ranked, grades, KS)
            first_rel = next((i for i, c in enumerate(ranked, 1) if grades.get(c, 0) >= 2), None)
            per_query.append({
                "id": q["id"], "category": q["category"], "query": q["query"], "metrics": m, "latency_ms": round(latency, 2),
                "first_relevant_rank": first_rel, "top5": [
                    {"chunk_id": h.chunk_id, "grade": grades.get(h.chunk_id, 0), "section": h.payload.get("section"),
                     "policy_id": h.payload.get("policy_id"), "version": h.payload.get("version"),
                     "score": round(h.score, 4)} for h in ranked_hits[:5]
                ],
                "relevant": sorted(c for c, g in grades.items() if g >= 2),
            })
        agg = {k: round(mean([p["metrics"][k] for p in per_query]), 4) for k in per_query[0]["metrics"]} if per_query else {}
        agg["latency_ms_mean"] = round(mean(latencies), 2)
        agg["latency_ms_p50"] = round(percentile(latencies, 50), 2)
        agg["latency_ms_p95"] = round(percentile(latencies, 95), 2)
        # where the time goes: first-stage retrieval (encoding + search) vs. reranking
        rerank = mean(stages.get("rerank", [])) if stages.get("rerank") else 0.0
        agg["latency_ms_rerank_mean"] = round(rerank, 2)
        agg["latency_ms_retrieval_mean"] = round(mean(latencies) - rerank, 2)
        agg["n_questions"] = len(per_query)
        by_cat: dict[str, list] = {}
        for p in per_query:
            by_cat.setdefault(p["category"], []).append(p)
        results[name] = {
            "mode": mode, "aggregate": agg, "per_query": per_query,
            "by_category": {c: {"n": len(v), "mrr": round(mean([x["metrics"]["mrr"] for x in v]), 4),
                                "hit@5": round(mean([x["metrics"]["hit@5"] for x in v]), 4),
                                "ndcg@5": round(mean([x["metrics"]["ndcg@5"] for x in v]), 4)} for c, v in sorted(by_cat.items())},
            "failures": [p for p in per_query if p["metrics"]["hit@5"] == 0],
        }
    return results


def _num_norm(s: str) -> str:
    return re.sub(r"[,\s*]", "", s.lower())


def run_answers(dataset: dict, labels: dict[str, dict[str, int]]) -> dict:
    from app.services.generation.answerer import AskOptions, answer_question

    rows = []
    for q in dataset["questions"]:
        t0 = time.perf_counter()
        r = answer_question(q["query"], _user(q), AskOptions(persist=False, debug=True))
        latency = (time.perf_counter() - t0) * 1000
        grades = labels.get(q["id"], {})
        should_answer = q["expected_behavior"] == "answer"
        answered = not r["abstained"]
        answer_norm = _num_norm(r["answer"])
        facts = q.get("key_facts", [])
        # a key fact is a string, or a list of acceptable phrasings of the same fact
        fact_hits = [f for f in facts if any(_num_norm(alt) in answer_norm for alt in (f if isinstance(f, list) else [f]))]
        forbidden = [f for f in q.get("forbidden_facts", []) if _num_norm(f) in answer_norm]
        cites = r["citations"]
        correct_cites = [c for c in cites if grades.get(c["chunk_id"], 0) >= 1]
        cites_answer_passage = any(grades.get(c["chunk_id"], 0) >= 2 for c in cites)
        location_ok = None
        if (q.get("expected_section") or q.get("expected_page")) and answered and should_answer:
            location_ok = any(grades.get(c["chunk_id"], 0) >= 1
                              and (not q.get("expected_section") or str(c["section"]).startswith(q["expected_section"]))
                              and (not q.get("expected_page") or c["page"] == q["expected_page"]) for c in cites)
        version_ok = None
        if q.get("expected_version") and answered:
            version_ok = any(c["version"] == q["expected_version"] for c in cites if grades.get(c["chunk_id"], 0) >= 1)
        rows.append({
            "id": q["id"], "category": q["category"], "query": q["query"], "expected": q["expected_behavior"],
            "answered": answered, "status": r["status"], "abstain_reason": r["abstain_reason"],
            "abstention_correct": answered == should_answer,
            "key_fact_recall": (len(fact_hits) / len(facts)) if facts else None,
            "missing_facts": [f for f in facts if f not in fact_hits], "forbidden_facts_present": forbidden,
            "n_citations": len(cites), "citation_precision": (len(correct_cites) / len(cites)) if cites else None,
            "cites_answer_passage": cites_answer_passage if (answered and should_answer) else None,
            "faithfulness": r["faithfulness"], "verified": r["status"] == "verified",
            "conflict_detected": bool(r["conflicts"]), "expect_conflict": bool(q.get("expect_conflict")),
            "version_correct": version_ok, "citation_location_correct": location_ok,
            "latency_ms": round(latency, 1), "answer": r["answer"],
            "cited": [f"{c['policy_id']} v{c['version']} p{c['page']} {c['section']}" for c in cites],
            "invalid_citations_removed": sum(1 for i in r["validation_issues"] if i.startswith("Removed citations")),
            "coverage": r["retrieval"]["coverage"],
            "answerability": r["answerability"]["status"], "expected_answerability": (q.get("expected_answerability") or "").upper() or None,
            "evidence_score": r["answerability"]["score"],
            "top_rerank_score": max((x.get("rerank_score") for x in r["sources"] if x.get("rerank_score") is not None),
                                    default=None),
            "generation_mode": r["generation"]["mode"], "generation_ms": r["generation"]["latency_ms"],
            "llm_fallback_reason": r["generation"].get("fallback_reason"),
            "rejected_llm_answer": r["generation"].get("rejected_llm_answer"),
        })
    answerable = [x for x in rows if x["expected"] == "answer"]
    unanswerable = [x for x in rows if x["expected"] == "abstain"]
    answered_ok = [x for x in answerable if x["answered"]]
    cps = [x["citation_precision"] for x in rows if x["answered"] and x["citation_precision"] is not None and x["expected"] == "answer"]
    summary = {
        "n_questions": len(rows),
        "abstention_accuracy": round(mean([1.0 if x["abstention_correct"] else 0.0 for x in rows]), 4),
        "answer_rate_on_answerable": round(len(answered_ok) / max(1, len(answerable)), 4),
        "correct_abstention_rate": round(mean([0.0 if x["answered"] else 1.0 for x in unanswerable]), 4),
        "false_answer_rate": round(mean([1.0 if x["answered"] else 0.0 for x in unanswerable]), 4),
        "unsupported_answer_rate": round(mean([1.0 if x["status"] == "partially_verified" else 0.0
                                               for x in rows if x["answered"]]), 4),
        "citation_precision": round(mean(cps), 4),
        "citation_answer_hit_rate": round(mean([1.0 if x["cites_answer_passage"] else 0.0 for x in answered_ok]), 4),
        "key_fact_recall": round(mean([x["key_fact_recall"] for x in answered_ok if x["key_fact_recall"] is not None]), 4),
        "faithfulness": round(mean([x["faithfulness"] for x in rows if x["answered"]]), 4),
        "verified_rate": round(mean([1.0 if x["verified"] else 0.0 for x in answered_ok]), 4),
        "historical_version_accuracy": _opt_mean([1.0 if x["version_correct"] else 0.0 for x in rows
                                                   if x["version_correct"] is not None]),
        "citation_location_accuracy": _opt_mean([1.0 if x["citation_location_correct"] else 0.0 for x in rows
                                                  if x["citation_location_correct"] is not None]),
        "conflict_detection_rate": _opt_mean([1.0 if x["conflict_detected"] else 0.0 for x in rows if x["expect_conflict"]]),
        "forbidden_content_rate": round(mean([1.0 if x["forbidden_facts_present"] else 0.0 for x in rows]), 4),
        "latency_ms_mean": round(mean([x["latency_ms"] for x in rows]), 1),
        "latency_ms_p50": round(percentile([x["latency_ms"] for x in rows], 50), 1),
        "latency_ms_p95": round(percentile([x["latency_ms"] for x in rows], 95), 1),
        # the refusal decision on its own: was the evidence judged sufficient exactly when it is?
        "false_refusal_rate": round(1 - len(answered_ok) / max(1, len(answerable)), 4),
        "evidence_sufficiency_accuracy": round(mean([1.0 if x["abstention_correct"] else 0.0 for x in rows]), 4),
        "answerability_class_accuracy": _opt_mean([1.0 if x["answerability"] == x["expected_answerability"] else 0.0
                                                   for x in rows if x["expected_answerability"]]),
        "correct_and_complete_answers": sum(1 for x in answered_ok if x["cites_answer_passage"] and x["key_fact_recall"] in (None, 1.0)),
        # absolute counts (rates hide how few questions are involved)
        "false_answers": sum(1 for x in unanswerable if x["answered"]),
        "false_abstentions": sum(1 for x in answerable if not x["answered"]),
        "unsupported_answers": sum(1 for x in rows if x["answered"] and x["status"] == "partially_verified"),
        "answered_missing_key_facts": sum(1 for x in answered_ok if x["key_fact_recall"] is not None and x["key_fact_recall"] < 1),
        "answers_with_forbidden_content": sum(1 for x in rows if x["forbidden_facts_present"]),
        "answers_with_invalid_citations_removed": sum(1 for x in rows if x["invalid_citations_removed"]),
        "generation_modes": {m: sum(1 for x in rows if x["answered"] and x["generation_mode"] == m)
                             for m in sorted({x["generation_mode"] for x in rows if x["answered"]})},
        "llm_answers_rejected_by_verification": sum(1 for x in rows if (x["llm_fallback_reason"] or "").startswith("LLM answer failed")),
        "llm_call_errors": sum(1 for x in rows if x["llm_fallback_reason"] and not x["llm_fallback_reason"].startswith("LLM answer failed")),
    }
    return {"summary": summary, "per_query": rows,
            "failures": [x for x in rows if not x["abstention_correct"] or (x["key_fact_recall"] is not None and x["key_fact_recall"] < 1 and x["answered"])]}


def _opt_mean(values: list[float]) -> float | None:
    """Mean that is None (not 0) when no question exercises the metric."""
    return round(mean(values), 4) if values else None


def improvements(results: dict) -> list[dict]:
    """Measured (not claimed) differences between configurations."""
    out = []
    pairs = [("C_hybrid_rrf", "A_vector_only"), ("C_hybrid_rrf", "B_bm25_only"), ("D_hybrid_rerank", "C_hybrid_rrf"),
             ("D_hybrid_rerank", "A_vector_only")]
    for new, base in pairs:
        if new not in results or base not in results:
            continue
        a, b = results[new]["aggregate"], results[base]["aggregate"]
        for m in ("mrr", "hit@5", "recall@5", "ndcg@5", "precision@5"):
            delta = a[m] - b[m]
            out.append({"comparison": f"{new} vs {base}", "metric": m, "new": a[m], "base": b[m],
                        "abs_delta": round(delta, 4), "rel_delta_pct": round(100 * delta / b[m], 2) if b[m] else None})
    return out


def environment() -> dict:
    from app.services.context.evidence_model import signature as evidence_signature
    from app.services.embeddings.dense import get_dense_encoder
    from app.services.embeddings.sparse import get_sparse_encoder
    from app.services.generation.llm import get_llm
    from app.services.reranking.reranker import get_reranker
    from app.utils.text import token_counter_name

    s = get_settings()
    return {
        "dense_model": get_dense_encoder().signature, "sparse_model": get_sparse_encoder().signature,
        "reranker": get_reranker().signature, "reranker_is_cross_encoder": get_reranker().is_cross_encoder,
        "evidence_check": evidence_signature(),
        "llm_provider": s.llm_provider, "llm_model": get_llm().model or None, "llm_available": get_llm().available,
        "llm_require_verified": s.llm_require_verified, "token_counter": token_counter_name(),
        "chunk_max_tokens": s.chunk_max_tokens, "chunk_overlap_tokens": s.chunk_overlap_tokens,
        "dense_top_k": s.dense_top_k, "sparse_top_k": s.sparse_top_k, "rrf_k": s.rrf_k,
        "fused_candidates": s.fused_candidates, "thresholds": {
            "min_rerank_score_fallback": s.min_rerank_score_fallback,
            "min_rerank_score_cross_encoder": s.min_rerank_score_cross_encoder,
            "min_relative_rerank_score": s.min_relative_rerank_score,
            "max_rerank_margin_cross_encoder": s.max_rerank_margin_cross_encoder,
            "min_evidence_coverage": s.min_evidence_coverage, "min_evidence_score": s.min_evidence_score},
        "fallback_models": {"dense": get_dense_encoder().is_fallback, "sparse": get_sparse_encoder().is_fallback,
                            "reranker": get_reranker().is_fallback},
    }


def run_full(dataset_path: Path = DATASET_PATH, with_answers: bool = True) -> dict:
    dataset = load_dataset(dataset_path)
    labels, problems = resolve_labels(dataset)
    t0 = time.perf_counter()
    retrieval = run_retrieval(dataset, labels)
    answers = run_answers(dataset, labels) if with_answers else None
    with session_scope() as s:
        n_docs = s.query(Document).count()
        n_chunks = s.query(Chunk).count()
    return {
        "run_at": datetime.now(UTC).isoformat(), "dataset": dataset.get("name"), "dataset_version": dataset.get("version"),
        "n_questions": len(dataset["questions"]),
        "n_retrieval_questions": sum(1 for q in dataset["questions"] if any(g >= 2 for g in labels[q["id"]].values())),
        "corpus": {"documents": n_docs, "chunks": n_chunks}, "environment": environment(),
        "label_problems": problems, "retrieval": retrieval, "improvements": improvements(retrieval),
        "answers": answers, "duration_s": round(time.perf_counter() - t0, 1),
        "resolved_labels": labels,
    }


def latest_results(split: str = "golden", *, offline: bool = False) -> dict | None:
    """Stored reference run. ``offline``: the earlier run with the lightweight
    fallback models, kept for comparison."""
    p = RESULTS_DIR / f"{'offline_' if offline else ''}{'' if split == 'golden' else split + '_'}latest.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
