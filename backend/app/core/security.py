"""Authentication and role/department based authorisation.

Two modes (SOPHIA_AUTH_MODE):
  demo      a small set of named accounts without passwords, so reviewers can
            see department permissions in action
  password  accounts stored in the database with Argon2id-hashed passwords
The account is looked up again on every request, so deactivating it or changing
its role takes effect immediately. Sessions and tokens: app/core/sessions.py.
SSO/OIDC would plug in here.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings
from app.core.errors import AuthenticationFailed, ValidationFailed

ROLES = ("employee", "admin", "developer", "demo")
GUEST_PREFIX = "guest-"  # user names of demo sessions; reserved
DEPARTMENTS = ("HR & Benefits", "IT Security", "Finance", "Operations")


@dataclass(frozen=True)
class User:
    username: str
    display_name: str
    role: str
    department: str
    # Departments whose *restricted* documents this user may read.
    departments: tuple[str, ...] = field(default_factory=tuple)
    uid: str | None = None
    email: str | None = None
    must_change_password: bool = False
    session_id: str | None = None

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def is_demo(self) -> bool:
        """Demo users see only the public documents of one department."""
        return self.role == "demo"

    @property
    def is_technical(self) -> bool:
        return self.role in ("admin", "developer")

    def can_read(self, visibility: str, department: str) -> bool:
        if self.is_admin:
            return True
        if self.is_demo:
            return visibility == "public" and department == self.department
        if visibility == "public":
            return True
        return department in self.departments

    def to_dict(self) -> dict:
        return {
            "username": self.username,
            "display_name": self.display_name,
            "role": self.role,
            "department": self.department,
            "departments": list(self.departments),
            "uid": self.uid,
            "email": self.email,
            "must_change_password": self.must_change_password,
        }


DEMO_USERS: dict[str, User] = {
    "ana.employee": User("ana.employee", "Ana Mehta", "employee", "Operations", ("Operations",)),
    "raj.hr": User("raj.hr", "Raj Iyer", "employee", "HR & Benefits", ("HR & Benefits",)),
    "fin.lee": User("fin.lee", "Lee Chen", "employee", "Finance", ("Finance",)),
    "admin": User("admin", "Priya Admin", "admin", "Operations", DEPARTMENTS),
    "dev.eval": User("dev.eval", "Dev Reviewer", "developer", "IT Security", ("IT Security",)),
}
DEFAULT_USER = "ana.employee"


def sign(payload: bytes) -> str:
    key = get_settings().secret_key.encode()
    return base64.urlsafe_b64encode(hmac.new(key, payload, hashlib.sha256).digest()).decode().rstrip("=")


_argon2 = PasswordHasher()  # Argon2id, RFC 9106 low-memory profile


def hash_password(password: str) -> str:
    return _argon2.hash(password)


def check_password(password: str, stored: str) -> bool:
    if stored.startswith("scrypt$"):  # accounts created by an earlier version
        try:
            _, salt, digest = stored.split("$")
            dk = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
        except ValueError:
            return False
        return hmac.compare_digest(dk.hex(), digest)
    try:
        return _argon2.verify(stored, password)
    except (VerificationError, InvalidHashError):
        return False


def _outdated(stored: str) -> bool:
    return stored.startswith("scrypt$") or _argon2.check_needs_rehash(stored)


MIN_PASSWORD_LENGTH = 12
_COMMON = ("password", "passwort", "qwerty", "letmein", "welcome", "admin", "123456", "abc123", "iloveyou", "sophia", "changeme")


def check_password_strength(password: str, *personal: str) -> None:
    """Length matters most, so there are no symbol rules. Repeated characters,
    well-known passwords and the user's own details are refused."""
    p = password.lower()
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValidationFailed(f"Use at least {MIN_PASSWORD_LENGTH} characters.")
    if len(set(p)) < 6:
        raise ValidationFailed("This password repeats the same few characters. Choose a less predictable one.")
    rest = p
    for w in _COMMON:
        rest = rest.replace(w, "")
    if len(re.sub(r"[\d\W_]", "", rest)) < 4 and rest != p:
        raise ValidationFailed("This password is easy to guess. Try several unrelated words.")
    words = {w for text in personal for w in re.split(r"[^a-z0-9]+", text.lower().split("@")[0]) if len(w) >= 4}
    for w in words:
        if w in p and len(p.replace(w, "")) < 8:
            raise ValidationFailed("Do not base the password on your name or email address.")


_DUMMY_HASH = hash_password("timing-equaliser")


def _account_user(a) -> User:
    departments = DEPARTMENTS if a.role == "admin" else () if a.role == "demo" else tuple(a.departments or ())
    return User(a.username, a.display_name, a.role, a.department, departments, uid=a.uid, email=a.email,
                must_change_password=bool(a.must_change_password))


def _guest(username: str) -> User | None:
    from app.core.auth_settings import auth_settings

    cfg = auth_settings()
    return User(username, "Demo visitor", "demo", cfg["demo_department"]) if cfg["demo_access"] else None


def find_user(username: str) -> User | None:
    """The active account with this name in the configured auth mode."""
    if get_settings().resolved_auth_mode != "password":
        return DEMO_USERS.get(username)
    if username.startswith(GUEST_PREFIX):
        return _guest(username)
    from app.database.session import session_scope
    from app.models.orm import UserAccount

    with session_scope() as s:
        a = s.get(UserAccount, username)
        return _account_user(a) if a is not None and a.active else None


def authenticate(login: str, password: str | None) -> User:
    """Check credentials (user name or email). One message covers every reason
    for failure, so it reveals neither which accounts exist nor their state."""
    if get_settings().resolved_auth_mode != "password":
        user = DEMO_USERS.get(login)
        if user is None:
            raise AuthenticationFailed("Unknown user")
        return user
    from app.core.auth_settings import auth_settings
    from app.database.session import session_scope
    from app.models.orm import UserAccount

    limit, now = auth_settings()["lockout_attempts"], datetime.now(UTC)
    with session_scope() as s:
        a = s.get(UserAccount, login) or s.query(UserAccount).filter(UserAccount.email == login.strip().lower()).first()
        # always hash, so response time does not reveal whether the account exists
        ok = check_password(password or "", a.password_hash if a is not None else _DUMMY_HASH)
        locked = a is not None and a.locked_until is not None and a.locked_until.replace(tzinfo=UTC) > now
        if a is not None and a.active and ok and not locked:
            if _outdated(a.password_hash):
                a.password_hash = hash_password(password or "")
            a.failed_logins, a.locked_until, a.last_login_at = 0, None, now
            return _account_user(a)
        if a is not None and not ok and not locked:
            a.failed_logins = (a.failed_logins or 0) + 1
            if a.failed_logins >= limit:
                a.failed_logins, a.locked_until = 0, now + timedelta(minutes=get_settings().lockout_minutes)
    raise AuthenticationFailed("Sign-in failed. Check your details, or try again later if you have tried several times.")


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
        if not s.admin_password or len(s.admin_password) < MIN_PASSWORD_LENGTH:
            raise RuntimeError("SOPHIA_AUTH_MODE=password needs SOPHIA_ADMIN_PASSWORD (at least 12 characters) "
                               "to create the first administrator")
        db.merge(UserAccount(username=s.admin_username, display_name="Administrator", role="admin",
                             email=s.admin_email.strip().lower() if s.admin_email else None,
                             department="Operations", departments=list(DEPARTMENTS),
                             password_hash=hash_password(s.admin_password), active=True))
