"""Tiny in-memory rate limiter for public endpoints.

One dict, one lock: ``key -> [timestamps]``. A sliding window
keeps at most ``limit`` hits per ``window_seconds``; anything more
answers 429. This is per-process by design.

Limitations (Batch 1, documented by owner decision — no Redis, no
new table): counters reset on every restart/deploy, and they are
NOT shared across instances. On Render's free plan the service
runs a single instance, so this is correct for the MVP; if the
service ever scales to several instances, a shared store (Redis
or a database table) becomes necessary. The limiter also trusts
``request.client.host`` — which is only the real client IP once
Uvicorn runs with --proxy-headers and a trusted proxy list (see
backend/Dockerfile, Batch 1).

Tests reset the store between cases via :func:`reset_rate_limits`.
"""

import threading
import time

from fastapi import HTTPException

_store: dict[str, list[float]] = {}
_lock = threading.Lock()


def check_rate_limit(key: str, limit: int, window_seconds: int) -> None:
    """Raise 429 when ``key`` exceeded ``limit`` hits in the window."""
    now = time.monotonic()
    with _lock:
        hits = [t for t in _store.get(key, []) if now - t < window_seconds]
        if len(hits) >= limit:
            raise HTTPException(
                status_code=429,
                detail="Too many requests. Please try again later.",
            )
        hits.append(now)
        _store[key] = hits


def reset_rate_limits() -> None:
    """Clear all counters (tests only)."""
    with _lock:
        _store.clear()
