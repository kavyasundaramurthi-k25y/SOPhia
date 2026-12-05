"""In-process request metrics (real measurements, reset on restart)."""

from __future__ import annotations

import threading
import time
from collections import deque

_lock = threading.Lock()
_samples: deque = deque(maxlen=2000)  # (timestamp, path, status, ms)
STARTED_AT = time.time()


def record(path: str, status: int, ms: float) -> None:
    with _lock:
        _samples.append((time.time(), path, status, ms))


def snapshot() -> dict:
    with _lock:
        data = list(_samples)
    by_route: dict[str, list[float]] = {}
    errors = 0
    for _, path, status, ms in data:
        by_route.setdefault(path, []).append(ms)
        if status >= 500:
            errors += 1

    def pct(v: list[float], p: float) -> float:
        s = sorted(v)
        return round(s[min(len(s) - 1, int(round(p / 100 * (len(s) - 1))))], 1) if s else 0.0

    return {
        "uptime_s": round(time.time() - STARTED_AT, 1),
        "requests": len(data),
        "server_errors": errors,
        "routes": {
            r: {"count": len(v), "mean_ms": round(sum(v) / len(v), 1), "p50_ms": pct(v, 50), "p95_ms": pct(v, 95)}
            for r, v in sorted(by_route.items(), key=lambda kv: -len(kv[1]))[:15]
        },
    }
