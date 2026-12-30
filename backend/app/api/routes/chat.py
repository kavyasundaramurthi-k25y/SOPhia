from __future__ import annotations

import json
import logging
import queue
import threading

from fastapi import APIRouter, Depends, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.core.errors import NotFoundError, SophiaError
from app.core.ratelimit import limit_user
from app.core.security import User
from app.database.session import get_db
from app.models.orm import Document, Feedback, QueryLog
from app.schemas.api import ChatQuery, FeedbackIn
from app.services.generation.answerer import AskOptions, answer_question

log = logging.getLogger(__name__)
router = APIRouter(tags=["chat"])
_chat_limit = Depends(limit_user("chat", "rate_limit_chat_per_min"))


def _options(body: ChatQuery) -> AskOptions:
    return AskOptions(
        department=None if body.department in (None, "All") else body.department,
        version_scope=None if body.version_scope == "auto" else body.version_scope,
    )


@router.post("/chat/query", summary="Ask a policy question", dependencies=[_chat_limit])
async def query(body: ChatQuery, user: User = Depends(current_user)):
    return await run_in_threadpool(answer_question, body.question, user, _options(body))


@router.post("/chat/stream", summary="Ask a policy question; server-sent progress events, then the answer",
             dependencies=[_chat_limit])
def stream(body: ChatQuery, user: User = Depends(current_user)):
    """Events: ``stage`` (retrieving, selecting, generating, verifying), then one
    ``answer`` or ``error``. LLM tokens are deliberately not streamed: a draft may
    still fail citation verification, and unverified text must not reach users."""
    events: queue.Queue = queue.Queue()
    opts = _options(body)
    opts.on_stage = lambda name, info: events.put(("stage", {"stage": name, **info}))

    def work() -> None:
        try:
            events.put(("answer", answer_question(body.question, user, opts)))
        except SophiaError as exc:
            events.put(("error", {"error": exc.code, "message": exc.message}))
        except Exception:  # noqa: BLE001 - details go to the log, not to the client
            log.exception("Streaming answer failed")
            events.put(("error", {"error": "internal_error", "message": "Unexpected server error"}))

    def generate():
        threading.Thread(target=work, daemon=True).start()
        while True:
            try:
                name, data = events.get(timeout=10)
            except queue.Empty:
                yield ": keep-alive\n\n"  # stops proxies from closing a slow LLM call
                continue
            yield f"event: {name}\ndata: {json.dumps(jsonable_encoder(data))}\n\n"
            if name != "stage":
                return

    return StreamingResponse(generate(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/chat/history", summary="The user's previous questions")
def history(limit: int = Query(default=30, ge=1, le=200), db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(QueryLog).where(QueryLog.username == user.username).order_by(QueryLog.created_at.desc()).limit(limit))
    return [{"id": r.id, "question": r.question, "created_at": r.created_at, "abstained": r.abstained,
             "verified": r.verified, "department_scope": r.department_scope} for r in rows]


@router.get("/chat/history/{query_id}", summary="Full stored response of a previous question")
def history_item(query_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    r = db.get(QueryLog, query_id)
    if r is None or (r.username != user.username and not user.is_admin):
        raise NotFoundError("Query not found")
    return _without_lost_access(db, r.response, user)


def _without_lost_access(db: Session, response: dict, user: User) -> dict:
    """A stored answer quotes documents. If the user may no longer read one of
    them (changed department, newly restricted document), withhold the answer."""
    ids = {x.get("document_id") for k in ("citations", "sources") for x in response.get(k, [])}
    hidden = {d.id for d in db.scalars(select(Document).where(Document.id.in_(ids))) if not user.can_read(d.visibility, d.department)}
    if not hidden:
        return response
    keep = {k: response[k] for k in ("query_id", "question", "intent", "version_scope", "department_scope", "generation", "latency_ms")
            if k in response}
    return {**keep, "answer": "This answer used a document you can no longer open, so it is hidden.", "status": "abstained", "abstained": True,
            "abstain_reason": "Your access has changed since you asked this question.", "verification": None, "evidence_strength": None,
            "citations": [], "claims": [], "sources": [], "conflicts": [], "version_notes": [], "safety_notes": [], "follow_ups": [],
            "faithfulness": 0.0, "validation_issues": [],
            "retrieval": {"timings_ms": {}, "config": {}, "dense_candidates": 0, "sparse_candidates": 0, "fused_candidates": 0,
                          "evidence_tokens": 0, "coverage": 0, "context_trace": []}}


@router.post("/feedback", status_code=201, summary="Rate an answer")
def feedback(body: FeedbackIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    q = db.get(QueryLog, body.query_id)
    if q is None or (q.username != user.username and not user.is_admin):
        raise NotFoundError("Query not found")
    existing = db.scalar(select(Feedback).where(Feedback.query_id == body.query_id, Feedback.username == user.username))
    if existing:
        existing.rating, existing.comment = body.rating, body.comment
    else:
        db.add(Feedback(query_id=body.query_id, username=user.username, rating=body.rating, comment=body.comment))
    return {"ok": True}
