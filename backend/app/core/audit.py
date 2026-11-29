"""Audit helper (Phase 8 Step 1).

Auth events are written to ``audit_logs`` (Phase 7 model). The
function only adds the row — the caller commits, so the audit row
and the state change it describes commit together.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.db.models.audit import AuditLog


def record_audit(
    db: Session,
    action: str,
    user_id: uuid.UUID | None = None,
    resource_type: str = "auth",
    resource_id: uuid.UUID | None = None,
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
) -> AuditLog:
    """Add an audit row (no commit — the caller commits)."""
    row = AuditLog(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details,
        ip_address=ip_address,
    )
    db.add(row)
    db.flush()
    return row
