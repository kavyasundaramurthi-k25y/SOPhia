"""Sign-in, sessions, passwords and account administration."""

from __future__ import annotations

import secrets
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, Header, Query, Request, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import require_admin, session_user
from app.core import mailer, ratelimit, sessions
from app.core.auth_settings import auth_settings, update_auth_settings
from app.core.config import get_settings
from app.core.errors import AuthenticationFailed, Conflict, NotFoundError, PermissionDenied, ValidationFailed
from app.core.security import (
    DEMO_USERS,
    DEPARTMENTS,
    GUEST_PREFIX,
    User,
    authenticate,
    check_password,
    check_password_strength,
    find_user,
    hash_password,
)
from app.database.session import get_db, session_scope
from app.models.orm import UserAccount
from app.schemas.api import (
    AccountCreate,
    AccountOut,
    AccountPatch,
    AuthSettingsPatch,
    Department,
    ForgotPassword,
    LoginRequest,
    LoginResponse,
    PasswordChange,
    ResetPassword,
    UserOut,
)

router = APIRouter(prefix="/auth", tags=["auth"])
COOKIE = "sophia_refresh"
_no_store = {"Cache-Control": "no-store"}


def _password_mode() -> bool:
    return get_settings().resolved_auth_mode == "password"


def _require_password_mode() -> None:
    if not _password_mode():
        raise Conflict("Accounts can only be managed when SOPHIA_AUTH_MODE=password")


def _cookie_options() -> dict:
    s = get_settings()
    # browsers accept SameSite=None only together with Secure
    return {"path": f"{s.api_prefix}/auth", "httponly": True, "samesite": s.cookie_samesite,
            "secure": s.secure_cookies or s.cookie_samesite == "none"}


def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(COOKIE, token, max_age=auth_settings()["session_days"] * 86400, **_cookie_options())


def _browser_client(x_requested_with: str | None = Header(default=None)) -> None:
    """Endpoints that act on the cookie need a custom header. Other sites cannot
    send it without a CORS preflight, which only allowed origins pass."""
    if not x_requested_with:
        raise PermissionDenied("Missing X-Requested-With header")


def _signed_in(response: Response, user: User) -> dict:
    access, refresh = sessions.start(user.username)
    _set_cookie(response, refresh)
    response.headers.update(_no_store)
    return {"token": access, "expires_in": get_settings().access_token_minutes * 60, "user": user.to_dict()}


# ------------------------------------------------------------------ sessions
@router.post("/login", response_model=LoginResponse, summary="Sign in", dependencies=[Depends(ratelimit.limit_login)])
def login(body: LoginRequest, response: Response):
    if _password_mode():
        ratelimit.check(f"login-user:{body.username.lower()}", get_settings().rate_limit_login_user_per_min)
    return _signed_in(response, authenticate(body.username, body.password))


@router.post("/demo", response_model=LoginResponse, summary="Open a restricted demo session, if enabled",
             dependencies=[Depends(ratelimit.limit_login)])
def demo(response: Response):
    # every visitor gets a name of their own, so demo users never share a history
    user = find_user(f"{GUEST_PREFIX}{secrets.token_hex(8)}") if _password_mode() else None
    if user is None:
        raise NotFoundError("Demo access is not enabled")
    return _signed_in(response, user)


@router.post("/refresh", response_model=LoginResponse, summary="Renew the access token with the session cookie",
             dependencies=[Depends(_browser_client)])
def refresh(response: Response, token: str | None = Cookie(default=None, alias=COOKIE)):
    if not token:
        raise AuthenticationFailed("Not signed in")
    user, access, new = sessions.refresh(token)
    if new:
        _set_cookie(response, new)
    response.headers.update(_no_store)
    return {"token": access, "expires_in": get_settings().access_token_minutes * 60, "user": user.to_dict()}


@router.post("/logout", status_code=204, summary="End this session", dependencies=[Depends(_browser_client)])
def logout(response: Response, token: str | None = Cookie(default=None, alias=COOKIE),
           authorization: str | None = Header(default=None)):
    if token:
        sessions.revoke_by_refresh_token(token)
    if authorization:
        try:
            sessions.revoke(session_user(authorization).session_id or "")
        except AuthenticationFailed:
            pass  # already expired
    response.delete_cookie(COOKIE, **_cookie_options())


@router.get("/config", summary="How users sign in to this server")
def config():
    password = _password_mode()
    return {"mode": get_settings().resolved_auth_mode, "demo_access": password and auth_settings()["demo_access"],
            "password_reset": mailer.delivery_mode() if password else None}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(session_user)):
    return user.to_dict()


@router.get("/users", response_model=list[UserOut], summary="Demo accounts (empty in password mode)")
def users():
    return [] if _password_mode() else [u.to_dict() for u in DEMO_USERS.values()]


# ------------------------------------------------------------------ passwords
@router.post("/change-password", status_code=204, summary="Change your own password; signs out your other sessions")
def change_password(body: PasswordChange, db: Session = Depends(get_db), user: User = Depends(session_user)):
    _require_password_mode()
    ratelimit.check(f"password:{user.username}", get_settings().rate_limit_login_user_per_min)
    a = db.get(UserAccount, user.username)
    if a is None:
        raise PermissionDenied("Demo sessions have no password")
    if not check_password(body.current_password, a.password_hash):
        raise ValidationFailed("The current password is not correct")
    if body.new_password == body.current_password:
        raise ValidationFailed("Choose a password that differs from the current one")
    check_password_strength(body.new_password, a.username, a.email or "", a.display_name)
    a.password_hash, a.must_change_password = hash_password(body.new_password), False
    sessions.revoke_all(db, a.username, keep=user.session_id)


def _reset_link(token: str) -> str:
    # in the fragment: browsers never send it to a server, so it stays out of logs
    return f"{get_settings().app_url.rstrip('/')}/reset-password#token={token}"


def _send_reset(email: str) -> None:
    with session_scope() as db:
        a = db.query(UserAccount).filter(UserAccount.email == email, UserAccount.active).first()
        if a is None:
            return
        minutes = get_settings().reset_token_minutes
        link = _reset_link(sessions.create_reset_token(db, a.username, minutes=minutes))
    mailer.send(email, "Reset your SOPhia password",
                f"Someone asked to reset the password of your SOPhia account.\n\nOpen this link within {minutes} minutes "
                f"to choose a new one:\n{link}\n\nIf this was not you, ignore this message. Your password stays the same.")


@router.post("/forgot-password", status_code=202, summary="Request a reset link")
def forgot_password(body: ForgotPassword, request: Request, background: BackgroundTasks):
    _require_password_mode()
    limit = get_settings().rate_limit_reset_per_min
    ratelimit.check(f"reset-ip:{request.client.host if request.client else 'unknown'}", limit)
    ratelimit.check(f"reset-mail:{body.email}", limit)
    if mailer.delivery_mode() != "admin":
        # after the response, so its timing does not reveal whether the account exists
        background.add_task(_send_reset, body.email)
    return {"message": "If an account uses this address, a reset link is on its way."}


@router.post("/reset-password", status_code=204, summary="Choose a new password with a reset link")
def reset_password(body: ResetPassword, request: Request):
    _require_password_mode()
    ratelimit.check(f"reset-use:{request.client.host if request.client else 'unknown'}", get_settings().rate_limit_login_user_per_min)
    sessions.reset_password(body.token, body.new_password)


# ------------------------------------------------------------------- accounts
def _get_account(db: Session, username: str) -> UserAccount:
    _require_password_mode()
    a = db.get(UserAccount, username)
    if a is None:
        raise NotFoundError("Account not found")
    return a


def _check_email_free(db: Session, email: str, username: str) -> None:
    # user names are accepted at sign-in too, so an address must not equal another account's name
    clash = db.scalar(select(UserAccount).where(or_(UserAccount.email == email, func.lower(UserAccount.username) == email),
                                                UserAccount.username != username))
    if clash is not None:
        raise Conflict("An account with this email address already exists")


@router.get("/accounts", response_model=list[AccountOut], summary="Accounts (admin, password mode)")
def accounts(q: str | None = Query(default=None, max_length=100), department: Department | None = None,
             status: Literal["active", "inactive"] | None = None,
             db: Session = Depends(get_db), user: User = Depends(require_admin)):
    _require_password_mode()
    stmt = select(UserAccount).order_by(UserAccount.display_name)
    if department:
        stmt = stmt.where(UserAccount.department == department)
    if status:
        stmt = stmt.where(UserAccount.active == (status == "active"))
    if q and q.strip():
        needle = q.strip().lower()
        stmt = stmt.where(or_(*(func.lower(c).contains(needle, autoescape=True)
                                for c in (UserAccount.display_name, UserAccount.email, UserAccount.username))))
    return list(db.scalars(stmt))


@router.post("/accounts", response_model=AccountOut, status_code=201, summary="Create an account (admin, password mode)")
def create_account(body: AccountCreate, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    _require_password_mode()
    username = body.username or body.email
    if len(username) > 64 or username.lower().startswith(GUEST_PREFIX):
        raise ValidationFailed("Choose another user name (at most 64 characters, not starting with 'guest-')")
    if db.scalar(select(UserAccount).where(or_(func.lower(UserAccount.username) == username.lower(),
                                               UserAccount.email == username.lower()))):
        raise Conflict(f"Account '{username}' already exists")
    _check_email_free(db, body.email, username)
    check_password_strength(body.password, username, body.email, body.display_name)
    a = UserAccount(username=username, email=body.email, display_name=body.display_name, role=body.role,
                    department=body.department, departments=list(body.departments), password_hash=hash_password(body.password),
                    active=True, must_change_password=body.must_change_password)
    db.add(a)
    db.flush()
    return a


@router.patch("/accounts/{username}", response_model=AccountOut, summary="Edit, deactivate or reset an account (admin)")
def patch_account(username: str, body: AccountPatch, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    a = _get_account(db, username)
    changes = body.model_dump(exclude_none=True)
    # an administrator can only be removed by another one, so one always remains
    if username == user.username and (changes.get("active") is False or changes.get("role", "admin") != "admin"):
        raise ValidationFailed("You cannot deactivate your own account or remove your own administrator role")
    if "email" in changes:
        _check_email_free(db, changes["email"], username)
    password = changes.pop("password", None)
    for k, v in changes.items():
        setattr(a, k, v)
    if password:
        check_password_strength(password, a.username, a.email or "", a.display_name)
        a.password_hash = hash_password(password)
        a.must_change_password = username != user.username
        a.failed_logins, a.locked_until = 0, None
    if password or changes.get("active") is False:
        sessions.revoke_all(db, username, keep=user.session_id)
    db.flush()
    return a


@router.post("/accounts/{username}/reset-link", summary="One-time reset link to hand to the user (admin)")
def admin_reset_link(username: str, response: Response, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    a = _get_account(db, username)
    if not a.active:
        raise ValidationFailed("Reactivate the account first")
    response.headers.update(_no_store)
    hours = 24
    return {"link": _reset_link(sessions.create_reset_token(db, username, minutes=hours * 60)), "expires_in_hours": hours}


@router.post("/accounts/{username}/sign-out", status_code=204, summary="End all sessions of an account (admin)")
def sign_out_account(username: str, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    sessions.revoke_all(db, _get_account(db, username).username, keep=user.session_id)


# ------------------------------------------------------------------- settings
@router.get("/settings", summary="Sign-in settings (admin)")
def get_auth_settings(user: User = Depends(require_admin)):
    s = get_settings()
    return auth_settings() | {"departments": list(DEPARTMENTS), "access_token_minutes": s.access_token_minutes,
                              "lockout_minutes": s.lockout_minutes, "password_reset": mailer.delivery_mode()}


@router.patch("/settings", summary="Change sign-in settings (admin)")
def patch_auth_settings(body: AuthSettingsPatch, user: User = Depends(require_admin)):
    update_auth_settings(body.model_dump(exclude_none=True))
    return get_auth_settings(user)
