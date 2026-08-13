"""Named reference faces from the people/ folder."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app import db
from app.config import IMAGE_EXTENSIONS, PEOPLE_DIR, ensure_dirs
from app.face_engine import engine
from app.indexer import is_ignored_name

logger = logging.getLogger(__name__)

_NAME_RE = re.compile(r"[^a-z0-9_\-]+")


def slugify_name(stem: str) -> str:
    slug = _NAME_RE.sub("-", stem.strip().lower()).strip("-")
    return slug or "person"


def display_name(stem: str) -> str:
    return stem.replace("_", " ").replace("-", " ").strip().title() or "Person"


@dataclass
class PersonInfo:
    id: int
    slug: str
    name: str
    path: str
    face_count: int
    ready: bool


def list_people_files() -> list[Path]:
    ensure_dirs()
    if not PEOPLE_DIR.exists():
        return []
    files: list[Path] = []
    for path in sorted(PEOPLE_DIR.iterdir()):
        if not path.is_file():
            continue
        if is_ignored_name(path.name):
            continue
        if path.suffix.lower() not in IMAGE_EXTENSIONS:
            continue
        files.append(path)
    return files


def sync_people_from_disk() -> int:
    """Register people images from disk. Returns newly added count."""
    added = 0
    for path in list_people_files():
        slug = slugify_name(path.stem)
        name = display_name(path.stem)
        if db.get_person_by_slug(slug) is not None:
            continue
        pid = db.insert_person(slug=slug, name=name, path=path)
        if pid is not None:
            added += 1
    return added


def index_people() -> dict:
    """Detect/embed all people reference photos."""
    sync_people_from_disk()
    engine.initialize()
    people = db.list_people()
    indexed = 0
    errors = 0
    for person in people:
        try:
            faces = engine.detect_path(person.path)
            if not faces:
                db.set_person_embedding(person.id, None, face_count=0, error="No face detected")
                errors += 1
                continue
            # Average embeddings if multiple faces (rare for a portrait)
            emb = np.mean(np.stack([f.embedding for f in faces], axis=0), axis=0)
            norm = float(np.linalg.norm(emb))
            if norm > 0:
                emb = emb / norm
            db.set_person_embedding(
                person.id,
                emb.astype(np.float32),
                face_count=len(faces),
                error=None,
            )
            indexed += 1
        except Exception as exc:
            logger.exception("Failed indexing person %s", person.slug)
            db.set_person_embedding(person.id, None, face_count=0, error=str(exc)[:500])
            errors += 1
    return {
        "people_total": len(people),
        "people_indexed": indexed,
        "people_errors": errors,
        "people": [p.to_public() for p in db.list_people()],
    }


def people_status() -> list[dict]:
    sync_people_from_disk()
    return [p.to_public() for p in db.list_people()]
