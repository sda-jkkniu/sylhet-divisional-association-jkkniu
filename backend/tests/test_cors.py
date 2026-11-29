"""Tests for CORS behaviour (Phase 6 D7)."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

ALLOWED_ORIGIN = "http://localhost:3000"
BLOCKED_ORIGIN = "https://evil.example.com"


def test_preflight_from_allowed_origin_is_accepted():
    response = client.options(
        "/api/v1/health",
        headers={
            "Origin": ALLOWED_ORIGIN,
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGIN


def test_preflight_from_blocked_origin_gets_no_allow_header():
    response = client.options(
        "/api/v1/health",
        headers={
            "Origin": BLOCKED_ORIGIN,
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in response.headers


def test_actual_request_from_allowed_origin_carries_allow_header():
    response = client.get("/api/v1/health", headers={"Origin": ALLOWED_ORIGIN})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGIN
