from __future__ import annotations

from fastapi import Depends, Header

from app.core.errors import AuthenticationFailed, PermissionDenied
from app.core.security import User, verify_token


def current_user(authorization: str | None = Header(default=None)) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise AuthenticationFailed("Missing bearer token")
    return verify_token(authorization.split(" ", 1)[1].strip())


def optional_user(authorization: str | None = Header(default=None)) -> User | None:
    """For endpoints that are public but show more to signed-in users."""
    try:
        return current_user(authorization)
    except AuthenticationFailed:
        return None


def require_admin(user: User = Depends(current_user)) -> User:
    if not user.is_admin:
        raise PermissionDenied("Administrator role required")
    return user


def require_technical(user: User = Depends(current_user)) -> User:
    if not user.is_technical:
        raise PermissionDenied("Administrator or developer role required")
    return user
