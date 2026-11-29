"""Notice admin API (Phase 14 Step 1).

- ``POST`` / ``GET`` / ``PATCH`` / ``DELETE /api/v1/notices``.
- Publishing lifecycle: ``draft -> published -> archived``;
  a draft may also be archived directly. ``archived`` is
  terminal — further status changes are rejected (409).
- ``is_pinned`` puts an urgent notice first in the list.
- A PDF attachment (max 10 MB, PDF only) is uploaded with
  ``POST /notices/{id}/attachment`` and served publicly at
  ``/api/v1/public/files/notices/{id}/{filename}``.
- Every change is audited with field-level old -> new values.
"""

import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.api.v1.events import _json_value
from app.core.audit import record_audit
from app.db.models.content import ContentStatus, Notice
from app.db.models.identity import User
from app.db.session import get_db

router = APIRouter(prefix="/notices", tags=["notices"])

ALLOWED_TRANSITIONS = {
    ContentStatus.DRAFT: {ContentStatus.PUBLISHED, ContentStatus.ARCHIVED},
    ContentStatus.PUBLISHED: {ContentStatus.ARCHIVED},
    ContentStatus.ARCHIVED: set(),
}
UPLOADS_ROOT = Path(__file__).resolve().parents[3] / "uploads" / "notices"
MAX_PDF_BYTES = 10 * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf"}


class NoticeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    title_bn: str | None = Field(default=None, max_length=200)
    body: str = Field(min_length=1)
    body_bn: str | None = None
    category: str | None = Field(default=None, max_length=100)
    is_pinned: bool = False


class NoticeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    title_bn: str | None = Field(default=None, max_length=200)
    body: str | None = Field(default=None, min_length=1)
    body_bn: str | None = None
    category: str | None = Field(default=None, max_length=100)
    is_pinned: bool | None = None
    status: ContentStatus | None = None


def _notice_out(notice: Notice, detail: bool = False) -> dict:
    body = {
        "id": str(notice.id),
        "title": notice.title,
        "title_bn": notice.title_bn,
        "status": notice.status.value,
        "is_pinned": notice.is_pinned,
        "category": notice.category,
        "published_at": (
            notice.published_at.isoformat() if notice.published_at else None
        ),
        "pdf_url": notice.pdf_url,
    }
    if detail:
        body["body"] = notice.body
        body["body_bn"] = notice.body_bn
        body["created_by_id"] = (
            str(notice.created_by_id) if notice.created_by_id else None
        )
    return body


def _get_notice_or_404(db: Session, notice_id: uuid.UUID) -> Notice:
    notice = db.get(Notice, notice_id)
    if notice is None:
        raise HTTPException(status_code=404, detail="Notice not found.")
    return notice


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


@router.post("", status_code=201)
def create_notice(
    request: Request,
    payload: NoticeCreate,
    current_user: User = Depends(require_permission("notices.create")),
    db: Session = Depends(get_db),
):
    notice = Notice(
        title=payload.title.strip(),
        title_bn=_clean(payload.title_bn),
        body=payload.body.strip(),
        body_bn=_clean(payload.body_bn),
        category=_clean(payload.category),
        is_pinned=payload.is_pinned,
        status=ContentStatus.DRAFT,
        created_by_id=current_user.id,
    )
    db.add(notice)
    db.flush()
    record_audit(
        db,
        "notices.created",
        user_id=current_user.id,
        resource_type="notice",
        resource_id=notice.id,
        details={
            "title": notice.title,
            "status": ContentStatus.DRAFT.value,
            "is_pinned": notice.is_pinned,
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(notice)
    return _notice_out(notice, detail=True)


@router.get("")
def list_notices(
    status: ContentStatus | None = Query(default=None),
    category: str | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_permission("notices.view")),
    db: Session = Depends(get_db),
):
    query = db.query(Notice)
    if status is not None:
        query = query.filter(Notice.status == status)
    if category is not None:
        query = query.filter(Notice.category == category)
    if q:
        query = query.filter(Notice.title.ilike(f"%{q}%"))
    total = query.count()
    rows = (
        query.order_by(
            Notice.is_pinned.desc(),
            Notice.published_at.desc().nulls_last(),
            Notice.created_at.desc(),
        )
        .limit(limit)
        .offset(offset)
        .all()
    )
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [_notice_out(row) for row in rows],
    }


@router.get("/{notice_id}")
def get_notice(
    notice_id: uuid.UUID,
    current_user: User = Depends(require_permission("notices.view")),
    db: Session = Depends(get_db),
):
    return _notice_out(_get_notice_or_404(db, notice_id), detail=True)


@router.patch("/{notice_id}")
def update_notice(
    request: Request,
    notice_id: uuid.UUID,
    payload: NoticeUpdate,
    current_user: User = Depends(require_permission("notices.edit")),
    db: Session = Depends(get_db),
):
    notice = _get_notice_or_404(db, notice_id)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=400, detail="No changes provided.")
    if "status" in changes:
        new_status = changes["status"]
        if new_status not in ALLOWED_TRANSITIONS[notice.status]:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Cannot move a notice from {notice.status.value} "
                    f"to {new_status.value}."
                ),
            )
    changed = []
    for field in ("title", "title_bn", "body", "body_bn", "category"):
        if field in changes:
            new_value = _clean(changes[field])
            old_value = getattr(notice, field)
            if new_value != old_value:
                changed.append(
                    {
                        "field": field,
                        "old_value": _json_value(old_value),
                        "new_value": _json_value(new_value),
                    }
                )
                setattr(notice, field, new_value)
    if "is_pinned" in changes and changes["is_pinned"] != notice.is_pinned:
        changed.append(
            {
                "field": "is_pinned",
                "old_value": notice.is_pinned,
                "new_value": changes["is_pinned"],
            }
        )
        notice.is_pinned = changes["is_pinned"]
    if "status" in changes:
        new_status = changes["status"]
        changed.append(
            {
                "field": "status",
                "old_value": notice.status.value,
                "new_value": new_status.value,
            }
        )
        notice.status = new_status
        if new_status == ContentStatus.PUBLISHED and not notice.published_at:
            notice.published_at = datetime.now(timezone.utc)
    record_audit(
        db,
        "notices.updated",
        user_id=current_user.id,
        resource_type="notice",
        resource_id=notice.id,
        details={
            "title": notice.title,
            "changed": changed,
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(notice)
    return _notice_out(notice, detail=True)


@router.delete("/{notice_id}")
def delete_notice(
    request: Request,
    notice_id: uuid.UUID,
    current_user: User = Depends(require_permission("notices.edit")),
    db: Session = Depends(get_db),
):
    notice = _get_notice_or_404(db, notice_id)
    if notice.status == ContentStatus.PUBLISHED:
        raise HTTPException(
            status_code=409,
            detail="A published notice must be archived before deleting.",
        )
    if notice.pdf_url:
        old_path = UPLOADS_ROOT / notice_id.hex / Path(notice.pdf_url).name
        if old_path.is_file():
            old_path.unlink()
    record_audit(
        db,
        "notices.deleted",
        user_id=current_user.id,
        resource_type="notice",
        resource_id=notice.id,
        details={
            "title": notice.title,
            "status": notice.status.value,
        },
        ip_address=request.client.host if request.client else None,
    )
    db.delete(notice)
    db.commit()
    return {"deleted": True, "id": str(notice.id)}


@router.post("/{notice_id}/attachment", status_code=201)
async def upload_attachment(
    request: Request,
    notice_id: uuid.UUID,
    file: UploadFile = File(...),
    current_user: User = Depends(require_permission("notices.edit")),
    db: Session = Depends(get_db),
):
    """Upload (or replace) the notice PDF (max 10 MB, PDF only)."""
    notice = _get_notice_or_404(db, notice_id)
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Only PDF files are allowed.")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="The file is empty.")
    if len(content) > MAX_PDF_BYTES:
        raise HTTPException(status_code=413, detail="The PDF must be 10 MB or smaller.")
    folder = UPLOADS_ROOT / notice_id.hex
    folder.mkdir(parents=True, exist_ok=True)
    # Remove a previous attachment first (one PDF per notice).
    for old in folder.glob("*.pdf"):
        old.unlink()
    filename = f"{uuid.uuid4().hex}.pdf"
    (folder / filename).write_bytes(content)
    notice.pdf_url = f"/api/v1/public/files/notices/{notice_id}/{filename}"
    record_audit(
        db,
        "notices.attachment_uploaded",
        user_id=current_user.id,
        resource_type="notice",
        resource_id=notice.id,
        details={
            "title": notice.title,
            "filename": file.filename,
            "file_size": len(content),
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(notice)
    return _notice_out(notice, detail=True)


def public_file_path(notice_id: uuid.UUID, filename: str) -> Path | None:
    """Resolved path of a public notice PDF, or None if unsafe."""
    if "/" in filename or "\\" in filename or filename.startswith("."):
        return None
    path = (UPLOADS_ROOT / notice_id.hex / filename).resolve()
    if not str(path).startswith(str(UPLOADS_ROOT.resolve())):
        return None
    return path if path.is_file() else None


def serve_public_file(notice_id: uuid.UUID, filename: str) -> FileResponse:
    path = public_file_path(notice_id, filename)
    if path is None:
        raise HTTPException(status_code=404, detail="File not found.")
    return FileResponse(path, media_type="application/pdf")
