"""Test setup (Phase 6 D7).

Makes the ``backend/`` folder importable so ``app`` can be imported
when pytest runs from this directory.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))

from app.core.rate_limit import reset_rate_limits  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    """Fresh rate-limit counters for every test (Batch 1).

    Login / forgot-password / reset-password are now rate-limited
    per IP, and every TestClient in the suite shares one client IP
    ("testclient"). Without a reset between tests, the per-IP
    buckets would fill up across modules and later logins would
    get 429s for reasons unrelated to what the test checks.
    """
    reset_rate_limits()
    yield
    reset_rate_limits()
