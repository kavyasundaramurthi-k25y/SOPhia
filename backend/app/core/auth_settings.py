"""Sign-in settings an administrator can change while the server runs. The
environment supplies the defaults; changes are kept in the database."""

from __future__ import annotations

from app.core.config import get_settings
from app.database.session import session_scope
from app.models.orm import AppSetting


def _defaults() -> dict:
    s = get_settings()
    return {"demo_access": s.demo_access_enabled, "demo_department": s.demo_department, "session_days": s.refresh_token_days,
            "lockout_attempts": s.lockout_attempts, "disclose_restricted_matches": s.disclose_restricted_matches}


def auth_settings() -> dict:
    values = _defaults()
    with session_scope() as db:
        row = db.get(AppSetting, "auth")
        stored = dict(row.value) if row else {}
    return values | {k: v for k, v in stored.items() if k in values}


def update_auth_settings(changes: dict) -> dict:
    with session_scope() as db:
        row = db.get(AppSetting, "auth")
        merged = (dict(row.value) if row else {}) | {k: v for k, v in changes.items() if k in _defaults()}
        db.merge(AppSetting(key="auth", value=merged))
    return auth_settings()
