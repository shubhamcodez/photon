"""SQLite persistence for photos and face embeddings."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Generator, Sequence

import numpy as np

from app.config import DB_PATH, ensure_dirs

EMBEDDING_DTYPE = np.float32
EMBEDDING_DIM = 512


def _pack_embedding(embedding: np.ndarray) -> bytes:
    arr = np.asarray(embedding, dtype=EMBEDDING_DTYPE).reshape(-1)
    if arr.shape[0] != EMBEDDING_DIM:
        raise ValueError(f"Expected {EMBEDDING_DIM}-d embedding, got {arr.shape[0]}")
    return arr.tobytes()


def _unpack_embedding(blob: bytes) -> np.ndarray:
    return np.frombuffer(blob, dtype=EMBEDDING_DTYPE).copy()


@contextmanager
def connect() -> Generator[sqlite3.Connection, None, None]:
    ensure_dirs()
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS photos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL UNIQUE,
                original_name TEXT NOT NULL,
                path TEXT NOT NULL,
                width INTEGER,
                height INTEGER,
                indexed INTEGER NOT NULL DEFAULT 0,
                face_count INTEGER NOT NULL DEFAULT 0,
                error TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS faces (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                photo_id INTEGER NOT NULL REFERENCES photos(id) ON DELETE CASCADE,
                embedding BLOB NOT NULL,
                bbox_x1 REAL,
                bbox_y1 REAL,
                bbox_x2 REAL,
                bbox_y2 REAL,
                det_score REAL,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE INDEX IF NOT EXISTS idx_faces_photo_id ON faces(photo_id);
            CREATE INDEX IF NOT EXISTS idx_photos_indexed ON photos(indexed);

            CREATE TABLE IF NOT EXISTS people (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                path TEXT NOT NULL,
                embedding BLOB,
                face_count INTEGER NOT NULL DEFAULT 0,
                error TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );
            """
        )


@dataclass
class PhotoRow:
    id: int
    filename: str
    original_name: str
    path: str
    width: int | None
    height: int | None
    indexed: int
    face_count: int
    error: str | None
    created_at: str | None = None


def _photo_from_row(row: sqlite3.Row) -> PhotoRow:
    data = dict(row)
    return PhotoRow(
        id=int(data["id"]),
        filename=data["filename"],
        original_name=data["original_name"],
        path=data["path"],
        width=data.get("width"),
        height=data.get("height"),
        indexed=int(data["indexed"]),
        face_count=int(data["face_count"]),
        error=data.get("error"),
        created_at=data.get("created_at"),
    )


def insert_photo(
    filename: str,
    original_name: str,
    path: str | Path,
    width: int | None = None,
    height: int | None = None,
) -> int | None:
    """Insert a photo if new. Returns photo id, or None if duplicate filename."""
    with connect() as conn:
        try:
            cur = conn.execute(
                """
                INSERT INTO photos (filename, original_name, path, width, height)
                VALUES (?, ?, ?, ?, ?)
                """,
                (filename, original_name, str(path), width, height),
            )
            return int(cur.lastrowid)
        except sqlite3.IntegrityError:
            return None


def get_photo(photo_id: int) -> PhotoRow | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM photos WHERE id = ?", (photo_id,)).fetchone()
        if row is None:
            return None
        return _photo_from_row(row)


def get_featured_photo() -> PhotoRow | None:
    """Prefer an intimate landscape frame for the landing hero."""
    with connect() as conn:
        row = conn.execute(
            """
            SELECT * FROM photos
            WHERE indexed = 1
              AND face_count BETWEEN 1 AND 2
              AND width IS NOT NULL AND height IS NOT NULL
              AND width >= height
            ORDER BY id ASC
            LIMIT 1
            """
        ).fetchone()
        if row is None:
            row = conn.execute(
                """
                SELECT * FROM photos
                WHERE indexed = 1 AND face_count > 0
                ORDER BY id ASC
                LIMIT 1
                """
            ).fetchone()
        if row is None:
            row = conn.execute("SELECT * FROM photos ORDER BY id ASC LIMIT 1").fetchone()
        return _photo_from_row(row) if row else None


def list_unindexed(limit: int | None = None) -> list[PhotoRow]:
    sql = "SELECT * FROM photos WHERE indexed = 0 ORDER BY id ASC"
    if limit is not None:
        sql += f" LIMIT {int(limit)}"
    with connect() as conn:
        rows = conn.execute(sql).fetchall()
        return [_photo_from_row(r) for r in rows]


def list_photos(*, limit: int = 60, offset: int = 0) -> tuple[list[PhotoRow], int]:
    """Return album photos (newest first) and total count."""
    lim = max(1, min(int(limit), 200))
    off = max(0, int(offset))
    with connect() as conn:
        total = int(conn.execute("SELECT COUNT(*) AS c FROM photos").fetchone()["c"])
        rows = conn.execute(
            """
            SELECT * FROM photos
            ORDER BY id DESC
            LIMIT ? OFFSET ?
            """,
            (lim, off),
        ).fetchall()
        return [_photo_from_row(r) for r in rows], total


def mark_photo_indexed(
    photo_id: int,
    face_count: int,
    error: str | None = None,
) -> None:
    with connect() as conn:
        conn.execute(
            """
            UPDATE photos
            SET indexed = 1, face_count = ?, error = ?
            WHERE id = ?
            """,
            (face_count, error, photo_id),
        )


def insert_faces(
    photo_id: int,
    faces: Sequence[tuple[np.ndarray, Sequence[float], float]],
) -> None:
    """Insert faces: each item is (embedding, bbox[x1,y1,x2,y2], det_score)."""
    with connect() as conn:
        conn.executemany(
            """
            INSERT INTO faces (
                photo_id, embedding, bbox_x1, bbox_y1, bbox_x2, bbox_y2, det_score
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    photo_id,
                    _pack_embedding(emb),
                    float(bbox[0]),
                    float(bbox[1]),
                    float(bbox[2]),
                    float(bbox[3]),
                    float(score),
                )
                for emb, bbox, score in faces
            ],
        )


def load_all_embeddings() -> tuple[np.ndarray, np.ndarray]:
    """
    Return (embeddings [N,512], photo_ids [N]).
    photo_ids aligns with each face row (a photo may appear multiple times).
    """
    with connect() as conn:
        rows = conn.execute(
            "SELECT photo_id, embedding FROM faces ORDER BY id ASC"
        ).fetchall()
    if not rows:
        return np.zeros((0, EMBEDDING_DIM), dtype=EMBEDDING_DTYPE), np.zeros(
            (0,), dtype=np.int64
        )
    photo_ids = np.array([int(r["photo_id"]) for r in rows], dtype=np.int64)
    embeddings = np.stack([_unpack_embedding(r["embedding"]) for r in rows], axis=0)
    return embeddings, photo_ids


def stats() -> dict:
    with connect() as conn:
        total = conn.execute("SELECT COUNT(*) AS c FROM photos").fetchone()["c"]
        indexed = conn.execute(
            "SELECT COUNT(*) AS c FROM photos WHERE indexed = 1"
        ).fetchone()["c"]
        pending = conn.execute(
            "SELECT COUNT(*) AS c FROM photos WHERE indexed = 0"
        ).fetchone()["c"]
        faces = conn.execute("SELECT COUNT(*) AS c FROM faces").fetchone()["c"]
        errors = conn.execute(
            "SELECT COUNT(*) AS c FROM photos WHERE error IS NOT NULL AND error != ''"
        ).fetchone()["c"]
    return {
        "total_photos": int(total),
        "indexed_photos": int(indexed),
        "pending_photos": int(pending),
        "total_faces": int(faces),
        "error_photos": int(errors),
    }


def photo_exists_by_filename(filename: str) -> bool:
    with connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM photos WHERE filename = ?", (filename,)
        ).fetchone()
        return row is not None


def reset_face_index() -> dict:
    """Clear face embeddings and mark all photos as needing re-index."""
    with connect() as conn:
        faces = conn.execute("DELETE FROM faces").rowcount
        conn.execute(
            """
            UPDATE photos
            SET indexed = 0, face_count = 0, error = NULL
            """
        )
        photos = conn.execute("SELECT COUNT(*) AS c FROM photos").fetchone()["c"]
        conn.execute(
            """
            UPDATE people
            SET embedding = NULL, face_count = 0, error = NULL
            """
        )
    return {"deleted_faces": int(faces), "photos_queued": int(photos)}


@dataclass
class PersonRow:
    id: int
    slug: str
    name: str
    path: str
    embedding: bytes | None
    face_count: int
    error: str | None
    created_at: str | None = None

    def to_public(self) -> dict:
        return {
            "id": self.id,
            "slug": self.slug,
            "name": self.name,
            "face_count": self.face_count,
            "ready": self.embedding is not None and self.face_count > 0,
            "error": self.error,
            "thumb_url": f"/people/{self.slug}/photo",
            "search_url": f"/api/search/person/{self.slug}",
        }

    def embedding_array(self) -> np.ndarray | None:
        if not self.embedding:
            return None
        return _unpack_embedding(self.embedding)


def _person_from_row(row: sqlite3.Row) -> PersonRow:
    data = dict(row)
    return PersonRow(
        id=int(data["id"]),
        slug=data["slug"],
        name=data["name"],
        path=data["path"],
        embedding=data.get("embedding"),
        face_count=int(data.get("face_count") or 0),
        error=data.get("error"),
        created_at=data.get("created_at"),
    )


def insert_person(slug: str, name: str, path: str | Path) -> int | None:
    with connect() as conn:
        try:
            cur = conn.execute(
                "INSERT INTO people (slug, name, path) VALUES (?, ?, ?)",
                (slug, name, str(path)),
            )
            return int(cur.lastrowid)
        except sqlite3.IntegrityError:
            return None


def get_person_by_slug(slug: str) -> PersonRow | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM people WHERE slug = ?", (slug,)).fetchone()
        if row is None:
            return None
        return _person_from_row(row)


def list_people() -> list[PersonRow]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM people ORDER BY name COLLATE NOCASE").fetchall()
        return [_person_from_row(r) for r in rows]


def set_person_embedding(
    person_id: int,
    embedding: np.ndarray | None,
    face_count: int,
    error: str | None,
) -> None:
    blob = _pack_embedding(embedding) if embedding is not None else None
    with connect() as conn:
        conn.execute(
            """
            UPDATE people
            SET embedding = ?, face_count = ?, error = ?
            WHERE id = ?
            """,
            (blob, face_count, error, person_id),
        )
