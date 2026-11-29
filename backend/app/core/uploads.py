"""Shared file-upload helpers (Phase 14 Step 2).

One safe path for every upload in the API: validate the
extension and size first, store the file under a uuid name
inside ``uploads/<kind>/<owner-hex>/`` (never the user-supplied
name), and resolve public reads with a traversal check.
"""

import uuid
from pathlib import Path

from fastapi import HTTPException

REPO_ROOT = Path(__file__).resolve().parents[2]
UPLOADS_ROOT = REPO_ROOT / "uploads"

MAX_PHOTO_BYTES = 5 * 1024 * 1024
MAX_VIDEO_BYTES = 50 * 1024 * 1024
PHOTO_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXTENSIONS = {".mp4"}


def validate_media(content: bytes, filename: str) -> tuple[str, str]:
    """Validate an image/video upload.

    Returns ``(media_type, suffix)``: ``photo`` for JPG/PNG/WebP
    (max 5 MB), ``video`` for MP4 (max 50 MB). Anything else is
    a 400, an oversize file a 413.
    """
    suffix = Path(filename or "").suffix.lower()
    if suffix in PHOTO_EXTENSIONS:
        media_type, max_bytes = "photo", MAX_PHOTO_BYTES
    elif suffix in VIDEO_EXTENSIONS:
        media_type, max_bytes = "video", MAX_VIDEO_BYTES
    else:
        raise HTTPException(
            status_code=400,
            detail="Only JPG, PNG, WebP photos and MP4 videos are allowed.",
        )
    if not content:
        raise HTTPException(status_code=400, detail="The file is empty.")
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=(f"The file must be {max_bytes // (1024 * 1024)} MB " "or smaller."),
        )
    return media_type, suffix


def save_upload(kind: str, owner_id: uuid.UUID, content: bytes, suffix: str) -> str:
    """Store ``content`` under a uuid filename; return the name."""
    folder = UPLOADS_ROOT / kind / owner_id.hex
    folder.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{suffix}"
    (folder / filename).write_bytes(content)
    return filename


def delete_upload(kind: str, owner_id: uuid.UUID, filename: str) -> None:
    """Remove one stored file, ignoring a missing file."""
    path = resolve_upload(kind, owner_id, filename)
    if path is not None:
        path.unlink()


def resolve_upload(kind: str, owner_id: uuid.UUID, filename: str) -> Path | None:
    """Resolved path of a stored file, or None if unsafe/missing."""
    if "/" in filename or "\\" in filename or filename.startswith("."):
        return None
    base = (UPLOADS_ROOT / kind).resolve()
    path = (base / owner_id.hex / filename).resolve()
    if not str(path).startswith(str(base)):
        return None
    return path if path.is_file() else None
