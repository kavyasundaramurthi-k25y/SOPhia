"""Translate user permissions + scope into a Qdrant payload filter.

Access control is enforced *inside* the vector database query, so restricted
chunks can never be returned to an unauthorised user (they are not merely
hidden afterwards)."""

from __future__ import annotations

from dataclasses import dataclass, field

from qdrant_client import models

from app.core.security import User

VERSION_SCOPES = {
    "active": ["active"],
    "all": ["active", "superseded"],
    "historical": ["superseded"],
}


@dataclass
class SearchScope:
    department: str | None = None
    version_scope: str = "active"  # active | all | historical
    document_ids: list[str] = field(default_factory=list)
    policy_ids: list[str] = field(default_factory=list)
    # Only what the user may NOT read. Used to classify a refusal in the query
    # log; the passages themselves never leave the server.
    unreadable_only: bool = False


def build_filter(user: User | None, scope: SearchScope) -> models.Filter:
    if scope.unreadable_only:
        return _unreadable_filter(user, scope)
    must: list = [models.FieldCondition(key="status", match=models.MatchAny(any=VERSION_SCOPES.get(scope.version_scope, ["active"])))]
    if scope.department and scope.department != "All":
        must.append(models.FieldCondition(key="department", match=models.MatchValue(value=scope.department)))
    if scope.document_ids:
        must.append(models.FieldCondition(key="document_id", match=models.MatchAny(any=scope.document_ids)))
    if scope.policy_ids:
        must.append(models.FieldCondition(key="policy_id", match=models.MatchAny(any=scope.policy_ids)))
    if user is not None and user.is_demo:
        must.append(models.FieldCondition(key="visibility", match=models.MatchValue(value="public")))
        must.append(models.FieldCondition(key="department", match=models.MatchValue(value=user.department)))
    elif user is not None and not user.is_admin:
        allowed = [models.FieldCondition(key="visibility", match=models.MatchValue(value="public"))]
        if user.departments:
            allowed.append(
                models.Filter(must=[
                    models.FieldCondition(key="visibility", match=models.MatchValue(value="restricted")),
                    models.FieldCondition(key="department", match=models.MatchAny(any=list(user.departments))),
                ])
            )
        must.append(models.Filter(should=allowed))
    return models.Filter(must=must)


def _unreadable_filter(user: User | None, scope: SearchScope) -> models.Filter:
    readable = build_filter(user, SearchScope(version_scope=scope.version_scope)).must[1:]
    status = models.FieldCondition(key="status", match=models.MatchAny(any=VERSION_SCOPES.get(scope.version_scope, ["active"])))
    if not readable:  # administrators read everything: match nothing
        return models.Filter(must=[status, models.FieldCondition(key="document_id", match=models.MatchAny(any=["-"]))])
    return models.Filter(must=[status], must_not=[models.Filter(must=readable)])
