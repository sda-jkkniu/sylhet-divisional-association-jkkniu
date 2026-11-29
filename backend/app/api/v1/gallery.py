"""Gallery admin API (Phase 14 Step 2).

- Album CRUD: ``POST`` / ``GET`` / ``PATCH`` / ``DELETE
  /api/v1/gallery/albums``. Albums are ``draft`` or
  ``published`` (either direction is allowed).
- Media upload: ``POST /gallery/albums/{id}/media`` — photos
  (JPG/PNG/WebP, max 5 MB) and videos (MP4, max 50 MB),
  validated by the shared upload helper in ``app.core.uploads``.
- Each media row carries bilingual captions (``caption_en`` /
  ``caption_bn``), a cover flag (at most one cover per album —
  setting a new cover clears the old one) and a ``sort_order``.
- Files are served publicly at
  ``/api/v1/public/files/gallery/{album_id}/{filename}``.
- Every change is audited with field-level old -> new values.
"""

import uuid
from pathlib import Path

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.api.v1.events import _json_value
from app.core.audit import record_audit
from app.core.uploads import (
    delete_upload,
    resolve_upload,
    save_upload,
    validate_media,
)
from app.db.models.content import (
    Event,
    GalleryAlbum,
    GalleryAlbumStatus,
    GalleryMedia,
    GalleryMediaType,
)
from app.db.models.identity import User
from app.db.session import get_db

router = APIRouter(prefix="/gallery", tags=["gallery"])

KIND = "gallery"


class AlbumCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    title_bn: str | None = Field(default=None, max_length=200)
    description: str | None = None
    event_id: uuid.UUID | None = None


class AlbumUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    title_bn: str | None = Field(default=None, max_length=200)
    description: str | None = None
    event_id: uuid.UUID | None = None
    status: GalleryAlbumStatus | None = None


class MediaUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    caption_en: str | None = Field(default=None, max_length=500)
    caption_bn: str | None = Field(default=None, max_length=500)
    sort_order: int | None = Field(default=None, ge=0)
    is_cover: bool | None = None


def _media_out(media: GalleryMedia) -> dict:
    return {
        "id": str(media.id),
        "album_id": str(media.album_id),
        "media_type": media.media_type.value,
        "file_url": media.file_url,
        "caption_en": media.caption,
        "caption_bn": media.caption_bn,
        "is_cover": media.is_cover,
        "sort_order": media.sort_order,
    }


def _album_out(album: GalleryAlbum, db: Session, detail: bool = False) -> dict:
    media_count = db.query(GalleryMedia).filter_by(album_id=album.id).count()
    cover = db.query(GalleryMedia).filter_by(album_id=album.id, is_cover=True).first()
    body = {
        "id": str(album.id),
        "title": album.title,
        "title_bn": album.title_bn,
        "description": album.description,
        "status": album.status.value,
        "event_id": str(album.event_id) if album.event_id else None,
        "media_count": media_count,
        "cover_url": cover.file_url if cover else None,
    }
    if detail:
        rows = (
            db.query(GalleryMedia)
            .filter_by(album_id=album.id)
            .order_by(
                GalleryMedia.is_cover.desc(),
                GalleryMedia.sort_order.asc(),
                GalleryMedia.created_at.asc(),
            )
            .all()
        )
        body["media"] = [_media_out(row) for row in rows]
    return body


def _get_album_or_404(db: Session, album_id: uuid.UUID) -> GalleryAlbum:
    album = db.get(GalleryAlbum, album_id)
    if album is None:
        raise HTTPException(status_code=404, detail="Album not found.")
    return album


def _get_media_or_404(
    db: Session, album: GalleryAlbum, media_id: uuid.UUID
) -> GalleryMedia:
    media = db.query(GalleryMedia).filter_by(id=media_id, album_id=album.id).first()
    if media is None:
        raise HTTPException(status_code=404, detail="Media not found.")
    return media


def _clear_cover(db: Session, album_id: uuid.UUID) -> None:
    db.query(GalleryMedia).filter_by(album_id=album_id, is_cover=True).update(
        {"is_cover": False}
    )


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


@router.post("/albums", status_code=201)
def create_album(
    request: Request,
    payload: AlbumCreate,
    current_user: User = Depends(require_permission("gallery.manage")),
    db: Session = Depends(get_db),
):
    if payload.event_id is not None and db.get(Event, payload.event_id) is None:
        raise HTTPException(status_code=404, detail="Event not found.")
    album = GalleryAlbum(
        title=payload.title.strip(),
        title_bn=_clean(payload.title_bn),
        description=_clean(payload.description),
        event_id=payload.event_id,
        status=GalleryAlbumStatus.DRAFT,
    )
    db.add(album)
    db.flush()
    record_audit(
        db,
        "gallery_albums.created",
        user_id=current_user.id,
        resource_type="gallery_album",
        resource_id=album.id,
        details={
            "title": album.title,
            "status": GalleryAlbumStatus.DRAFT.value,
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(album)
    return _album_out(album, db, detail=True)


@router.get("/albums")
def list_albums(
    status: GalleryAlbumStatus | None = Query(default=None),
    event_id: uuid.UUID | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_permission("gallery.view")),
    db: Session = Depends(get_db),
):
    query = db.query(GalleryAlbum)
    if status is not None:
        query = query.filter(GalleryAlbum.status == status)
    if event_id is not None:
        query = query.filter(GalleryAlbum.event_id == event_id)
    if q:
        query = query.filter(GalleryAlbum.title.ilike(f"%{q}%"))
    total = query.count()
    rows = (
        query.order_by(GalleryAlbum.created_at.desc()).limit(limit).offset(offset).all()
    )
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [_album_out(row, db) for row in rows],
    }


@router.get("/albums/{album_id}")
def get_album(
    album_id: uuid.UUID,
    current_user: User = Depends(require_permission("gallery.view")),
    db: Session = Depends(get_db),
):
    return _album_out(_get_album_or_404(db, album_id), db, detail=True)


@router.patch("/albums/{album_id}")
def update_album(
    request: Request,
    album_id: uuid.UUID,
    payload: AlbumUpdate,
    current_user: User = Depends(require_permission("gallery.manage")),
    db: Session = Depends(get_db),
):
    album = _get_album_or_404(db, album_id)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=400, detail="No changes provided.")
    if "event_id" in changes and changes["event_id"] is not None:
        if db.get(Event, changes["event_id"]) is None:
            raise HTTPException(status_code=404, detail="Event not found.")
    changed = []
    for field in ("title", "title_bn", "description"):
        if field in changes:
            new_value = _clean(changes[field])
            old_value = getattr(album, field)
            if new_value != old_value:
                changed.append(
                    {
                        "field": field,
                        "old_value": _json_value(old_value),
                        "new_value": _json_value(new_value),
                    }
                )
                setattr(album, field, new_value)
    if "event_id" in changes and changes["event_id"] != album.event_id:
        changed.append(
            {
                "field": "event_id",
                "old_value": _json_value(album.event_id),
                "new_value": _json_value(changes["event_id"]),
            }
        )
        album.event_id = changes["event_id"]
    if "status" in changes and changes["status"] != album.status:
        changed.append(
            {
                "field": "status",
                "old_value": album.status.value,
                "new_value": changes["status"].value,
            }
        )
        album.status = changes["status"]
    record_audit(
        db,
        "gallery_albums.updated",
        user_id=current_user.id,
        resource_type="gallery_album",
        resource_id=album.id,
        details={"title": album.title, "changed": changed},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(album)
    return _album_out(album, db, detail=True)


@router.delete("/albums/{album_id}")
def delete_album(
    request: Request,
    album_id: uuid.UUID,
    current_user: User = Depends(require_permission("gallery.manage")),
    db: Session = Depends(get_db),
):
    album = _get_album_or_404(db, album_id)
    media_rows = db.query(GalleryMedia).filter_by(album_id=album.id).all()
    if album.status == GalleryAlbumStatus.PUBLISHED and media_rows:
        raise HTTPException(
            status_code=409,
            detail=(
                "A published album with media must be moved to draft "
                "before deleting."
            ),
        )
    for row in media_rows:
        delete_upload(KIND, album.id, Path(row.file_url).name)
    record_audit(
        db,
        "gallery_albums.deleted",
        user_id=current_user.id,
        resource_type="gallery_album",
        resource_id=album.id,
        details={
            "title": album.title,
            "status": album.status.value,
            "media_deleted": len(media_rows),
        },
        ip_address=request.client.host if request.client else None,
    )
    for row in media_rows:
        db.delete(row)
    db.delete(album)
    db.commit()
    return {"deleted": True, "id": str(album.id)}


@router.post("/albums/{album_id}/media", status_code=201)
async def upload_media(
    request: Request,
    album_id: uuid.UUID,
    file: UploadFile = File(...),
    caption_en: str | None = Form(default=None),
    caption_bn: str | None = Form(default=None),
    sort_order: int | None = Form(default=None),
    is_cover: bool = Form(default=False),
    current_user: User = Depends(require_permission("gallery.manage")),
    db: Session = Depends(get_db),
):
    """Upload one photo or video into an album."""
    album = _get_album_or_404(db, album_id)
    content = await file.read()
    media_type, suffix = validate_media(content, file.filename or "")
    if sort_order is None:
        last = (
            db.query(GalleryMedia)
            .filter_by(album_id=album.id)
            .order_by(GalleryMedia.sort_order.desc())
            .first()
        )
        sort_order = (last.sort_order + 1) if last else 0
    if is_cover:
        _clear_cover(db, album.id)
    filename = save_upload(KIND, album.id, content, suffix)
    media = GalleryMedia(
        album_id=album.id,
        media_type=(
            GalleryMediaType.PHOTO if media_type == "photo" else GalleryMediaType.VIDEO
        ),
        file_url=f"/api/v1/public/files/gallery/{album.id}/{filename}",
        caption=_clean(caption_en),
        caption_bn=_clean(caption_bn),
        is_cover=is_cover,
        sort_order=sort_order,
    )
    db.add(media)
    db.flush()
    record_audit(
        db,
        "gallery_media.uploaded",
        user_id=current_user.id,
        resource_type="gallery_media",
        resource_id=media.id,
        details={
            "album_id": str(album.id),
            "media_type": media_type,
            "filename": file.filename,
            "file_size": len(content),
            "is_cover": is_cover,
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(media)
    return _media_out(media)


@router.patch("/albums/{album_id}/media/{media_id}")
def update_media(
    request: Request,
    album_id: uuid.UUID,
    media_id: uuid.UUID,
    payload: MediaUpdate,
    current_user: User = Depends(require_permission("gallery.manage")),
    db: Session = Depends(get_db),
):
    album = _get_album_or_404(db, album_id)
    media = _get_media_or_404(db, album, media_id)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=400, detail="No changes provided.")
    changed = []
    if "caption_en" in changes:
        new_value = _clean(changes["caption_en"])
        if new_value != media.caption:
            changed.append(
                {
                    "field": "caption_en",
                    "old_value": _json_value(media.caption),
                    "new_value": _json_value(new_value),
                }
            )
            media.caption = new_value
    if "caption_bn" in changes:
        new_value = _clean(changes["caption_bn"])
        if new_value != media.caption_bn:
            changed.append(
                {
                    "field": "caption_bn",
                    "old_value": _json_value(media.caption_bn),
                    "new_value": _json_value(new_value),
                }
            )
            media.caption_bn = new_value
    if "sort_order" in changes and changes["sort_order"] != media.sort_order:
        changed.append(
            {
                "field": "sort_order",
                "old_value": media.sort_order,
                "new_value": changes["sort_order"],
            }
        )
        media.sort_order = changes["sort_order"]
    if "is_cover" in changes and changes["is_cover"] != media.is_cover:
        if changes["is_cover"]:
            _clear_cover(db, album.id)
        changed.append(
            {
                "field": "is_cover",
                "old_value": media.is_cover,
                "new_value": changes["is_cover"],
            }
        )
        media.is_cover = changes["is_cover"]
    record_audit(
        db,
        "gallery_media.updated",
        user_id=current_user.id,
        resource_type="gallery_media",
        resource_id=media.id,
        details={"album_id": str(album.id), "changed": changed},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(media)
    return _media_out(media)


@router.delete("/albums/{album_id}/media/{media_id}")
def delete_media(
    request: Request,
    album_id: uuid.UUID,
    media_id: uuid.UUID,
    current_user: User = Depends(require_permission("gallery.manage")),
    db: Session = Depends(get_db),
):
    album = _get_album_or_404(db, album_id)
    media = _get_media_or_404(db, album, media_id)
    delete_upload(KIND, album.id, Path(media.file_url).name)
    record_audit(
        db,
        "gallery_media.deleted",
        user_id=current_user.id,
        resource_type="gallery_media",
        resource_id=media.id,
        details={
            "album_id": str(album.id),
            "media_type": media.media_type.value,
            "is_cover": media.is_cover,
        },
        ip_address=request.client.host if request.client else None,
    )
    db.delete(media)
    db.commit()
    return {"deleted": True, "id": str(media.id)}


def public_file_path(album_id: uuid.UUID, filename: str):
    """Resolved path of a public gallery file, or None."""
    return resolve_upload(KIND, album_id, filename)
