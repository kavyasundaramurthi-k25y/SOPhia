"""Authentication and role/department based authorisation.

Two modes (SOPHIA_AUTH_MODE):
  demo      a small set of named accounts without passwords, so reviewers can
            see department permissions in action
  password  accounts stored in the database with scrypt-hashed passwords
Tokens are HMAC-signed. The account is looked up again on every request, so
deactivating it takes effect immediately. SSO/OIDC would plug in here.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from dataclasses import dataclass, field

from app.core.config import get_settings
from app.core.errors import AuthenticationFailed

ROLES = ("employee", "admin", "developer")
DEPARTMENTS = ("HR & Benefits", "IT Security", "Finance", "Operations")


@dataclass(frozen=True)
class User:
    username: str
    display_name: str
    role: str
    department: str
    # Departments whose *restricted* documents this user may read.
    departments: tuple[str, ...] = field(default_factory=tuple)

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def is_technical(self) -> bool:
        return self.role in ("admin", "developer")

    def can_read(self, visibility: str, department: str) -> bool:
        if self.is_admin or visibility == "public":
            return True
        return department in self.departments

    def to_dict(self) -> dict:
        return {
            "username": self.username,
            "display_name": self.display_name,
            "role": self.role,
            "department": self.department,
            "departments": list(self.departments),
        }


DEMO_USERS: dict[str, User] = {
    "ana.employee": User("ana.employee", "Ana Mehta", "employee", "Operations", ("Operations",)),
    "raj.hr": User("raj.hr", "Raj Iyer", "employee", "HR & Benefits", ("HR & Benefits",)),
    "fin.lee": User("fin.lee", "Lee Chen", "employee", "Finance", ("Finance",)),
    "admin": User("admin", "Priya Admin", "admin", "Operations", DEPARTMENTS),
    "dev.eval": User("dev.eval", "Dev Reviewer", "developer", "IT Security", ("IT Security",)),
}
DEFAULT_USER = "ana.employee"


def _sign(payload: bytes) -> str:
    key = get_settings().secret_key.encode()
    return base64.urlsafe_b64encode(hmac.new(key, payload, hashlib.sha256).digest()).decode().rstrip("=")


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${salt.hex()}${dk.hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        _, salt, digest = stored.split("$")
        dk = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    except ValueError:
        return False
    return hmac.compare_digest(dk.hex(), digest)


_DUMMY_HASH = hash_password("timing-equaliser")


def _account_user(a) -> User:
    departments = DEPARTMENTS if a.role == "admin" else tuple(a.departments or ())
    return User(a.username, a.display_name, a.role, a.department, departments)


def find_user(username: str) -> User | None:
    """The active account with this name in the configured auth mode."""
    if get_settings().resolved_auth_mode != "password":
        return DEMO_USERS.get(username)
    from app.database.session import session_scope
    from app.models.orm import UserAccount

    with session_scope() as s:
        a = s.get(UserAccount, username)
        return _account_user(a) if a is not None and a.active else None


def authenticate(username: str, password: str | None) -> User:
    """Check credentials. The error never says which part was wrong."""
    if get_settings().resolved_auth_mode != "password":
        user = DEMO_USERS.get(username)
        if user is None:
            raise AuthenticationFailed("Unknown user")
        return user
    from app.database.session import session_scope
    from app.models.orm import UserAccount

    with session_scope() as s:
        a = s.get(UserAccount, username)
        # always hash, so response time does not reveal whether the account exists
        ok = check_password(password or "", a.password_hash if a is not None else _DUMMY_HASH)
        if a is None or not a.active or not ok:
            raise AuthenticationFailed("Incorrect username or password")
        return _account_user(a)


def ensure_admin_account() -> None:
    """Create the first administrator in password mode."""
    s = get_settings()
    if s.resolved_auth_mode != "password":
        return
    from app.database.session import session_scope
    from app.models.orm import UserAccount

    with session_scope() as db:
        if db.query(UserAccount).filter(UserAccount.role == "admin", UserAccount.active).count():
            return
        if not s.admin_password or len(s.admin_password) < 12:
            raise RuntimeError("SOPHIA_AUTH_MODE=password needs SOPHIA_ADMIN_PASSWORD (at least 12 characters) "
                               "to create the first administrator")
        db.merge(UserAccount(username=s.admin_username, display_name="Administrator", role="admin",
                             department="Operations", departments=list(DEPARTMENTS),
                             password_hash=hash_password(s.admin_password), active=True))


def issue_token(username: str) -> str:
    if find_user(username) is None:
        raise AuthenticationFailed("Unknown user")
    exp = int(time.time()) + get_settings().token_ttl_hours * 3600
    payload = json.dumps({"sub": username, "exp": exp}, separators=(",", ":")).encode()
    body = base64.urlsafe_b64encode(payload).decode().rstrip("=")
    return f"{body}.{_sign(payload)}"


def verify_token(token: str) -> User:
    try:
        body, sig = token.split(".", 1)
        payload = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
    except Exception as exc:  # noqa: BLE001
        raise AuthenticationFailed("Malformed token") from exc
    if not hmac.compare_digest(sig, _sign(payload)):
        raise AuthenticationFailed("Invalid token signature")
    data = json.loads(payload)
    if data.get("exp", 0) < time.time():
        raise AuthenticationFailed("Token expired")
    user = find_user(str(data.get("sub", "")))
    if not user:
        raise AuthenticationFailed("Unknown user")
    return user
