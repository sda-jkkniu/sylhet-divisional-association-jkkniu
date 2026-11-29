"""News admin API (Phase 14 Step 1).

- ``POST`` / ``GET`` / ``PATCH`` / ``DELETE /api/v1/news``.
- Publishing lifecycle: ``draft -> published -> archived``;
  a draft may also be archived directly. ``archived`` is
  terminal — further status changes are rejected (409).
- ``slug`` is auto-generated from the title (unique, 409 on a
  clash) or supplied explicitly; a title change never renames
  the slug. Detail works by id or by slug.
- Every change is audited with field-level old -> new values.
"""

import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.api.v1.events import _check_slug_format, _json_value, _slugify
from app.core.audit import record_audit
from app.core.uploads import (
    delete_upload,
    save_upload,
    validate_media,
)
from app.db.models.content import ContentStatus, News
from app.db.models.identity import User
from app.db.session import get_db

router = APIRouter(prefix="/news", tags=["news"])

ALLOWED_TRANSITIONS = {
    ContentStatus.DRAFT: {ContentStatus.PUBLISHED, ContentStatus.ARCHIVED},
    ContentStatus.PUBLISHED: {ContentStatus.ARCHIVED},
    ContentStatus.ARCHIVED: set(),
}
SLUG_PATTERN = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"


class NewsCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    title_bn: str | None = Field(default=None, max_length=200)
    slug: str | None = Field(default=None, max_length=200)
    body: str = Field(min_length=1)
    body_bn: str | None = None
    cover_image_url: str | None = Field(default=None, max_length=500)


class NewsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    title_bn: str | None = Field(default=None, max_length=200)
    slug: str | None = Field(default=None, max_length=200)
    body: str | None = Field(default=None, min_length=1)
    body_bn: str | None = None
    cover_image_url: str | None = Field(default=None, max_length=500)
    status: ContentStatus | None = None


def _news_out(article: News, detail: bool = False) -> dict:
    body = {
        "id": str(article.id),
        "title": article.title,
        "title_bn": article.title_bn,
        "slug": article.slug,
        "status": article.status.value,
        "published_at": (
            article.published_at.isoformat() if article.published_at else None
        ),
        "cover_image_url": article.cover_image_url,
    }
    if detail:
        body["body"] = article.body
        body["body_bn"] = article.body_bn
        body["created_by_id"] = (
            str(article.created_by_id) if article.created_by_id else None
        )
    return body


def _unique_slug(db: Session, base: str, exclude_id=None) -> str:
    slug = _slugify(base)[:180] or "news"
    candidate = slug
    n = 2
    while True:
        query = db.query(News).filter_by(slug=candidate)
        if exclude_id is not None:
            query = query.filter(News.id != exclude_id)
        if query.first() is None:
            return candidate
        candidate = f"{slug}-{n}"
        n += 1


def _get_article_or_404(db: Session, news_ref: str) -> News:
    try:
        article = db.get(News, uuid.UUID(news_ref))
    except ValueError:
        article = None
    if article is None:
        article = db.query(News).filter_by(slug=news_ref).first()
    if article is None:
        raise HTTPException(status_code=404, detail="News article not found.")
    return article


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


@router.post("", status_code=201)
def create_article(
    request: Request,
    payload: NewsCreate,
    current_user: User = Depends(require_permission("news.create")),
    db: Session = Depends(get_db),
):
    if payload.slug is not None:
        _check_slug_format(payload.slug)
        if db.query(News).filter_by(slug=payload.slug).first() is not None:
            raise HTTPException(status_code=409, detail="This slug is already in use.")
        slug = payload.slug
    else:
        slug = _unique_slug(db, payload.title)
    article = News(
        title=payload.title.strip(),
        title_bn=_clean(payload.title_bn),
        slug=slug,
        body=payload.body.strip(),
        body_bn=_clean(payload.body_bn),
        cover_image_url=_clean(payload.cover_image_url),
        status=ContentStatus.DRAFT,
        created_by_id=current_user.id,
    )
    db.add(article)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This slug is already in use.")
    record_audit(
        db,
        "news.created",
        user_id=current_user.id,
        resource_type="news",
        resource_id=article.id,
        details={
            "title": article.title,
            "slug": article.slug,
            "status": ContentStatus.DRAFT.value,
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(article)
    return _news_out(article, detail=True)


@router.get("")
def list_articles(
    status: ContentStatus | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_permission("news.view")),
    db: Session = Depends(get_db),
):
    query = db.query(News)
    if status is not None:
        query = query.filter(News.status == status)
    if q:
        query = query.filter(News.title.ilike(f"%{q}%"))
    total = query.count()
    rows = (
        query.order_by(News.published_at.desc().nulls_last(), News.created_at.desc())
        .limit(limit)
        .offset(offset)
        .all()
    )
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [_news_out(row) for row in rows],
    }


@router.get("/{news_ref}")
def get_article(
    news_ref: str,
    current_user: User = Depends(require_permission("news.view")),
    db: Session = Depends(get_db),
):
    return _news_out(_get_article_or_404(db, news_ref), detail=True)


@router.patch("/{news_ref}")
def update_article(
    request: Request,
    news_ref: str,
    payload: NewsUpdate,
    current_user: User = Depends(require_permission("news.edit")),
    db: Session = Depends(get_db),
):
    article = _get_article_or_404(db, news_ref)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=400, detail="No changes provided.")
    if "status" in changes:
        new_status = changes["status"]
        if new_status not in ALLOWED_TRANSITIONS[article.status]:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Cannot move a news article from "
                    f"{article.status.value} to {new_status.value}."
                ),
            )
    if "slug" in changes and changes["slug"] is not None:
        _check_slug_format(changes["slug"])
        clash = (
            db.query(News)
            .filter(News.slug == changes["slug"], News.id != article.id)
            .first()
        )
        if clash is not None:
            raise HTTPException(status_code=409, detail="This slug is already in use.")
    changed = []
    for field in ("title", "title_bn", "body", "body_bn", "cover_image_url"):
        if field in changes:
            new_value = _clean(changes[field])
            old_value = getattr(article, field)
            if new_value != old_value:
                changed.append(
                    {
                        "field": field,
                        "old_value": _json_value(old_value),
                        "new_value": _json_value(new_value),
                    }
                )
                setattr(article, field, new_value)
    if "slug" in changes and changes["slug"] != article.slug:
        changed.append(
            {
                "field": "slug",
                "old_value": article.slug,
                "new_value": changes["slug"],
            }
        )
        article.slug = changes["slug"]
    if "status" in changes:
        new_status = changes["status"]
        changed.append(
            {
                "field": "status",
                "old_value": article.status.value,
                "new_value": new_status.value,
            }
        )
        article.status = new_status
        if new_status == ContentStatus.PUBLISHED and not article.published_at:
            article.published_at = datetime.now(timezone.utc)
    record_audit(
        db,
        "news.updated",
        user_id=current_user.id,
        resource_type="news",
        resource_id=article.id,
        details={
            "title": article.title,
            "slug": article.slug,
            "changed": changed,
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(article)
    return _news_out(article, detail=True)


@router.delete("/{news_ref}")
def delete_article(
    request: Request,
    news_ref: str,
    current_user: User = Depends(require_permission("news.edit")),
    db: Session = Depends(get_db),
):
    article = _get_article_or_404(db, news_ref)
    if article.status == ContentStatus.PUBLISHED:
        raise HTTPException(
            status_code=409,
            detail="A published article must be archived before deleting.",
        )
    record_audit(
        db,
        "news.deleted",
        user_id=current_user.id,
        resource_type="news",
        resource_id=article.id,
        details={
            "title": article.title,
            "slug": article.slug,
            "status": article.status.value,
        },
        ip_address=request.client.host if request.client else None,
    )
    db.delete(article)
    db.commit()
    return {"deleted": True, "id": str(article.id)}


@router.post("/{news_ref}/cover", status_code=201)
async def upload_cover(
    request: Request,
    news_ref: str,
    file: UploadFile = File(...),
    current_user: User = Depends(require_permission("news.edit")),
    db: Session = Depends(get_db),
):
    """Upload (or replace) the article cover photo (max 5 MB)."""
    article = _get_article_or_404(db, news_ref)
    content = await file.read()
    media_type, suffix = validate_media(content, file.filename or "")
    if media_type != "photo":
        raise HTTPException(status_code=400, detail="The cover must be a photo.")
    # Remove a previous cover stored under uploads/news/.
    if article.cover_image_url and "/public/files/news/" in article.cover_image_url:
        delete_upload("news", article.id, Path(article.cover_image_url).name)
    filename = save_upload("news", article.id, content, suffix)
    article.cover_image_url = f"/api/v1/public/files/news/{article.id}/{filename}"
    record_audit(
        db,
        "news.cover_uploaded",
        user_id=current_user.id,
        resource_type="news",
        resource_id=article.id,
        details={
            "title": article.title,
            "slug": article.slug,
            "filename": file.filename,
            "file_size": len(content),
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(article)
    return _news_out(article, detail=True)
