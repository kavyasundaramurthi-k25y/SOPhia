from __future__ import annotations

import json
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from fastapi.concurrency import run_in_threadpool

from app.api.deps import require_technical
from app.core.config import get_settings
from app.core.errors import NotFoundError
from app.core.security import User
from app.schemas.api import EvaluateRequest, SearchRequest
from app.services.context.query_analysis import analyse
from app.services.evaluation import runner
from app.services.retrieval.filters import SearchScope
from app.services.retrieval.hybrid import get_retriever

router = APIRouter(prefix="/retrieval", tags=["retrieval"])


@router.post("/search", summary="Inspect dense, BM25, RRF and reranked results (admin/developer)")
async def search(body: SearchRequest, user: User = Depends(require_technical)):
    scope = SearchScope(
        department=None if body.department in (None, "All") else body.department,
        version_scope=analyse(body.query).version_scope if body.version_scope == "auto" else body.version_scope,
    )
    res = await run_in_threadpool(
        get_retriever().search, body.query, user=user, scope=scope, mode=body.mode, dense_k=body.dense_k,
        sparse_k=body.sparse_k, rrf_k=body.rrf_k, fused_limit=body.fused_limit, rerank_top_n=body.rerank_top_n,
        inspect=True,
    )
    out = res.to_dict()
    out["version_scope"] = scope.version_scope
    return out


def _runs_dir():
    d = get_settings().data_dir / "eval_runs"
    d.mkdir(parents=True, exist_ok=True)
    return d


@router.post("/evaluate", summary="Run the golden-set evaluation against the live index (admin/developer)")
async def evaluate(body: EvaluateRequest, user: User = Depends(require_technical)):
    path = runner.DATASET_PATH if body.split == "golden" else runner.HOLDOUT_PATH
    res = await run_in_threadpool(runner.run_full, path, body.with_answers)
    res["split"] = body.split
    res["source"] = "live index (API run)"
    (_runs_dir() / f"{body.split}-{datetime.now(UTC).strftime('%Y%m%d-%H%M%S')}.json").write_text(json.dumps(res, default=str))
    return res


@router.get("/evaluation", summary="Latest stored evaluation results")
def latest(split: str = Query(default="golden", pattern="^(golden|holdout)$"),
           source: str = Query(default="reference", pattern="^(reference|live)$"), user: User = Depends(require_technical)):
    if source == "live":
        runs = sorted(_runs_dir().glob(f"{split}-*.json"))
        if not runs:
            raise NotFoundError("No live evaluation run yet")
        res = json.loads(runs[-1].read_text())
    else:
        res = runner.latest_results(split)
        if res is None:
            raise NotFoundError("No evaluation results found. Run evaluation/scripts/run_evaluation.py")
        res["source"] = "reference run (evaluation/results)"
    return res


@router.get("/dataset", summary="Golden dataset questions")
def dataset(split: str = Query(default="golden", pattern="^(golden|holdout)$"), user: User = Depends(require_technical)):
    return runner.load_dataset(runner.DATASET_PATH if split == "golden" else runner.HOLDOUT_PATH)
