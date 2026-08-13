"""Isolate Photon data dirs before importing the app, then provide fixtures."""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import uuid
from io import BytesIO
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

_TEST_ROOT = Path(tempfile.mkdtemp(prefix="photon-pytest-"))
os.environ["ROOT_DIR"] = str(_TEST_ROOT)
os.environ["DATA_DIR"] = str(_TEST_ROOT / "data")
os.environ["EVENT_DIR"] = str(_TEST_ROOT / "event")
os.environ["PEOPLE_DIR"] = str(_TEST_ROOT / "people")
os.environ["PHOTON_ENV"] = "development"
os.environ["SECRET_KEY"] = "test-secret-key"
os.environ["DEVICE"] = "cpu"
os.environ["AUTH_TOKEN_CACHE_TTL"] = "60"

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import db as photo_db
from app.auth.deps import invalidate_token_cache
from app.auth.models import User, utc_now
from app.auth.passwords import hash_password
from app.config import DATA_DIR, DB_PATH, EVENT_DIR, PEOPLE_DIR, PHOTOS_DIR, ensure_dirs
from app.indexer import progress as index_progress
from tests.fakes import AuthStore, MemorySession


def _wipe_dir(path: Path) -> None:
    if not path.exists():
        path.mkdir(parents=True, exist_ok=True)
        return
    for child in path.iterdir():
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()


@pytest.fixture(autouse=True)
def _reset_state():
    ensure_dirs()
    for wal in (DB_PATH, Path(str(DB_PATH) + "-wal"), Path(str(DB_PATH) + "-shm")):
        if wal.exists():
            wal.unlink()
    photo_db.init_db()
    invalidate_token_cache()
    index_progress.running = False
    index_progress.total = 0
    index_progress.processed = 0
    index_progress.faces_found = 0
    index_progress.errors = 0
    index_progress.current_file = ""
    index_progress.message = "idle"
    index_progress.last_error = ""
    _wipe_dir(PHOTOS_DIR)
    _wipe_dir(EVENT_DIR)
    _wipe_dir(PEOPLE_DIR)
    _wipe_dir(DATA_DIR / "thumbs")
    yield


@pytest.fixture
def auth_store() -> AuthStore:
    return AuthStore()


@pytest.fixture
def client(monkeypatch, auth_store: AuthStore):
    monkeypatch.setattr("app.main.init_auth_db", lambda: None)

    def _session():
        return MemorySession(auth_store)

    monkeypatch.setattr("app.auth.routes.get_session", _session)
    monkeypatch.setattr("app.auth.deps.get_session", _session)

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def photographer(auth_store: AuthStore) -> User:
    user = User(
        id=uuid.uuid4(),
        first_name="Ada",
        last_name="Lovelace",
        email="ada@example.com",
        password_hash=hash_password("Secret123"),
        role="user",
        email_verified=True,
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    auth_store.users_by_id[user.id] = user
    auth_store.users_by_email[user.email] = user
    return user


@pytest.fixture
def auth_client(client, photographer: User):
    from app.auth.deps import get_current_user, get_current_user_id
    from app.main import app

    app.dependency_overrides[get_current_user_id] = lambda: str(photographer.id)
    app.dependency_overrides[get_current_user] = lambda: photographer
    yield client
    app.dependency_overrides.clear()


def png_bytes(size: tuple[int, int] = (16, 16), color: str = "red") -> bytes:
    buf = BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture
def tiny_png() -> bytes:
    return png_bytes()
