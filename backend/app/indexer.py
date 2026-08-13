"""Background photo indexing with progress tracking."""

from __future__ import annotations

import logging
import threading
import traceback
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from PIL import Image

from app.config import EVENT_DIR, IMAGE_EXTENSIONS, PHOTOS_DIR, ensure_dirs
from app import db
from app.face_engine import engine

logger = logging.getLogger(__name__)


def is_ignored_name(name: str) -> bool:
    """Skip macOS AppleDouble, dotfiles, and junk sidecars."""
    base = Path(name).name
    if not base or base.startswith("._") or base.startswith("."):
        return True
    lower = base.lower()
    if lower in {"thumbs.db", "desktop.ini", ".ds_store"}:
        return True
    return False


@dataclass
class IndexProgress:
    running: bool = False
    total: int = 0
    processed: int = 0
    faces_found: int = 0
    errors: int = 0
    current_file: str = ""
    message: str = "idle"
    last_error: str = ""

    def to_dict(self) -> dict:
        pct = (self.processed / self.total * 100.0) if self.total else 0.0
        return {
            "running": self.running,
            "total": self.total,
            "processed": self.processed,
            "faces_found": self.faces_found,
            "errors": self.errors,
            "current_file": self.current_file,
            "message": self.message,
            "percent": round(pct, 1),
            "last_error": self.last_error,
        }


progress = IndexProgress()
_lock = threading.Lock()
_worker: threading.Thread | None = None


def get_status() -> dict:
    db_stats = db.stats()
    payload = progress.to_dict()
    payload.update(db_stats)
    # Prefer DB-backed progress so UI stays accurate across batches
    total = db_stats["total_photos"]
    indexed = db_stats["indexed_photos"]
    payload["percent"] = round((indexed / total * 100.0) if total else 0.0, 1)
    if progress.running:
        payload["processed"] = indexed
        payload["total"] = total
    try:
        payload["engine_ready"] = engine.ready
        payload["providers"] = engine.providers
    except Exception:
        payload["engine_ready"] = False
        payload["providers"] = []
    return payload


def _unique_filename(original_name: str) -> str:
    stem = Path(original_name).stem
    suffix = Path(original_name).suffix.lower()
    safe_stem = "".join(c if c.isalnum() or c in "-_" else "_" for c in stem)[:80] or "photo"
    return f"{safe_stem}_{uuid.uuid4().hex[:10]}{suffix}"


def _image_size(path: Path) -> tuple[int | None, int | None]:
    try:
        with Image.open(path) as img:
            return img.size[0], img.size[1]
    except Exception:
        return None, None


def save_upload_file(fileobj: BinaryIO, original_name: str) -> int | None:
    """Save an uploaded image and register it. Returns photo id or None if skipped."""
    ensure_dirs()
    ext = Path(original_name).suffix.lower()
    if ext not in IMAGE_EXTENSIONS:
        return None
    filename = _unique_filename(original_name)
    dest = PHOTOS_DIR / filename
    data = fileobj.read()
    dest.write_bytes(data)
    width, height = _image_size(dest)
    photo_id = db.insert_photo(filename, original_name, dest, width, height)
    if photo_id is None:
        # Duplicate unlikely with uuid; clean up if somehow happens
        dest.unlink(missing_ok=True)
    return photo_id


def save_upload_bytes(data: bytes, original_name: str) -> int | None:
    ensure_dirs()
    ext = Path(original_name).suffix.lower()
    if ext not in IMAGE_EXTENSIONS:
        return None
    filename = _unique_filename(original_name)
    dest = PHOTOS_DIR / filename
    dest.write_bytes(data)
    width, height = _image_size(dest)
    photo_id = db.insert_photo(filename, original_name, dest, width, height)
    if photo_id is None:
        dest.unlink(missing_ok=True)
    return photo_id


def ingest_zip(fileobj: BinaryIO, zip_name: str = "upload.zip") -> int:
    """Extract images from a ZIP into the photo store. Returns count added."""
    ensure_dirs()
    added = 0
    with zipfile.ZipFile(fileobj) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = Path(info.filename).name
            if name.startswith(".") or Path(name).suffix.lower() not in IMAGE_EXTENSIONS:
                continue
            with zf.open(info) as src:
                data = src.read()
            if save_upload_bytes(data, name) is not None:
                added += 1
    logger.info("Ingested %s images from zip %s", added, zip_name)
    return added


def register_image_in_place(path: Path, key_prefix: str = "") -> int | None:
    """Register an existing image without copying. Returns photo id or None."""
    if not path.is_file() or is_ignored_name(path.name):
        return None
    if path.suffix.lower() not in IMAGE_EXTENSIONS:
        return None
    filename = f"{key_prefix}{path.name}" if key_prefix else path.name
    if db.photo_exists_by_filename(filename):
        return None
    width, height = _image_size(path)
    return db.insert_photo(filename, path.name, path.resolve(), width, height)


def scan_photos_dir(directory: Path | None = None) -> int:
    """
    Register image files under PHOTOS_DIR (or a given folder) in place.
    Returns number of newly registered photos.
    """
    ensure_dirs()
    root = Path(directory) if directory is not None else PHOTOS_DIR
    if not root.exists():
        return 0

    added = 0
    for path in sorted(root.rglob("*")):
        if not path.is_file() or is_ignored_name(path.name):
            continue
        if path.suffix.lower() not in IMAGE_EXTENSIONS:
            continue
        if register_image_in_place(path) is not None:
            added += 1

    logger.info("Scan registered %s new photo(s) from %s", added, root)
    return added


def scan_event_dir() -> int:
    """Register images from EVENT_DIR in place (no copy). Skips AppleDouble junk."""
    ensure_dirs()
    if not EVENT_DIR.exists():
        logger.warning("EVENT_DIR missing: %s", EVENT_DIR)
        return 0
    added = 0
    for path in sorted(EVENT_DIR.rglob("*")):
        if not path.is_file() or is_ignored_name(path.name):
            continue
        if path.suffix.lower() not in IMAGE_EXTENSIONS:
            continue
        if register_image_in_place(path, key_prefix="event/") is not None:
            added += 1
    logger.info("Event scan registered %s new photo(s) from %s", added, EVENT_DIR)
    return added


def _index_one(photo: db.PhotoRow) -> int:
    """Index a single photo. Returns face count."""
    path = Path(photo.path)
    faces = engine.detect_path(path)
    rows = [(f.embedding, f.bbox, f.det_score) for f in faces]
    if rows:
        db.insert_faces(photo.id, rows)
    db.mark_photo_indexed(photo.id, face_count=len(rows), error=None)
    return len(rows)


def _run_indexing() -> None:
    global _worker
    try:
        progress.running = True
        progress.message = "loading face model"
        progress.last_error = ""
        engine.initialize()
        progress.message = "indexing"

        while True:
            batch = db.list_unindexed(limit=50)
            if not batch:
                break
            with _lock:
                # Refresh totals from DB each batch
                st = db.stats()
                progress.total = st["total_photos"]
                progress.processed = st["indexed_photos"]

            for photo in batch:
                progress.current_file = photo.original_name
                try:
                    found = _index_one(photo)
                    progress.faces_found += found
                except Exception as exc:
                    logger.exception("Failed indexing photo id=%s", photo.id)
                    progress.errors += 1
                    progress.last_error = f"{photo.original_name}: {exc}"
                    db.mark_photo_indexed(
                        photo.id,
                        face_count=0,
                        error=str(exc)[:500],
                    )
                finally:
                    progress.processed += 1

        progress.message = "done"
        progress.current_file = ""
    except Exception as exc:
        logger.exception("Indexing worker crashed")
        progress.message = "error"
        progress.last_error = f"{exc}\n{traceback.format_exc()}"
    finally:
        progress.running = False
        with _lock:
            _worker = None


def start_indexing() -> bool:
    """Start background indexing if not already running. Returns True if started."""
    global _worker
    with _lock:
        if progress.running and _worker is not None and _worker.is_alive():
            return False
        pending = db.stats()["pending_photos"]
        if pending == 0:
            progress.message = "nothing to index"
            return False
        progress.running = True
        progress.message = "starting"
        progress.total = db.stats()["total_photos"]
        progress.processed = db.stats()["indexed_photos"]
        progress.faces_found = 0
        progress.errors = 0
        progress.current_file = ""
        progress.last_error = ""
        _worker = threading.Thread(target=_run_indexing, name="photon-indexer", daemon=True)
        _worker.start()
        return True
