"""Cached JPEG thumbnails for album/search grids."""

from __future__ import annotations

import logging
from pathlib import Path

from PIL import Image, ImageOps

from app.config import DATA_DIR

logger = logging.getLogger("photon.thumbs")

THUMBS_DIR = DATA_DIR / "thumbs"
THUMB_MAX = 480
THUMB_QUALITY = 78


def ensure_thumbs_dir() -> Path:
    THUMBS_DIR.mkdir(parents=True, exist_ok=True)
    return THUMBS_DIR


def thumb_path(photo_id: int) -> Path:
    return THUMBS_DIR / f"{int(photo_id)}.jpg"


def get_or_create_thumb(photo_id: int, source: str | Path) -> Path | None:
    """Return path to a cached thumbnail, creating it if needed."""
    ensure_thumbs_dir()
    out = thumb_path(photo_id)
    src = Path(source)
    if not src.is_file():
        return None

    if out.is_file() and out.stat().st_mtime >= src.stat().st_mtime:
        return out

    try:
        with Image.open(src) as img:
            img = ImageOps.exif_transpose(img)
            img = img.convert("RGB")
            img.thumbnail((THUMB_MAX, THUMB_MAX), Image.Resampling.LANCZOS)
            img.save(out, format="JPEG", quality=THUMB_QUALITY, optimize=True)
        return out
    except Exception:
        logger.exception("Thumbnail failed for photo_id=%s path=%s", photo_id, src)
        return None
