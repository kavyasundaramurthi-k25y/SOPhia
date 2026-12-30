from __future__ import annotations

from fastapi import Depends, Header

from app.core.errors import AuthenticationFailed, PasswordChangeRequired, PermissionDenied
from app.core.security import User
from app.core.sessions import verify_access_token


def session_user(authorization: str | None = Header(default=None)) -> User:
    """Any signed-in user, also one who still has to choose a new password.
    Only for the endpoints needed to do that."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise AuthenticationFailed("Missing bearer token")
    return verify_access_token(authorization.split(" ", 1)[1].strip())


def current_user(user: User = Depends(session_user)) -> User:
    if user.must_change_password:
        raise PasswordChangeRequired("Choose a new password before you continue")
    return user


def optional_user(authorization: str | None = Header(default=None)) -> User | None:
    """For endpoints that are public but show more to signed-in users."""
    try:
        return current_user(session_user(authorization))
    except (AuthenticationFailed, PasswordChangeRequired):
        return None


def require_admin(user: User = Depends(current_user)) -> User:
    if not user.is_admin:
        raise PermissionDenied("Administrator role required")
    return user


def require_technical(user: User = Depends(current_user)) -> User:
    if not user.is_technical:
        raise PermissionDenied("Administrator or developer role required")
    return user
