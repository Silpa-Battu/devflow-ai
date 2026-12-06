"""Simple per-visitor rate limit for expensive actions (repo downloads, analyses).

In-memory, so it resets when the server restarts. Enough to stop one visitor from
overloading a small public demo server.
"""
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

from app.core.config import get_settings

_hits = defaultdict(deque)
_lock = threading.Lock()


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:                                     # behind the hosting provider's proxy
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def rate_limited(request: Request) -> None:
    limit = get_settings().rate_limit_per_hour
    if limit <= 0:
        return
    now = time.monotonic()
    key = _client_ip(request)
    with _lock:
        hits = _hits[key]
        while hits and now - hits[0] > 3600:
            hits.popleft()
        if len(hits) >= limit:
            raise HTTPException(status_code=429,
                                detail=f"Demo limit reached ({limit} analyses per hour). Try again later, "
                                       "or run DevFlow AI locally for unlimited use.")
        hits.append(now)


def reset() -> None:
    with _lock:
        _hits.clear()
