"""Sliding-window rate limits, kept in process memory.

SOPhia runs a single worker (embedded Qdrant and the model caches are per
process), so no shared store is needed. Behind several workers or replicas,
put the limit in the reverse proxy or back this with Redis instead.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import Depends, Request

from app.api.deps import current_user
from app.core.config import get_settings
from app.core.errors import RateLimited
from app.core.security import User

WINDOW_S = 60.0
_MAX_KEYS = 10_000
_lock = threading.Lock()
_hits: dict[str, deque] = defaultdict(deque)


def check(key: str, limit: int) -> None:
    """Record one request for ``key``; raise RateLimited above ``limit``/minute."""
    if not get_settings().rate_limit_enabled or limit <= 0:
        return
    now = time.monotonic()
    with _lock:
        if len(_hits) > _MAX_KEYS:  # drop idle keys so the table cannot grow without bound
            for k in [k for k, v in _hits.items() if not v or now - v[-1] > WINDOW_S]:
                del _hits[k]
        q = _hits[key]
        while q and now - q[0] > WINDOW_S:
            q.popleft()
        if len(q) >= limit:
            raise RateLimited("Too many requests. Please wait a moment and try again.",
                              retry_after=max(1, int(WINDOW_S - (now - q[0])) + 1))
        q.append(now)


def reset() -> None:
    with _lock:
        _hits.clear()


def limit_user(bucket: str, setting: str):
    """Dependency: at most ``settings.<setting>`` calls per user and minute."""

    def dep(user: User = Depends(current_user)) -> None:
        check(f"{bucket}:{user.username}", getattr(get_settings(), setting))

    return dep


def limit_login(request: Request) -> None:
    ip = request.client.host if request.client else "unknown"
    check(f"login-ip:{ip}", get_settings().rate_limit_login_ip_per_min)
