"""Server-side sessions, rotating refresh tokens and password-reset tokens.

Access token   HMAC-signed, minutes long, sent as a bearer header. It names its
               session, which is checked on every request, so signing out or
               revoking a session takes effect at once.
Refresh token  random, single use, delivered only in an HttpOnly cookie. The
               database keeps its SHA-256, never the token.
Reset token    random, single use, short-lived; also stored only as a hash.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from sqlalchemy import update

from app.core.config import get_settings
from app.core.errors import AuthenticationFailed, ValidationFailed
from app.core.security import User, find_user, sign
from app.database.session import session_scope
from app.models.orm import AuthSession, PasswordReset, UserAccount

# Two tabs may refresh at the same moment with the same cookie. Within this
# window the older token still yields an access token; later it counts as theft.
_ROTATION_GRACE_S = 30


def now() -> datetime:
    return datetime.now(UTC)


def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=UTC)


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _access_token(username: str, sid: str) -> str:
    exp = int(time.time()) + get_settings().access_token_minutes * 60
    payload = json.dumps({"sub": username, "sid": sid, "exp": exp}, separators=(",", ":")).encode()
    return f"{base64.urlsafe_b64encode(payload).decode().rstrip('=')}.{sign(payload)}"


def start(username: str) -> tuple[str, str]:
    """Open a session. Returns (access token, refresh token)."""
    from app.core.auth_settings import auth_settings

    refresh, sid = secrets.token_urlsafe(48), secrets.token_hex(16)
    with session_scope() as db:
        db.query(AuthSession).filter(AuthSession.expires_at < now()).delete()
        db.add(AuthSession(id=sid, username=username, token_hash=_digest(refresh), rotated_at=now(),
                           expires_at=now() + timedelta(days=auth_settings()["session_days"])))
    return _access_token(username, sid), refresh


def refresh(token: str) -> tuple[User, str, str | None]:
    """Exchange a refresh token. Returns (user, access token, new refresh token);
    the last is None when another tab has just rotated the same token."""
    failed = AuthenticationFailed("Your session has ended. Please sign in again.")
    h = _digest(token)
    with session_scope() as db:
        s = db.query(AuthSession).filter((AuthSession.token_hash == h) | (AuthSession.previous_hash == h)).first()
        if s is None or s.revoked_at is not None or _aware(s.expires_at) < now():
            raise failed
        sid, username, new = s.id, s.username, None
        if s.token_hash == h:
            new = secrets.token_urlsafe(48)
            # conditional update: of two simultaneous requests only one rotates
            done = db.execute(update(AuthSession).where(AuthSession.id == sid, AuthSession.token_hash == h)
                              .values(token_hash=_digest(new), previous_hash=h, rotated_at=now()))
            if not done.rowcount:
                new = None
        elif (now() - _aware(s.rotated_at)).total_seconds() > _ROTATION_GRACE_S:
            s.revoked_at = now()  # an old token came back: assume it was stolen
            db.commit()
            raise failed
    user = find_user(username)
    if user is None:
        raise failed
    return replace(user, session_id=sid), _access_token(username, sid), new


def verify_access_token(token: str) -> User:
    try:
        body, sig = token.split(".", 1)
        payload = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
        valid = hmac.compare_digest(sig, sign(payload))
        data = json.loads(payload) if valid else {}
    except (ValueError, TypeError) as exc:
        raise AuthenticationFailed("Invalid session") from exc
    if data.get("exp", 0) < time.time():
        raise AuthenticationFailed("Session expired")
    with session_scope() as db:
        s = db.get(AuthSession, str(data.get("sid", "")))
        live = s is not None and s.revoked_at is None and s.username == data.get("sub") and _aware(s.expires_at) > now()
    user = find_user(str(data.get("sub", ""))) if live else None
    if user is None:
        raise AuthenticationFailed("Session expired")
    return replace(user, session_id=str(data["sid"]))


def revoke(session_id: str) -> None:
    with session_scope() as db:
        db.execute(update(AuthSession).where(AuthSession.id == session_id).values(revoked_at=now()))


def revoke_by_refresh_token(token: str) -> None:
    h = _digest(token)
    with session_scope() as db:
        db.execute(update(AuthSession).where((AuthSession.token_hash == h) | (AuthSession.previous_hash == h))
                   .values(revoked_at=now()))


def revoke_all(db, username: str, *, keep: str | None = None) -> None:
    stmt = update(AuthSession).where(AuthSession.username == username, AuthSession.revoked_at.is_(None))
    if keep:
        stmt = stmt.where(AuthSession.id != keep)
    db.execute(stmt.values(revoked_at=now()))


# ------------------------------------------------------------ password reset
def create_reset_token(db, username: str, *, minutes: int) -> str:
    """Create a reset token. Earlier unused tokens of the account stop working."""
    db.query(PasswordReset).filter(PasswordReset.username == username).delete()
    token = secrets.token_urlsafe(32)
    db.add(PasswordReset(token_hash=_digest(token), username=username, expires_at=now() + timedelta(minutes=minutes)))
    return token


def reset_password(token: str, new_password: str) -> None:
    from app.core.security import check_password_strength, hash_password

    invalid = ValidationFailed("This reset link is invalid or has expired. Request a new one.")
    with session_scope() as db:
        r = db.get(PasswordReset, _digest(token))
        if r is None or r.used_at is not None or _aware(r.expires_at) < now():
            raise invalid
        a = db.get(UserAccount, r.username)
        if a is None or not a.active:
            raise invalid
        check_password_strength(new_password, a.username, a.email or "", a.display_name)
        done = db.execute(update(PasswordReset).where(PasswordReset.token_hash == r.token_hash, PasswordReset.used_at.is_(None))
                          .values(used_at=now()))
        if not done.rowcount:
            raise invalid
        a.password_hash = hash_password(new_password)
        a.must_change_password, a.failed_logins, a.locked_until = False, 0, None
        revoke_all(db, a.username)
