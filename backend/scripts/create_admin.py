"""Create an admin user (Phase 8 Step 3).

Creates a login account and assigns it a role (default
``super_admin``). There is no public registration endpoint, so this
script is the way admin accounts come into being.

Idempotent: running it twice for the same email creates no
duplicate and never crashes — the second run only makes sure the
role is attached and leaves the password untouched.

The password is NEVER taken from a command-line argument (it would
show up in shell history and process listings) and is NEVER logged
or printed. It comes from the ``SDA_ADMIN_PASSWORD`` environment
variable (non-interactive runs) or from an interactive hidden
prompt:

    SDA_ADMIN_PASSWORD='...' .venv/bin/python -m scripts.create_admin \\
        --email admin@example.invalid --full-name "Admin Name"

Run from ``backend/`` after ``alembic upgrade head`` and the seed —
the role must already exist. For the hosted database, run it with
the Neon URL as an override, the same way as the seed:

    DATABASE_URL="$NEON_DATABASE_URL" SDA_ADMIN_PASSWORD='...' \\
        .venv/bin/python -m scripts.create_admin --email ... --full-name ...
"""

from __future__ import annotations

import argparse
import getpass
import logging
import os
import sys

from sqlalchemy.orm import Session

from app.core.audit import record_audit
from app.core.security import hash_password
from app.db.models.access import Role, UserRole
from app.db.models.identity import User
from app.db.session import SessionLocal

logger = logging.getLogger("sda.create_admin")

MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 72


def _read_password(email: str) -> str:
    """Read the password from the env var or a hidden prompt."""
    password = os.environ.get("SDA_ADMIN_PASSWORD")
    if password:
        return password
    return getpass.getpass(f"Password for {email}: ")


def create_admin(session: Session, email: str, full_name: str, role_name: str) -> dict:
    """Create (or ensure) an admin user. Returns what happened."""
    email = email.strip().lower()
    role = session.query(Role).filter_by(name=role_name).one_or_none()
    if role is None:
        raise ValueError(
            f"Role '{role_name}' does not exist — run the seed first."
        )
    user = session.query(User).filter_by(email=email).one_or_none()
    created = False
    if user is None:
        password = _read_password(email)
        if len(password) < MIN_PASSWORD_LENGTH:
            raise ValueError(
                f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
            )
        if len(password) > MAX_PASSWORD_LENGTH:
            raise ValueError(
                f"Password must be at most {MAX_PASSWORD_LENGTH} characters."
            )
        user = User(
            email=email,
            password_hash=hash_password(password),
            full_name=full_name,
        )
        session.add(user)
        session.flush()
        created = True
    assignment = (
        session.query(UserRole)
        .filter_by(user_id=user.id, role_id=role.id)
        .one_or_none()
    )
    if assignment is None:
        session.add(UserRole(user_id=user.id, role_id=role.id))
        session.flush()
    record_audit(
        session,
        "admin.user_created" if created else "admin.user_ensured",
        user_id=user.id,
        resource_type="users",
        resource_id=user.id,
        details={"role": role_name, "created": created},
    )
    session.commit()
    return {"email": email, "role": role_name, "created": created}


def main() -> int:
    """Entry point: ``python -m scripts.create_admin`` from backend/."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    parser = argparse.ArgumentParser(description="Create an admin user.")
    parser.add_argument("--email", required=True, help="Login email.")
    parser.add_argument("--full-name", required=True, help="Full name.")
    parser.add_argument(
        "--role", default="super_admin", help="Role to assign (default: super_admin)."
    )
    args = parser.parse_args()
    session = SessionLocal()
    try:
        result = create_admin(session, args.email, args.full_name, args.role)
    except ValueError as exc:
        logger.error("%s", exc)
        return 2
    finally:
        session.close()
    if result["created"]:
        logger.info(
            "Created admin user %s with role %s.",
            result["email"],
            result["role"],
        )
    else:
        logger.info(
            "Admin user %s already exists; role %s ensured, password unchanged.",
            result["email"],
            result["role"],
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
