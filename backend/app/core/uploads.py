"""Shared file-upload helpers (Phase 14 Step 2, Phase 17 Step 1).

One safe path for every upload in the API: validate the
extension and size first, store the file under a uuid name
inside ``uploads/<kind>/<owner-hex>/`` (never the user-supplied
name), and resolve public reads with a traversal check.

Phase 17 Step 1 adds a storage backend switch: in development
(and in tests) files stay on local disk exactly as before; in
production, when Cloudinary credentials are configured, files
go to Cloudinary instead — public media (gallery photos, news
covers, notice PDFs) as public ``upload`` assets, membership
documents as ``private`` assets delivered only through a signed,
expiring download URL. The call sites never branch: ``save_upload``
returns a stored reference, ``stored_url`` turns it into the URL
the frontend renders, and ``delete_upload`` removes it again.
No new dependency: Cloudinary's REST API is called with httpx
and signatures are SHA-1 over sorted parameters + API secret.
"""

import hashlib
import logging
import time
import uuid
from pathlib import Path

import httpx
from fastapi import HTTPException

from app.core.config import get_settings

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]
UPLOADS_ROOT = REPO_ROOT / "uploads"

MAX_PHOTO_BYTES = 5 * 1024 * 1024
MAX_VIDEO_BYTES = 50 * 1024 * 1024
PHOTO_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXTENSIONS = {".mp4"}

CLOUDINARY_UPLOAD_URL = "https://api.cloudinary.com/v1_1/{cloud}/{kind}/upload"
CLOUDINARY_DESTROY_URL = "https://api.cloudinary.com/v1_1/{cloud}/{kind}/destroy"
CLOUDINARY_DOWNLOAD_URL = (
    "https://api.cloudinary.com/v1_1/{cloud}/{kind}/download"
)
CLOUDINARY_DELIVERY_URL = "https://res.cloudinary.com/{cloud}/{kind}/upload/{public_id}"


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


def _resource_kind(suffix: str) -> str:
    """Cloudinary resource type for a file suffix."""
    if suffix == ".pdf":
        return "raw"
    if suffix in VIDEO_EXTENSIONS:
        return "video"
    return "image"


def _cloudinary_signature(params: dict[str, str], secret: str) -> str:
    """Hex SHA-1 of sorted ``k=v`` pairs joined with ``&`` + secret.

    This is Cloudinary's documented request signature (upload,
    destroy and private-download calls all use it).
    """
    payload = "&".join(f"{k}={params[k]}" for k in sorted(params))
    return hashlib.sha1(f"{payload}{secret}".encode("utf-8")).hexdigest()


def _cloudinary_upload(
    content: bytes, public_id: str, suffix: str, *, private: bool
) -> str:
    """Upload bytes to Cloudinary; return the secure delivery URL."""
    settings = get_settings()
    kind = _resource_kind(suffix)
    timestamp = str(int(time.time()))
    params = {
        "public_id": public_id,
        "timestamp": timestamp,
        "type": "private" if private else "upload",
    }
    signature = _cloudinary_signature(params, settings.cloudinary_api_secret)
    try:
        response = httpx.post(
            CLOUDINARY_UPLOAD_URL.format(
                cloud=settings.cloudinary_cloud_name, kind=kind
            ),
            data={
                **params,
                "api_key": settings.cloudinary_api_key,
                "signature": signature,
            },
            files={"file": (f"{public_id}{suffix}", content)},
            timeout=60,
            trust_env=False,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        logger.warning("Cloudinary upload failed: %s", exc)
        raise HTTPException(
            status_code=502, detail="File storage is temporarily unavailable."
        ) from exc
    data = response.json()
    return str(data["secure_url"])


def _cloudinary_destroy(public_id: str, suffix: str, *, private: bool = False) -> None:
    """Delete one Cloudinary asset; missing assets are ignored."""
    settings = get_settings()
    kind = _resource_kind(suffix)
    timestamp = str(int(time.time()))
    params = {
        "public_id": public_id,
        "timestamp": timestamp,
        "type": "private" if private else "upload",
    }
    signature = _cloudinary_signature(params, settings.cloudinary_api_secret)
    try:
        response = httpx.post(
            CLOUDINARY_DESTROY_URL.format(
                cloud=settings.cloudinary_cloud_name, kind=kind
            ),
            data={
                **params,
                "api_key": settings.cloudinary_api_key,
                "signature": signature,
            },
            timeout=30,
            trust_env=False,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        logger.warning("Cloudinary destroy failed for %s: %s", public_id, exc)


def _public_id_from_ref(ref: str) -> str:
    """Cloudinary public_id from a stored reference or delivery URL."""
    name = ref.rsplit("/", 1)[-1]
    return name.rsplit(".", 1)[0] if "." in name else name


def save_upload(
    kind: str,
    owner_id: uuid.UUID,
    content: bytes,
    suffix: str,
    *,
    private: bool = False,
) -> str:
    """Store ``content``; return the stored reference.

    Local disk (default): the uuid filename, as before. Cloudinary:
    the secure delivery URL of the uploaded asset. The caller turns
    the reference into a rendered URL with :func:`stored_url`.
    """
    settings = get_settings()
    if not settings.cloudinary_configured:
        folder = UPLOADS_ROOT / kind / owner_id.hex
        folder.mkdir(parents=True, exist_ok=True)
        filename = f"{uuid.uuid4().hex}{suffix}"
        (folder / filename).write_bytes(content)
        return filename
    public_id = f"sda_{kind}_{owner_id.hex}_{uuid.uuid4().hex}"
    return _cloudinary_upload(content, public_id, suffix, private=private)


def delete_upload(
    kind: str, owner_id: uuid.UUID, filename: str, *, private: bool = False
) -> None:
    """Remove one stored file, ignoring a missing file."""
    settings = get_settings()
    if not settings.cloudinary_configured:
        path = resolve_upload(kind, owner_id, filename)
        if path is not None:
            path.unlink()
        return
    _cloudinary_destroy(
        _public_id_from_ref(filename), Path(filename).suffix, private=private
    )


def stored_url(kind: str, owner_id: uuid.UUID, ref: str) -> str:
    """The URL the frontend renders for a stored reference.

    A Cloudinary delivery URL is returned as-is; a local filename
    becomes the public file route, exactly as before.
    """
    if ref.startswith("http://") or ref.startswith("https://"):
        return ref
    return f"/api/v1/public/files/{kind}/{owner_id}/{ref}"


def signed_private_url(ref: str, suffix: str, *, expires_in: int = 3600) -> str | None:
    """Expiring Cloudinary download URL for a private asset.

    Returns None when Cloudinary is not configured (local mode
    serves the file from disk instead). The signature is the
    documented private-download signature: hex SHA-1 of the
    sorted parameters + API secret.
    """
    settings = get_settings()
    if not settings.cloudinary_configured:
        return None
    kind = _resource_kind(suffix)
    public_id = _public_id_from_ref(ref)
    expires_at = int(time.time()) + expires_in
    timestamp = str(int(time.time()))
    params = {
        "api_key": settings.cloudinary_api_key,
        "expires_at": str(expires_at),
        "public_id": public_id,
        "timestamp": timestamp,
        "type": "private",
    }
    signature = _cloudinary_signature(
        {k: v for k, v in params.items() if k != "api_key"},
        settings.cloudinary_api_secret,
    )
    query = "&".join(f"{k}={params[k]}" for k in sorted(params))
    download = CLOUDINARY_DOWNLOAD_URL.format(
        cloud=settings.cloudinary_cloud_name, kind=kind
    )
    return f"{download}?{query}&signature={signature}"


def resolve_upload(kind: str, owner_id: uuid.UUID, filename: str) -> Path | None:
    """Resolved path of a stored file, or None if unsafe/missing.

    Local disk only — Cloudinary URLs never reach this function.
    """
    if "/" in filename or "\\" in filename or filename.startswith("."):
        return None
    base = (UPLOADS_ROOT / kind).resolve()
    path = (base / owner_id.hex / filename).resolve()
    if not str(path).startswith(str(base)):
        return None
    return path if path.is_file() else None
