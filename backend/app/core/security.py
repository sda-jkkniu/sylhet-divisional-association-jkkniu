"""Password hashing and JWT helpers (Phase 8 Step 1).

- Passwords: bcrypt, cost 12 (Phase 2 decision). Plain passwords are
  never stored or logged.
- Access tokens: JWT (HS256), 8 hours, type "access".
- Refresh tokens: opaque random strings; only their SHA-256 hash is
  stored in the database, so a stolen database dump cannot be used
  to mint new access tokens.
"""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.core.config import Settings

BCRYPT_COST = 12
REFRESH_TOKEN_BYTES = 48


def hash_password(plain_password: str) -> str:
    """Hash a password with bcrypt (cost 12)."""
    return bcrypt.hashpw(
        plain_password.encode("utf-8"), bcrypt.gensalt(rounds=BCRYPT_COST)
    ).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Check a password against its bcrypt hash."""
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"), password_hash.encode("utf-8")
        )
    except (ValueError, TypeError):
        return False


def create_access_token(user_id, settings: Settings) -> str:
    """Create a short-lived JWT access token for a user id."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm="HS256")


def decode_access_token(token: str, settings: Settings) -> dict | None:
    """Decode and verify a JWT access token; None when invalid/expired."""
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    if payload.get("type") != "access":
        return None
    return payload


def new_refresh_token() -> str:
    """Generate a new opaque refresh token (returned to the client)."""
    return secrets.token_urlsafe(REFRESH_TOKEN_BYTES)


def hash_token(token: str) -> str:
    """SHA-256 hash of an opaque token — what is stored in the DB."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_refresh_token(token: str) -> str:
    """SHA-256 hash of a refresh token — what is stored in the DB."""
    return hash_token(token)
