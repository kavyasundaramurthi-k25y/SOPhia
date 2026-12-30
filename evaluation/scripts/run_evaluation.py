"""Reproducible SOPhia evaluation.

    python evaluation/scripts/run_evaluation.py               # index sample corpus if needed, evaluate
    python evaluation/scripts/run_evaluation.py --fresh       # rebuild the index from scratch first
    python evaluation/scripts/run_evaluation.py --tune        # also sweep abstention thresholds

Writes evaluation/results/latest.json, a timestamped copy, results.md and
golden_dataset.resolved.json (labels resolved to chunk IDs).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "backend"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fresh", action="store_true", help="delete the evaluation index and rebuild it")
    ap.add_argument("--tune", action="store_true", help="sweep abstention thresholds (reported, not auto-applied)")
    ap.add_argument("--no-answers", action="store_true", help="retrieval metrics only")
    ap.add_argument("--data-dir", default=str(REPO / "evaluation" / ".eval_data"))
    ap.add_argument("--dataset", default="golden",
                    help="golden = development set (45 q), holdout = 18 untuned questions, or NAME for "
                         "evaluation/golden_dataset/NAME_dataset.json (e.g. holdout_v2)")
    ap.add_argument("--prefix", default=None,
                    help="results file prefix (default: '' for golden, '<dataset>_' otherwise), e.g. llm_ for an LLM run")
    ap.add_argument("--render", metavar="RUN_JSON", help="re-render the Markdown report of a saved run JSON and exit")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # the Windows console default cannot print the report
    if args.render:
        res = json.loads(Path(args.render).read_text(encoding="utf-8"))
        md = Path(args.render).with_suffix(".md")
        md.write_text(to_markdown(res), encoding="utf-8")
        print(f"wrote {md}")
        return

    os.environ.setdefault("SOPHIA_DATA_DIR", args.data_dir)
    os.environ.setdefault("SOPHIA_QDRANT_URL", "")
    if os.environ.get("SOPHIA_QDRANT_URL") == "":
        os.environ.pop("SOPHIA_QDRANT_URL")
    if args.fresh and Path(args.data_dir).exists():
        shutil.rmtree(args.data_dir)

    from app.core.logging import configure_logging

    configure_logging("WARNING")
    from app.database.session import init_db
    from app.services.evaluation import runner
    from app.services.ingestion.pipeline import reindex_all, seed_sample_documents
    from app.services.retrieval.qdrant_store import get_store

    init_db()
    if get_store().ensure_collection():
        reindex_all()
    seed_sample_documents(REPO / "sample_documents")

    ds_path = {"golden": runner.DATASET_PATH, "holdout": runner.HOLDOUT_PATH}.get(
        args.dataset, runner.DATASET_PATH.parent / f"{args.dataset}_dataset.json")
    if not ds_path.exists():
        sys.exit(f"dataset not found: {ds_path}")
    res = runner.run_full(ds_path, with_answers=not args.no_answers)
    res["split"] = args.dataset
    if args.tune:
        if args.dataset != "golden":
            sys.exit("--tune is only allowed on the golden (development) set; held-out sets are never tuned on")
        res["threshold_sweep"] = sweep()
        res["threshold_margins"] = margins(res["answers"]["per_query"]) if res.get("answers") else None

    out = runner.RESULTS_DIR
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    prefix = args.prefix if args.prefix is not None else ("" if args.dataset == "golden" else f"{args.dataset}_")
    (out / f"{prefix}latest.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    (out / f"{prefix}run-{stamp}.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    (out / f"{prefix}results.md").write_text(to_markdown(res), encoding="utf-8")
    ds = runner.load_dataset(ds_path)
    for q in ds["questions"]:
        q["relevant_chunk_ids"] = {c: g for c, g in sorted(res["resolved_labels"][q["id"]].items())}
    (ds_path.parent / f"{ds_path.stem}.resolved.json").write_text(json.dumps(ds, indent=2), encoding="utf-8")
    print(to_markdown(res))
    if res["label_problems"]:
        print("LABEL PROBLEMS:", *res["label_problems"], sep="\n  ")


def sweep() -> list[dict]:
    """Abstention threshold sweep on the full answer pipeline. Reported so the
    chosen defaults are justified by data; note the set is small and the
    same questions are used for tuning and reporting (optimistic)."""
    from app.core.config import get_settings
    from app.services.evaluation import runner
    from app.services.reranking.reranker import get_reranker

    s = get_settings()
    ds = runner.load_dataset()  # always the golden (development) set: never tune on a held-out set
    labels, _ = runner.resolve_labels(ds)
    rows = []
    is_ce = get_reranker().is_cross_encoder
    # absolute score gate, relative gate (margin below the best logit for the
    # cross-encoder, fraction of the best score for the fallback) and the
    # evidence-coverage gate
    grid_abs = [-10.0, -8.0, -6.0, -4.0, -2.0, 0.0] if is_ce else [0.25, 0.30, 0.34, 0.38, 0.42]
    grid_rel = [4.0, 6.0, 8.0] if is_ce else [0.45, 0.55, 0.65]
    grid_cov = [0.5, 0.6, 0.7]
    orig = (s.min_rerank_score_cross_encoder, s.min_rerank_score_fallback, s.min_relative_rerank_score,
            s.max_rerank_margin_cross_encoder, s.min_evidence_coverage)
    try:
        for a in grid_abs:
            for rel in grid_rel:
                for cov in grid_cov:
                    if is_ce:
                        s.min_rerank_score_cross_encoder, s.max_rerank_margin_cross_encoder = a, rel
                    else:
                        s.min_rerank_score_fallback, s.min_relative_rerank_score = a, rel
                    s.min_evidence_coverage = cov
                    r = runner.run_answers(ds, labels)["summary"]
                    rows.append({"min_abs": a, "min_rel": rel, "min_coverage": cov, **{k: r[k] for k in (
                        "abstention_accuracy", "false_answer_rate", "false_answers", "false_abstentions",
                        "unsupported_answers", "answer_rate_on_answerable", "key_fact_recall",
                        "answered_missing_key_facts")}})
                    print(f"  sweep abs={a} rel={rel} cov={cov}: acc={r['abstention_accuracy']:.3f} "
                          f"false={r['false_answers']} false_abst={r['false_abstentions']} unsup={r['unsupported_answers']}",
                          flush=True)
    finally:
        (s.min_rerank_score_cross_encoder, s.min_rerank_score_fallback, s.min_relative_rerank_score,
         s.max_rerank_margin_cross_encoder, s.min_evidence_coverage) = orig
    return rows


def margins(rows: list[dict]) -> dict:
    """How far the abstention gates are from the nearest cases on each side,
    measured at the configured thresholds: the evidence coverage and top
    reranker score of every should-abstain question vs. the lowest values among
    correctly answered questions."""
    abst = [r for r in rows if r["expected"] == "abstain"]
    ans = [r for r in rows if r["expected"] == "answer" and r["answered"]]

    def vals(rs, k):
        return [r[k] for r in rs if r.get(k) is not None]

    return {
        "should_abstain": [{"id": r["id"], "query": r["query"], "coverage": r.get("coverage"),
                            "top_rerank_score": None if r.get("top_rerank_score") is None else round(r["top_rerank_score"], 3),
                            "abstain_reason": r.get("abstain_reason")} for r in abst],
        "answered_min_coverage": min(vals(ans, "coverage"), default=None),
        "answered_min_top_rerank": round(min(vals(ans, "top_rerank_score"), default=0.0), 3) if vals(ans, "top_rerank_score") else None,
        "abstain_max_coverage": max(vals(abst, "coverage"), default=None),
        "abstain_max_top_rerank": round(max(vals(abst, "top_rerank_score"), default=0.0), 3) if vals(abst, "top_rerank_score") else None,
    }


def to_markdown(res: dict) -> str:
    env = res["environment"]
    lines = [
        f"# SOPhia evaluation results — {res.get('split', 'golden')} set ({res['run_at'][:19]}Z)",
        "",
        f"Dataset: {res['dataset']} v{res['dataset_version']} — {res['n_questions']} questions "
        f"({res['n_retrieval_questions']} with answer-bearing passages). Corpus: {res['corpus']['documents']} documents, "
        f"{res['corpus']['chunks']} chunks.",
        "",
        f"Models: dense `{env['dense_model']}`, sparse `{env['sparse_model']}`, reranker `{env['reranker']}` "
        f"(cross-encoder: {env['reranker_is_cross_encoder']}), LLM provider `{env['llm_provider']}`"
        + (f" model `{env.get('llm_model')}` (available: {env.get('llm_available')}, "
           f"verified-only: {env.get('llm_require_verified')})" if env['llm_provider'] != 'none' else " (extractive answers)")
        + ".",
        "",
        f"Evidence check: `{env.get('evidence_check', 'word-overlap')}`.",
        "",
        f"Fallback models in use: {env.get('fallback_models', 'n/a')}.",
        "",
        f"Configuration: chunk {env['chunk_max_tokens']}/{env['chunk_overlap_tokens']} tokens, dense_top_k {env['dense_top_k']}, "
        f"sparse_top_k {env['sparse_top_k']}, rrf_k {env['rrf_k']}, fused candidates {env['fused_candidates']}, "
        f"thresholds {env['thresholds']}. Duration {res.get('duration_s')} s.",
        "",
        "Reproduce: `python evaluation/scripts/run_evaluation.py --fresh"
        + ("" if res.get("split", "golden") == "golden" else f" --dataset {res['split']}")
        + (" --tune" if res.get("threshold_sweep") else "") + "`"
        + (f" with `SOPHIA_LLM_PROVIDER={env['llm_provider']}`" if env["llm_provider"] != "none" else ""),
        "",
        "## Retrieval (mean over questions)",
        "",
        "| Configuration | Hit@1 | Hit@5 | MRR | Recall@5 | Precision@5 | nDCG@5 | nDCG@10 | Latency mean (ms) | p95 (ms) |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for name, r in res["retrieval"].items():
        a = r["aggregate"]
        lines.append(f"| {name} | {a['hit@1']:.3f} | {a['hit@5']:.3f} | {a['mrr']:.3f} | {a['recall@5']:.3f} | "
                     f"{a['precision@5']:.3f} | {a['ndcg@5']:.3f} | {a['ndcg@10']:.3f} | {a['latency_ms_mean']:.1f} | "
                     f"{a['latency_ms_p95']:.1f} |")
    d = res["retrieval"].get("D_hybrid_rerank", {}).get("aggregate", {})
    if d.get("latency_ms_rerank_mean") is not None:
        lines += ["", f"Configuration D latency split: search {d['latency_ms_retrieval_mean']:.1f} ms + "
                  f"reranking {d['latency_ms_rerank_mean']:.1f} ms (means, CPU)."]
    lines += ["", "## Measured differences", "", "| Comparison | Metric | New | Base | Δ abs | Δ rel |", "|---|---|---|---|---|---|"]
    for d in res["improvements"]:
        rel = f"{d['rel_delta_pct']:+.1f}%" if d["rel_delta_pct"] is not None else "n/a"
        lines.append(f"| {d['comparison']} | {d['metric']} | {d['new']:.3f} | {d['base']:.3f} | {d['abs_delta']:+.3f} | {rel} |")
    lines += ["", "## MRR by question category", "", "| Category | n | " + " | ".join(res["retrieval"]) + " |",
              "|---|---|" + "---|" * len(res["retrieval"])]
    cats = sorted({c for r in res["retrieval"].values() for c in r["by_category"]})
    for c in cats:
        n = next(r["by_category"][c]["n"] for r in res["retrieval"].values() if c in r["by_category"])
        vals = [f"{r['by_category'].get(c, {}).get('mrr', 0):.3f}" for r in res["retrieval"].values()]
        lines.append(f"| {c} | {n} | " + " | ".join(vals) + " |")
    if res.get("answers"):
        s = res["answers"]["summary"]
        lines += ["", "## End-to-end answers (hybrid + reranker + context management + citation validation)", "",
                  "| Metric | Value |", "|---|---|"]
        for k, v in s.items():
            lines.append(f"| {k} | {v} |")
        fails = res["answers"]["failures"]
        if fails:
            lines += ["", "### Answer-level failures", ""]
            for f in fails:
                lines.append(f"- **{f['id']}** ({f['category']}) {f['query']} — expected {f['expected']}, "
                             f"answered={f['answered']}, missing facts={f['missing_facts']}, status={f['status']}")
    lines += ["", "## Retrieval failures (no answer-bearing passage in top 5)", ""]
    for name, r in res["retrieval"].items():
        ids = [f"{p['id']}" for p in r["failures"]]
        lines.append(f"- {name}: {', '.join(ids) if ids else 'none'}")
    if res.get("threshold_sweep"):
        rel_name = "max margin" if env["reranker_is_cross_encoder"] else "min_rel"
        lines += ["", "## Abstention threshold sweep (golden set)", "",
                  f"| min_abs | {rel_name} | min_coverage | abstention acc. | false answers | false abstentions | "
                  "unsupported | answer rate | key-fact recall | answered, facts missing |",
                  "|---|---|---|---|---|---|---|---|---|---|"]
        for r in res["threshold_sweep"]:
            lines.append(f"| {r['min_abs']} | {r['min_rel']} | {r.get('min_coverage', '')} | {r['abstention_accuracy']:.3f} | "
                         f"{r.get('false_answers', r['false_answer_rate'])} | {r.get('false_abstentions', '')} | "
                         f"{r.get('unsupported_answers', '')} | {r['answer_rate_on_answerable']:.3f} | "
                         f"{r['key_fact_recall']:.3f} | {r.get('answered_missing_key_facts', '')} |")
    m = res.get("threshold_margins")
    if m:
        lines += ["", "## Gate margins at the configured thresholds (golden set)", "",
                  f"Correctly answered questions: lowest evidence coverage {m['answered_min_coverage']}, "
                  f"lowest top reranker score {m['answered_min_top_rerank']}. "
                  f"Should-abstain questions: highest coverage {m['abstain_max_coverage']}, "
                  f"highest top reranker score {m['abstain_max_top_rerank']}.", "",
                  "| id | should-abstain question | coverage | top reranker score | abstain reason |", "|---|---|---|---|---|"]
        for r in m["should_abstain"]:
            lines.append(f"| {r['id']} | {r['query']} | {r['coverage']} | {r['top_rerank_score']} | {r['abstain_reason'] or 'ANSWERED'} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
