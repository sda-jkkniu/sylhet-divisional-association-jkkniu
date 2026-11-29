"""Tests for the root and Health Check endpoints (Phase 6 D7)."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_returns_running_message():
    response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["message"] == "Sylhet Divisional Association API is running."
    assert body["docs"] == "/docs"


def test_health_reports_connected_database():
    # PostgreSQL is running in the Cloud Workspace for these tests.
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"]["status"] == "connected"


def test_health_reports_degraded_when_database_is_down(monkeypatch):
    def fake_check():
        return {
            "status": "unavailable",
            "detail": "connection refused (simulated outage)",
        }

    monkeypatch.setattr("app.api.v1.health.check_database", fake_check)
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "degraded"
    assert body["database"]["status"] == "unavailable"
    assert "simulated outage" in body["database"]["detail"]


def test_unknown_route_uses_standard_error_format():
    response = client.get("/api/v1/nope")
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "not_found"
    assert body["error"]["message"] == "Not Found"
    assert body["error"]["details"] is None


def test_future_routers_require_login():
    """Placeholder routers are gated by RBAC (Phase 8 Step 2).

    Unauthenticated requests get 401. A logged-in user with the
    matching ``*.view`` permission reaches the placeholder, which
    answers 501 — that path is covered in test_auth.py.
    """
    for path in [
        "/api/v1/students",
        "/api/v1/memberships",
        "/api/v1/committees",
    ]:
        response = client.get(path)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "unauthorized"
