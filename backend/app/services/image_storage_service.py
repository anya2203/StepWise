from __future__ import annotations

import io
import re
import uuid
from pathlib import Path
from typing import Literal, Optional

from PIL import Image, ImageOps, UnidentifiedImageError

from ..config import settings
from ..models import SessionImageAsset

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,80}$")

_FORMAT_SPECS: dict[str, tuple[str, str, str]] = {
    "PNG": ("PNG", "image/png", "png"),
    "JPEG": ("JPEG", "image/jpeg", "jpg"),
    "JPG": ("JPEG", "image/jpeg", "jpg"),
    "WEBP": ("WEBP", "image/webp", "webp"),
}

_EXT_TO_MIME: dict[str, str] = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
}


class InvalidImageError(ValueError):
    """Raised when uploaded bytes are not a valid decodable image."""


class ImageStorageError(RuntimeError):
    """Raised when persisting or reading session images fails."""


def get_uploads_root(uploads_root: Optional[Path] = None) -> Path:
    root = uploads_root or Path(settings.stepwise_uploads_dir)
    root.mkdir(parents=True, exist_ok=True)
    return root


def _validate_safe_id(value: str, label: str) -> str:
    if not value or not _SAFE_ID_RE.match(value):
        raise ValueError(f"Invalid {label}.")
    return value


def normalize_and_prepare_image(
    raw_bytes: bytes,
    content_type: Optional[str] = None,
) -> tuple[bytes, str, int, int, str]:
    """
    Validate image bytes, normalize EXIF orientation so pixel coordinates match
    rendered browser display, and return (normalized_bytes, mime_type, width, height, ext).
    """
    if not raw_bytes:
        raise InvalidImageError("Uploaded image file is empty.")

    try:
        with Image.open(io.BytesIO(raw_bytes)) as opened:
            opened.load()
            orig_format = (opened.format or "").upper()
            transposed = ImageOps.exif_transpose(opened)
            width, height = transposed.size
            if width <= 0 or height <= 0:
                raise InvalidImageError("Image has invalid dimensions.")

            # Choose a safe web-friendly output format
            if orig_format in _FORMAT_SPECS:
                pil_fmt, mime_type, ext = _FORMAT_SPECS[orig_format]
            elif content_type and "png" in content_type.lower():
                pil_fmt, mime_type, ext = _FORMAT_SPECS["PNG"]
            elif content_type and "webp" in content_type.lower():
                pil_fmt, mime_type, ext = _FORMAT_SPECS["WEBP"]
            else:
                pil_fmt, mime_type, ext = _FORMAT_SPECS["PNG"]

            img_to_save = transposed
            if pil_fmt == "JPEG" and img_to_save.mode not in ("RGB", "L"):
                img_to_save = img_to_save.convert("RGB")

            out_buf = io.BytesIO()
            save_kwargs = {"quality": 92} if pil_fmt in ("JPEG", "WEBP") else {}
            img_to_save.save(out_buf, format=pil_fmt, **save_kwargs)
            return out_buf.getvalue(), mime_type, int(width), int(height), ext
    except InvalidImageError:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise InvalidImageError(f"Unsupported or corrupted image file: {exc}") from exc


def generate_image_id(role: Literal["question", "solution"], page_index: int = 0) -> str:
    prefix = "q" if role == "question" else "s"
    return f"{prefix}{page_index + 1}-{uuid.uuid4().hex[:10]}"


def save_session_image(
    session_id: str,
    role: Literal["question", "solution"],
    normalized_bytes: bytes,
    mime_type: str,
    width: int,
    height: int,
    ext: str,
    page_index: int = 0,
    image_id: Optional[str] = None,
    uploads_root: Optional[Path] = None,
) -> SessionImageAsset:
    """Persist a normalized image under uploads/{session_id}/{image_id}.{ext}."""
    safe_session_id = _validate_safe_id(session_id, "session_id")
    safe_ext = ext.lower().lstrip(".")
    if safe_ext not in _EXT_TO_MIME:
        safe_ext = "png"

    resolved_image_id = (
        _validate_safe_id(image_id, "image_id") if image_id else generate_image_id(role, page_index)
    )

    try:
        root = get_uploads_root(uploads_root)
        session_dir = (root / safe_session_id).resolve()
        root_resolved = root.resolve()
        if root_resolved not in session_dir.parents and session_dir != root_resolved:
            raise ImageStorageError("Invalid session storage directory.")
        session_dir.mkdir(parents=True, exist_ok=True)
        target_path = session_dir / f"{resolved_image_id}.{safe_ext}"
        target_path.write_bytes(normalized_bytes)
    except ImageStorageError:
        raise
    except OSError as exc:
        raise ImageStorageError(f"Failed to persist uploaded image: {exc}") from exc

    return SessionImageAsset(
        image_id=resolved_image_id,
        role=role,
        page_index=page_index,
        url=f"/api/sessions/{safe_session_id}/images/{resolved_image_id}",
        mime_type=mime_type,
        width=width,
        height=height,
    )


def resolve_session_image_path(
    session_id: str,
    image_id: str,
    uploads_root: Optional[Path] = None,
) -> Optional[tuple[Path, str]]:
    """Safely resolve a stored session image path and media type without exposing traversal."""
    try:
        safe_session_id = _validate_safe_id(session_id, "session_id")
        safe_image_id = _validate_safe_id(image_id, "image_id")
    except ValueError:
        return None

    root = (uploads_root or Path(settings.stepwise_uploads_dir)).resolve()
    session_dir = (root / safe_session_id).resolve()
    if root not in session_dir.parents or not session_dir.is_dir():
        return None

    for ext, mime in _EXT_TO_MIME.items():
        candidate = (session_dir / f"{safe_image_id}.{ext}").resolve()
        if session_dir in candidate.parents and candidate.is_file():
            return candidate, mime
    return None
