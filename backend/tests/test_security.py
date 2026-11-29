"""Tests for security headers and the request size limit (Phase 6 D7)."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_security_headers_are_present():
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "camera=()" in response.headers["permissions-policy"]


def test_oversized_request_is_rejected_with_standard_error():
    oversized_body = b"x" * (10 * 1024 * 1024 + 1)
    response = client.post(
        "/api/v1/health",
        content=oversized_body,
        headers={"Content-Type": "application/octet-stream"},
    )
    assert response.status_code == 413
    body = response.json()
    assert body["error"]["code"] == "payload_too_large"


def test_normal_sized_request_passes_the_size_limit():
    response = client.post(
        "/api/v1/health",
        content=b"small body",
        headers={"Content-Type": "application/octet-stream"},
    )
    # POST is not allowed on the health endpoint (405), which proves
    # the request passed the size check and reached the router.
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"
