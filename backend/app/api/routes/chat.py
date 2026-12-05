from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.core.errors import NotFoundError
from app.core.security import User
from app.database.session import get_db
from app.models.orm import Feedback, QueryLog
from app.schemas.api import ChatQuery, FeedbackIn
from app.services.generation.answerer import AskOptions, answer_question

router = APIRouter(tags=["chat"])


@router.post("/chat/query", summary="Ask a policy question")
async def query(body: ChatQuery, user: User = Depends(current_user)):
    opts = AskOptions(
        department=None if body.department in (None, "All") else body.department,
        version_scope=None if body.version_scope == "auto" else body.version_scope,
    )
    return await run_in_threadpool(answer_question, body.question, user, opts)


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
    return r.response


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
