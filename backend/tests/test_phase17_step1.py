"""Tests for Phase 17 Step 1 — production config, Cloudinary
storage abstraction and Resend email (all local-mode behaviour).

Cloudinary/Resend are exercised with mocked HTTP calls, never a
real account: production credentials do not exist yet (the Founder
creates them in Render/Cloudinary/Resend). The live end-to-end
check happens at the production deploy in Step 3.
"""

import hashlib
import uuid

import httpx
import pytest
from pydantic import ValidationError

from app.core import email as email_module
from app.core import uploads as uploads_module
from app.core.config import Settings
from app.core.email import approval_email, password_reset_email, send_email
from app.core.uploads import (
    _cloudinary_signature,
    delete_upload,
    resolve_upload,
    save_upload,
    signed_private_url,
    stored_url,
)

LONG_SECRET = "a" * 64


def test_production_rejects_dummy_jwt_secret():
    with pytest.raises(ValidationError):
        Settings(environment="production", jwt_secret_key="change-me-in-production")


def test_production_rejects_short_jwt_secret():
    with pytest.raises(ValidationError):
        Settings(
            environment="production",
            jwt_secret_key="too-short",
            allowed_origins=["https://example.org"],
        )


def test_production_rejects_localhost_only_origins():
    with pytest.raises(ValidationError):
        Settings(
            environment="production",
            jwt_secret_key=LONG_SECRET,
            allowed_origins=["http://localhost:3000"],
        )


def test_production_accepts_strong_secret_and_https_origin():
    settings = Settings(
        environment="production",
        jwt_secret_key=LONG_SECRET,
        allowed_origins=["https://sylhet-divisional-association-jkkni.vercel.app"],
    )
    assert settings.environment == "production"
    assert not settings.cloudinary_configured
    assert not settings.resend_configured


def test_development_allows_dummy_secret():
    settings = Settings(environment="development")
    assert settings.environment == "development"


def test_configured_flags_need_all_values():
    settings = Settings(
        cloudinary_cloud_name="demo",
        cloudinary_api_key="key",
        cloudinary_api_secret="secret",
        resend_api_key="re_123",
    )
    assert settings.cloudinary_configured
    assert settings.resend_configured
    partial = Settings(cloudinary_cloud_name="demo", cloudinary_api_key="key")
    assert not partial.cloudinary_configured


def test_cloudinary_signature_known_vector():
    # SHA-1 of sorted "k=v" pairs joined with "&", secret appended.
    assert (
        _cloudinary_signature({"public_id": "x", "timestamp": "123"}, "abcd")
        == hashlib.sha1(b"public_id=x&timestamp=123abcd").hexdigest()
    )
    assert (
        _cloudinary_signature({"public_id": "x", "timestamp": "123"}, "abcd")
        == "3d544fd7536214e693fcce42005baeab21bcd620"
    )


def test_local_save_url_delete_round_trip(monkeypatch, tmp_path):
    monkeypatch.setattr(uploads_module, "UPLOADS_ROOT", tmp_path / "uploads")
    owner = uuid.uuid4()
    ref = save_upload("news", owner, b"fake-image", ".jpg")
    assert ref.endswith(".jpg")
    assert stored_url("news", owner, ref) == f"/api/v1/public/files/news/{owner}/{ref}"
    assert resolve_upload("news", owner, ref) is not None
    assert resolve_upload("news", owner, "../escape.jpg") is None
    delete_upload("news", owner, ref)
    assert resolve_upload("news", owner, ref) is None


def test_signed_private_url_none_without_cloudinary():
    assert signed_private_url("uploads/memberships/x/file.pdf", ".pdf") is None


class _FakeSettings:
    cloudinary_cloud_name = "demo-cloud"
    cloudinary_api_key = "key123"
    cloudinary_api_secret = "secret456"
    resend_api_key = "re_test123"
    email_from = "SDA JKKNIU <onboarding@resend.dev>"
    frontend_url = "https://example.org"

    @property
    def cloudinary_configured(self):
        return True

    @property
    def resend_configured(self):
        return True


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


def _cloud_settings(monkeypatch, module):
    monkeypatch.setattr(module, "get_settings", lambda: _FakeSettings())


def test_cloud_save_returns_secure_url(monkeypatch):
    _cloud_settings(monkeypatch, uploads_module)
    calls = []

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        return _FakeResponse(
            {
                "secure_url": "https://res.cloudinary.com/demo-cloud/image/upload/sda_news_x.jpg"
            }
        )

    monkeypatch.setattr(
        uploads_module,
        "httpx",
        type("H", (), {"post": staticmethod(fake_post), "HTTPError": httpx.HTTPError}),
    )
    ref = save_upload("news", uuid.uuid4(), b"fake-image", ".jpg")
    assert ref == ("https://res.cloudinary.com/demo-cloud/image/upload/sda_news_x.jpg")
    assert stored_url("news", uuid.uuid4(), ref) == ref
    assert "api.cloudinary.com" in calls[0][0]
    assert calls[0][1]["data"]["type"] == "upload"


def test_cloud_private_save_uses_private_type(monkeypatch):
    _cloud_settings(monkeypatch, uploads_module)
    calls = []

    def fake_post(url, **kwargs):
        calls.append(kwargs["data"])
        return _FakeResponse(
            {
                "secure_url": (
                    "https://res.cloudinary.com/demo-cloud/raw/upload/sda_x.pdf"
                )
            }
        )

    monkeypatch.setattr(
        uploads_module,
        "httpx",
        type("H", (), {"post": staticmethod(fake_post), "HTTPError": httpx.HTTPError}),
    )
    save_upload("memberships", uuid.uuid4(), b"%PDF fake", ".pdf", private=True)
    assert calls[0]["type"] == "private"


def test_cloud_signed_private_url_has_expiring_signature(monkeypatch):
    _cloud_settings(monkeypatch, uploads_module)
    url = signed_private_url(
        "https://res.cloudinary.com/demo-cloud/raw/upload/sda_memberships_abc.pdf",
        ".pdf",
    )
    assert url is not None
    assert url.startswith("https://api.cloudinary.com/v1_1/demo-cloud/raw/download?")
    assert "expires_at=" in url and "signature=" in url and "type=private" in url
    # The signature recomputes from the URL's own parameters.
    query = dict(part.split("=", 1) for part in url.split("?", 1)[1].split("&"))
    signed = {k: v for k, v in query.items() if k not in ("api_key", "signature")}
    assert query["signature"] == _cloudinary_signature(signed, "secret456")


def test_cloud_upload_failure_is_502(monkeypatch):
    _cloud_settings(monkeypatch, uploads_module)

    def failing_post(url, **kwargs):
        raise httpx.ConnectError("down", request=None)

    monkeypatch.setattr(
        uploads_module,
        "httpx",
        type(
            "H",
            (),
            {"post": staticmethod(failing_post), "HTTPError": httpx.HTTPError},
        ),
    )
    with pytest.raises(Exception) as excinfo:
        save_upload("news", uuid.uuid4(), b"fake", ".jpg")
    assert excinfo.value.status_code == 502


def test_send_email_skipped_without_key():
    # The workspace .env has no RESEND_API_KEY: graceful fallback.
    assert send_email("a@example.invalid", "Hi", "<p>Hi</p>") is False


def test_send_email_posts_to_resend_when_configured(monkeypatch):
    _cloud_settings(monkeypatch, email_module)
    calls = []

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        return _FakeResponse({"id": "msg-1"})

    monkeypatch.setattr(
        email_module,
        "httpx",
        type("H", (), {"post": staticmethod(fake_post), "HTTPError": httpx.HTTPError}),
    )
    assert send_email("a@example.invalid", "Hi", "<p>Hi</p>") is True
    url, kwargs = calls[0]
    assert url == "https://api.resend.com/emails"
    assert kwargs["headers"]["Authorization"] == "Bearer re_test123"
    assert kwargs["json"]["to"] == ["a@example.invalid"]
    assert kwargs["json"]["from"] == "SDA JKKNIU <onboarding@resend.dev>"


def test_send_email_failure_returns_false(monkeypatch):
    _cloud_settings(monkeypatch, email_module)

    def failing_post(url, **kwargs):
        raise httpx.ConnectError("down", request=None)

    monkeypatch.setattr(
        email_module,
        "httpx",
        type(
            "H",
            (),
            {"post": staticmethod(failing_post), "HTTPError": httpx.HTTPError},
        ),
    )
    assert send_email("a@example.invalid", "Hi", "<p>Hi</p>") is False


def test_approval_email_template_bilingual():
    subject, html = approval_email(
        name="Rajib",
        membership_number="SDA-M-2026-0001",
        temp_password="TempPass12345678",
        login_url="https://example.org/login",
    )
    assert "SDA-M-2026-0001" in subject
    assert "TempPass12345678" in html
    assert "https://example.org/login" in html
    assert "সদস্যপদ" in html and "membership" in html.lower()


def test_password_reset_email_template_bilingual():
    subject, html = password_reset_email(
        name="Rajib", reset_url="https://example.org/reset-password?token=abc"
    )
    assert "https://example.org/reset-password?token=abc" in html
    assert "পাসওয়ার্ড রিসেট" in subject
    assert "1 hour" in html and "১ ঘণ্টা" in html
