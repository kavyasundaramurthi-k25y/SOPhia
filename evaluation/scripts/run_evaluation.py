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
    ap.add_argument("--dataset", choices=["golden", "holdout"], default="golden",
                    help="golden = development set (45 q), holdout = 18 untuned questions")
    args = ap.parse_args()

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

    ds_path = runner.DATASET_PATH if args.dataset == "golden" else runner.HOLDOUT_PATH
    res = runner.run_full(ds_path, with_answers=not args.no_answers)
    res["split"] = args.dataset
    if args.tune:
        res["threshold_sweep"] = sweep()

    out = runner.RESULTS_DIR
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    prefix = "" if args.dataset == "golden" else "holdout_"
    (out / f"{prefix}latest.json").write_text(json.dumps(res, indent=2))
    (out / f"{prefix}run-{stamp}.json").write_text(json.dumps(res, indent=2))
    (out / f"{prefix}results.md").write_text(to_markdown(res))
    ds = runner.load_dataset(ds_path)
    for q in ds["questions"]:
        q["relevant_chunk_ids"] = {c: g for c, g in sorted(res["resolved_labels"][q["id"]].items())}
    (ds_path.parent / f"{ds_path.stem}.resolved.json").write_text(json.dumps(ds, indent=2))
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
    ds = runner.load_dataset()
    labels, _ = runner.resolve_labels(ds)
    rows = []
    is_ce = get_reranker().is_cross_encoder
    grid_abs = [-8.0, -6.0, -4.0, -2.0, 0.0] if is_ce else [0.25, 0.30, 0.34, 0.38, 0.42]
    orig = (s.min_rerank_score_cross_encoder, s.min_rerank_score_fallback, s.min_relative_rerank_score)
    for a in grid_abs:
        for rel in (0.45, 0.55, 0.65):
            if is_ce:
                s.min_rerank_score_cross_encoder = a
            else:
                s.min_rerank_score_fallback = a
            s.min_relative_rerank_score = rel
            r = runner.run_answers(ds, labels)["summary"]
            rows.append({"min_abs": a, "min_rel": rel, **{k: r[k] for k in (
                "abstention_accuracy", "false_answer_rate", "answer_rate_on_answerable", "key_fact_recall")}})
    s.min_rerank_score_cross_encoder, s.min_rerank_score_fallback, s.min_relative_rerank_score = orig
    return rows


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
        f"(cross-encoder: {env['reranker_is_cross_encoder']}), LLM provider `{env['llm_provider']}`.",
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
        lines += ["", "## Abstention threshold sweep", "", "| min_abs | min_rel | abstention acc. | false answers | answer rate | key-fact recall |",
                  "|---|---|---|---|---|---|"]
        for r in res["threshold_sweep"]:
            lines.append(f"| {r['min_abs']} | {r['min_rel']} | {r['abstention_accuracy']:.3f} | {r['false_answer_rate']:.3f} | "
                         f"{r['answer_rate_on_answerable']:.3f} | {r['key_fact_recall']:.3f} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
