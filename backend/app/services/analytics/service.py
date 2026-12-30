"""Analytics computed from real query logs, feedback and the document table.

Nothing here is synthetic: if there are no queries yet, the numbers are zero
and the UI says so.
"""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import User, find_user
from app.models.orm import Document, Feedback, ProcessingError, QueryLog
from app.services.evaluation.metrics import percentile


def _utc(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=UTC)


def _daily(logs: list[QueryLog], days: int = 14) -> list[dict]:
    now = datetime.now(UTC)
    out = {}
    for i in range(days - 1, -1, -1):
        day = (now - timedelta(days=i)).date().isoformat()
        out[day] = {"date": day, "queries": 0, "answered": 0, "abstained": 0, "latencies": []}
    for log in logs:
        row = out.get(_utc(log.created_at).date().isoformat())
        if row is None:
            continue
        row["queries"] += 1
        row["abstained" if log.abstained else "answered"] += 1
        row["latencies"].append(log.latency_ms)
    for row in out.values():
        lat = row.pop("latencies")
        row["avg_latency_ms"] = round(sum(lat) / len(lat), 1) if lat else None
    return list(out.values())


def dashboard(db: Session, user: User) -> dict:
    """Figures for the signed-in user. Administrators see the whole system;
    everyone else sees the documents they may read and their own questions."""
    docs = [d for d in db.scalars(select(Document)) if user.can_read(d.visibility, d.department)]
    stmt = select(QueryLog).order_by(QueryLog.created_at.desc())
    if not user.is_admin:
        stmt = stmt.where(QueryLog.username == user.username)
    logs = list(db.scalars(stmt))
    n = len(logs)
    lat = [log.latency_ms for log in logs]
    activity = [{"type": "query", "id": log.id, "title": log.question, "at": _utc(log.created_at),
                 "status": "abstained" if log.abstained else "verified" if log.verified else "partially_verified"}
                for log in logs[:8]]
    activity += [{"type": "document", "id": d.id, "title": f"{d.title} v{d.version}", "at": _utc(d.indexed_at),
                  "status": d.processing_status} for d in docs if d.indexed_at]
    activity.sort(key=lambda a: a["at"], reverse=True)
    return {
        "scope": "system" if user.is_admin else "personal",
        "documents": {
            "total": len(docs), "active": sum(d.status == "active" for d in docs),
            "superseded": sum(d.status == "superseded" for d in docs),
            "scheduled": sum(d.status == "scheduled" for d in docs),
            "failed": sum(d.processing_status == "failed" for d in docs),
            "chunks": sum(d.chunk_count for d in docs),
            "by_department": dict(Counter(d.department for d in docs if d.status == "active")),
        },
        "queries": {
            "total": n,
            "answered": sum(not log.abstained for log in logs),
            "verified": sum(log.verified for log in logs),
            "answer_rate": round(sum(not log.abstained for log in logs) / n, 3) if n else None,
            "avg_latency_ms": round(sum(lat) / n, 1) if n else None,
            "p95_latency_ms": round(percentile(lat, 95), 1) if n else None,
            "daily": _daily(logs),
        },
        "recent_activity": activity[:8],
    }


def overview(db: Session) -> dict:
    docs = list(db.scalars(select(Document)))
    logs = list(db.scalars(select(QueryLog).order_by(QueryLog.created_at.desc())))
    fb = list(db.scalars(select(Feedback)))
    now = datetime.now(UTC)

    policy_counter: Counter = Counter()
    dept_counter: Counter = Counter()
    cat_counter: Counter = Counter()
    for log in logs:
        for pid in log.cited_documents or []:
            policy_counter[pid] += 1
        resp = log.response or {}
        for c in resp.get("citations", [])[:1]:
            dept_counter[c.get("department")] += 1
        if log.category:
            cat_counter[log.category] += 1

    titles = {d.policy_id: d.title for d in docs}
    asker_counter: Counter = Counter()
    accounts: dict[str, User | None] = {}
    for log in logs:
        if log.username not in accounts:
            accounts[log.username] = find_user(log.username)
        u = accounts[log.username]
        asker_counter[u.department if u else "Former accounts"] += 1

    # citation reliability over answers that made factual statements
    answered = [log for log in logs if not log.abstained]
    claims = [c for log in answered for c in (log.response or {}).get("claims", []) if c.get("factual")]
    invalid = sum(any(str(i).startswith("Removed citations") for i in (log.response or {}).get("validation_issues", []))
                  for log in answered)

    n = len(logs)
    return {
        "data_source": "live system data",
        "documents": {
            "total": len(docs),
            "active": sum(d.status == "active" for d in docs),
            "superseded": sum(d.status == "superseded" for d in docs),
            "processing": sum(d.processing_status not in ("ready", "failed") for d in docs),
            "failed": sum(d.processing_status == "failed" for d in docs),
            "chunks": sum(d.chunk_count for d in docs),
            "by_department": dict(Counter(d.department for d in docs)),
        },
        "queries": {
            "total": n,
            "last_7_days": sum(1 for log in logs if (log.created_at if log.created_at.tzinfo else log.created_at.replace(tzinfo=UTC)) > now - timedelta(days=7)),
            "abstained": sum(log.abstained for log in logs),
            "verified": sum(log.verified for log in logs),
            "with_conflicts": sum(log.conflict for log in logs),
            "abstention_rate": round(sum(log.abstained for log in logs) / n, 3) if n else None,
            "avg_latency_ms": round(sum(log.latency_ms for log in logs) / n, 1) if n else None,
            "daily": _daily(logs),
        },
        "top_policies": [{"policy_id": p, "title": titles.get(p, p), "count": c} for p, c in policy_counter.most_common(6)],
        "departments": [{"department": d, "count": c} for d, c in dept_counter.most_common() if d],
        "asking_departments": [{"department": d, "count": c} for d, c in asker_counter.most_common()],
        "citations": {
            "answers": len(answered),
            "fully_verified_rate": round(sum(log.verified for log in answered) / len(answered), 3) if answered else None,
            "claims_checked": len(claims),
            "claims_supported_rate": round(sum(bool(c.get("supported")) for c in claims) / len(claims), 3) if claims else None,
            "answers_with_invalid_citations_removed": invalid,
        },
        "categories": [{"category": c, "count": n_} for c, n_ in cat_counter.most_common()],
        "insufficient_evidence": [
            {"question": log.question, "created_at": log.created_at, "reason": (log.response or {}).get("abstain_reason"),
             "restricted_match": log.answerability == "UNAUTHORIZED"}
            for log in logs if log.abstained][:10],
        "feedback": {
            "up": sum(f.rating == "up" for f in fb), "down": sum(f.rating == "down" for f in fb),
            "recent_negative": [{"query_id": f.query_id, "comment": f.comment, "created_at": f.created_at}
                                for f in sorted(fb, key=lambda f: f.created_at, reverse=True) if f.rating == "down"][:5],
        },
    }


def retrieval_activity(db: Session) -> dict:
    logs = list(db.scalars(select(QueryLog).order_by(QueryLog.created_at.desc()).limit(500)))
    rows = []
    for log in logs[:50]:
        r = log.response or {}
        rows.append({
            "id": log.id, "question": log.question, "created_at": log.created_at, "latency_ms": log.latency_ms,
            "retrieval_ms": log.retrieval_ms, "status": r.get("status"), "coverage": (r.get("retrieval") or {}).get("coverage"),
            "top_rerank": (r.get("sources") or [{}])[0].get("rerank_score") if r.get("sources") else None,
            "n_citations": len(r.get("citations", [])),
        })
    lat = sorted(log.retrieval_ms for log in logs)
    errors = list(db.scalars(select(ProcessingError).order_by(ProcessingError.created_at.desc()).limit(20)))
    return {
        "recent": rows,
        "retrieval_latency_ms": {
            "mean": round(sum(lat) / len(lat), 1) if lat else None,
            "p50": lat[len(lat) // 2] if lat else None,
            "p95": lat[min(len(lat) - 1, int(0.95 * (len(lat) - 1)))] if lat else None,
        },
        "status_breakdown": dict(Counter((log.response or {}).get("status", "unknown") for log in logs)),
        "processing_errors": [{"document_id": e.document_id, "stage": e.stage, "message": e.message, "created_at": e.created_at}
                              for e in errors],
    }
