"""Current-user dependency (Phase 8 Step 1).

Reads the JWT access token from the ``access_token`` httpOnly cookie
(browser clients) or from an ``Authorization: Bearer`` header (API
clients and tests), verifies it, and loads the user. Raises 401
when the token is missing, invalid, expired, or the user is
inactive.
"""

from fastapi import Depends, Request
from fastapi.exceptions import HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import decode_access_token
from app.db.models.identity import User
from app.db.session import get_db

settings = get_settings()


def _token_from_request(request: Request) -> str | None:
    """Access token from cookie first, then Bearer header."""
    token = request.cookies.get("access_token")
    if token:
        return token
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return None


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Return the authenticated user, or raise 401."""
    token = _token_from_request(request)
    payload = decode_access_token(token, settings) if token else None
    if payload is None:
        raise HTTPException(status_code=401, detail="Not authenticated.")
    user = db.query(User).filter(User.id == payload.get("sub")).first()
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Not authenticated.")
    return user
