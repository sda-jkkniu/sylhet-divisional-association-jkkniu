"""Tiny in-memory rate limiter for public endpoints.

One dict, one lock: ``key -> [timestamps]``. A sliding window
keeps at most ``limit`` hits per ``window_seconds``; anything more
answers 429. This is per-process by design — good enough for the
MVP's single-process dev server; a shared store arrives with the
production deployment (Phase 17).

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
