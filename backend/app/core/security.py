"""Authentication and role/department based authorisation.

SOPhia ships with a small set of demo users so reviewers can see department
permissions in action. Tokens are HMAC-signed (stateless) – in a real
deployment this module is the seam where SSO/OIDC would plug in.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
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


def issue_token(username: str) -> str:
    if username not in DEMO_USERS:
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
    user = DEMO_USERS.get(data.get("sub", ""))
    if not user:
        raise AuthenticationFailed("Unknown user")
    return user
