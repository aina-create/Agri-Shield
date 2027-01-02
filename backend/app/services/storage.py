"""Image validation and private filesystem storage for detection photos."""

from __future__ import annotations

import io
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from PIL import Image, UnidentifiedImageError

from app.core.config import get_settings

ALLOWED_FORMATS: dict[str, tuple[str, str]] = {
    "JPEG": (".jpg", "image/jpeg"),
    "PNG": (".png", "image/png"),
    "WEBP": (".webp", "image/webp"),
}

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp"}


async def read_and_validate_image(upload: UploadFile) -> tuple[bytes, str, str]:
    """Validate uploaded image type, size, and real image bytes.

    Returns:
        (raw_bytes, canonical_extension, canonical_mime_type)
    """
    settings = get_settings()
    max_bytes = settings.max_image_size_bytes

    filename = upload.filename or ""
    ext = Path(filename).suffix.lower()
    if ext and ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported image extension. Allowed: JPG, JPEG, PNG, WEBP.",
        )

    content_type = (upload.content_type or "").split(";", 1)[0].strip().lower()
    if content_type and content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported image content type. Allowed: image/jpeg, image/png, image/webp.",
        )

    # Read up to max_bytes + 1 so oversized payloads fail fast without buffering unbounded data.
    raw = await upload.read(max_bytes + 1)
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded image file is empty.",
        )
    if len(raw) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Image exceeds maximum allowed size of {settings.max_image_size_mb} MB.",
        )

    try:
        with Image.open(io.BytesIO(raw)) as img:
            img.verify()
            detected_format = (img.format or "").upper()
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is not a valid image.",
        ) from exc

    if detected_format not in ALLOWED_FORMATS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported image format. Allowed: JPEG, PNG, WEBP.",
        )

    canonical_ext, canonical_mime = ALLOWED_FORMATS[detected_format]
    return raw, canonical_ext, canonical_mime


def save_private_image(farm_id: int, raw_bytes: bytes, extension: str) -> str:
    """Save image bytes under a private farm-scoped directory; return relative path."""
    settings = get_settings()
    base_dir = settings.upload_path.resolve()
    farm_dir = base_dir / f"farm_{farm_id}"
    farm_dir.mkdir(parents=True, exist_ok=True)

    filename = f"{uuid.uuid4().hex}{extension}"
    target = (farm_dir / filename).resolve()
    if base_dir not in target.parents:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid storage path.",
        )

    target.write_bytes(raw_bytes)
    return f"farm_{farm_id}/{filename}"


def resolve_private_image_path(relative_path: str) -> Path | None:
    """Resolve a stored relative image path safely inside UPLOAD_DIR."""
    settings = get_settings()
    base_dir = settings.upload_path.resolve()
    candidate = (base_dir / relative_path).resolve()
    if base_dir not in candidate.parents or not candidate.is_file():
        return None
    return candidate


def guess_media_type(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in {".jpg", ".jpeg"}:
        return "image/jpeg"
    if suffix == ".png":
        return "image/png"
    if suffix == ".webp":
        return "image/webp"
    return "application/octet-stream"
