from io import BytesIO
from zipfile import ZipFile

import numpy as np
from fastapi.testclient import TestClient

from app import db
from app.config import EVENT_DIR, PEOPLE_DIR, REFRESH_COOKIE_NAME
from app.db import EMBEDDING_DIM
from app.face_engine import DetectedFace
from app.indexer import save_upload_bytes
from tests.fakes import AuthStore


def _embedding(seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    vec = rng.standard_normal(EMBEDDING_DIM).astype(np.float32)
    return vec / np.linalg.norm(vec)


def test_health(client: TestClient):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"ok": True, "service": "photon-api"}


def test_featured_empty(client: TestClient):
    response = client.get("/api/featured")
    assert response.status_code == 200
    assert response.json() == {"hero_url": None, "photo_id": None}


def test_featured_with_photo(client: TestClient, tiny_png: bytes):
    photo_id = save_upload_bytes(tiny_png, "hero.png")
    response = client.get("/api/featured")
    assert response.status_code == 200
    body = response.json()
    assert body["photo_id"] == photo_id
    assert body["hero_url"] == f"/photos/{photo_id}"


def test_photos_requires_auth(client: TestClient):
    response = client.get("/api/photos")
    assert response.status_code == 401


def test_photos_list(auth_client: TestClient, tiny_png: bytes):
    save_upload_bytes(tiny_png, "one.png")
    save_upload_bytes(tiny_png, "two.png")
    response = auth_client.get("/api/photos?limit=1&offset=0")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert body["limit"] == 1
    assert len(body["photos"]) == 1
    assert "thumb_url" in body["photos"][0]


def test_index_status(client: TestClient):
    response = client.get("/api/index/status")
    assert response.status_code == 200
    body = response.json()
    assert body["total_photos"] == 0
    assert "people" in body
    assert "event_dir" in body


def test_upload_requires_auth(client: TestClient, tiny_png: bytes):
    response = client.post(
        "/api/upload",
        files=[("files", ("shot.png", tiny_png, "image/png"))],
    )
    assert response.status_code == 401


def test_upload_images_and_skip_unknown(auth_client: TestClient, tiny_png: bytes, monkeypatch):
    monkeypatch.setattr("app.main.start_indexing", lambda: True)
    response = auth_client.post(
        "/api/upload",
        files=[
            ("files", ("shot.png", tiny_png, "image/png")),
            ("files", ("notes.txt", b"hi", "text/plain")),
        ],
    )
    assert response.status_code == 200
    body = response.json()
    assert body["added"] == 1
    assert body["skipped"] == 1
    assert body["indexing_started"] is True


def test_upload_zip(auth_client: TestClient, tiny_png: bytes, monkeypatch):
    monkeypatch.setattr("app.main.start_indexing", lambda: False)
    buf = BytesIO()
    with ZipFile(buf, "w") as zf:
        zf.writestr("keep.png", tiny_png)
    buf.seek(0)
    response = auth_client.post(
        "/api/upload",
        files=[("files", ("album.zip", buf.getvalue(), "application/zip"))],
    )
    assert response.status_code == 200
    body = response.json()
    assert body["added"] == 1
    assert body["from_zip"] == 1


def test_scan_and_reset_require_auth(client: TestClient):
    assert client.post("/api/scan").status_code == 401
    assert client.post("/api/scan/event").status_code == 401
    assert client.post("/api/index/start").status_code == 401
    assert client.post("/api/index/reset").status_code == 401
    assert client.post("/api/people/index").status_code == 401


def test_scan_event(auth_client: TestClient, tiny_png: bytes, monkeypatch):
    monkeypatch.setattr("app.main.start_indexing", lambda: True)
    (EVENT_DIR / "party.png").write_bytes(tiny_png)
    response = auth_client.post("/api/scan/event")
    assert response.status_code == 200
    body = response.json()
    assert body["added"] == 1
    assert body["indexing_started"] is True


def test_reset_index(auth_client: TestClient, tiny_png: bytes, monkeypatch):
    monkeypatch.setattr("app.main.start_indexing", lambda: False)
    pid = save_upload_bytes(tiny_png, "a.png")
    assert pid is not None
    db.mark_photo_indexed(pid, face_count=1)
    response = auth_client.post("/api/index/reset")
    assert response.status_code == 200
    assert response.json()["photos_queued"] == 1
    photo = db.get_photo(pid)
    assert photo is not None
    assert photo.indexed == 0


def test_people_list_and_missing_photo(client: TestClient, tiny_png: bytes):
    (PEOPLE_DIR / "Ada.png").write_bytes(tiny_png)
    response = client.get("/api/people")
    assert response.status_code == 200
    people = response.json()["people"]
    assert people[0]["slug"] == "ada"
    missing = client.get("/people/unknown/photo")
    assert missing.status_code == 404


def test_serve_person_photo(client: TestClient, tiny_png: bytes):
    path = PEOPLE_DIR / "Ada.png"
    path.write_bytes(tiny_png)
    client.get("/api/people")
    response = client.get("/people/ada/photo")
    assert response.status_code == 200
    assert response.content == tiny_png


def test_search_person_not_found(client: TestClient):
    assert client.post("/api/search/person/missing").status_code == 404


def test_search_person_without_face(client: TestClient, tiny_png: bytes, monkeypatch):
    (PEOPLE_DIR / "Ada.png").write_bytes(tiny_png)
    client.get("/api/people")
    monkeypatch.setattr("app.main.index_people", lambda: {"people_indexed": 0})
    response = client.post("/api/search/person/ada")
    assert response.status_code == 400
    assert "No face" in response.json()["detail"]


def test_search_person_matches(client: TestClient, tiny_png: bytes):
    (PEOPLE_DIR / "Ada.png").write_bytes(tiny_png)
    client.get("/api/people")
    person = db.get_person_by_slug("ada")
    assert person is not None
    query = _embedding(1)
    db.set_person_embedding(person.id, query, face_count=1, error=None)

    pid = save_upload_bytes(tiny_png, "hit.png")
    assert pid is not None
    db.insert_faces(pid, [(query, (0, 0, 10, 10), 1.0)])
    db.mark_photo_indexed(pid, face_count=1)

    response = client.post("/api/search/person/ada")
    assert response.status_code == 200
    body = response.json()
    assert body["matches"][0]["photo_id"] == pid
    assert "Ada" in body["message"]


def test_search_rejects_bad_type_and_empty(client: TestClient):
    bad = client.post("/api/search", files={"file": ("notes.txt", b"hi", "text/plain")})
    assert bad.status_code == 400
    empty = client.post("/api/search", files={"file": ("face.png", b"", "image/png")})
    assert empty.status_code == 400


def test_search_no_face(client: TestClient, tiny_png: bytes, monkeypatch):
    monkeypatch.setattr("app.main.engine.read_image_bytes", lambda _data: np.zeros((8, 8, 3), np.uint8))
    monkeypatch.setattr("app.main.engine.detect", lambda _image: [])
    response = client.post("/api/search", files={"file": ("face.png", tiny_png, "image/png")})
    assert response.status_code == 200
    body = response.json()
    assert body["query_faces"] == 0
    assert body["matches"] == []


def test_search_no_indexed_faces(client: TestClient, tiny_png: bytes, monkeypatch):
    face = DetectedFace(embedding=_embedding(4), bbox=(0, 0, 1, 1), det_score=1.0)
    monkeypatch.setattr("app.main.engine.read_image_bytes", lambda _data: np.zeros((8, 8, 3), np.uint8))
    monkeypatch.setattr("app.main.engine.detect", lambda _image: [face])
    response = client.post("/api/search", files={"file": ("face.png", tiny_png, "image/png")})
    assert response.status_code == 200
    assert "No indexed faces" in response.json()["message"]


def test_search_finds_match(client: TestClient, tiny_png: bytes, monkeypatch):
    query = _embedding(9)
    pid = save_upload_bytes(tiny_png, "hit.png")
    assert pid is not None
    db.insert_faces(pid, [(query, (0, 0, 10, 10), 1.0)])
    face = DetectedFace(embedding=query, bbox=(0, 0, 1, 1), det_score=1.0)
    monkeypatch.setattr("app.main.engine.read_image_bytes", lambda _data: np.zeros((8, 8, 3), np.uint8))
    monkeypatch.setattr("app.main.engine.detect", lambda _image: [face])
    response = client.post("/api/search", files={"file": ("face.png", tiny_png, "image/png")})
    assert response.status_code == 200
    body = response.json()
    assert body["query_faces"] == 1
    assert body["matches"][0]["photo_id"] == pid


def test_serve_photo_and_thumb(client: TestClient, tiny_png: bytes):
    photo_id = save_upload_bytes(tiny_png, "shot.png")
    photo = client.get(f"/photos/{photo_id}")
    assert photo.status_code == 200
    thumb = client.get(f"/photos/{photo_id}/thumb")
    assert thumb.status_code == 200
    assert thumb.headers["content-type"] == "image/jpeg"
    assert client.get("/photos/999").status_code == 404
    assert client.get("/photos/999/thumb").status_code == 404


def test_signup_rejects_weak_password(client: TestClient):
    response = client.post(
        "/api/auth/signup",
        json={
            "firstName": "Ada",
            "lastName": "Lovelace",
            "email": "ada@example.com",
            "password": "short",
        },
    )
    assert response.status_code == 400
    assert "8 characters" in response.json()["detail"]


def test_signup_rejects_invalid_name(client: TestClient):
    response = client.post(
        "/api/auth/signup",
        json={
            "firstName": "Ada2",
            "lastName": "Lovelace",
            "email": "ada@example.com",
            "password": "Secret123",
        },
    )
    assert response.status_code == 400
    assert "First name" in response.json()["detail"]


def test_signup_login_me_refresh_logout(client: TestClient, auth_store: AuthStore):
    signup = client.post(
        "/api/auth/signup",
        json={
            "firstName": "Ada",
            "lastName": "Lovelace",
            "email": "Ada@Example.com",
            "password": "Secret123",
        },
    )
    assert signup.status_code == 201
    body = signup.json()
    assert body["success"] is True
    assert body["data"]["email"] == "ada@example.com"
    assert REFRESH_COOKIE_NAME in signup.cookies

    duplicate = client.post(
        "/api/auth/signup",
        json={
            "firstName": "Ada",
            "lastName": "Lovelace",
            "email": "ada@example.com",
            "password": "Secret123",
        },
    )
    assert duplicate.status_code == 400

    client.cookies.clear()
    bad_login = client.post(
        "/api/auth/login",
        json={"email": "ada@example.com", "password": "Wrong123"},
    )
    assert bad_login.status_code == 401

    login = client.post(
        "/api/auth/login",
        json={"email": "ada@example.com", "password": "Secret123"},
    )
    assert login.status_code == 200
    assert REFRESH_COOKIE_NAME in login.cookies

    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["data"]["email"] == "ada@example.com"

    refresh = client.post("/api/auth/refresh")
    assert refresh.status_code == 200
    assert refresh.json()["message"] == "Session refreshed"

    logout = client.post("/api/auth/logout")
    assert logout.status_code == 200
    assert logout.json()["success"] is True


def test_refresh_requires_session(client: TestClient):
    response = client.post("/api/auth/refresh")
    assert response.status_code == 401


def test_me_requires_session(client: TestClient):
    response = client.get("/api/auth/me")
    assert response.status_code == 401


def test_search_detect_failure(client: TestClient, tiny_png: bytes, monkeypatch):
    def _boom(_data):
        raise ValueError("corrupt")

    monkeypatch.setattr("app.main.engine.read_image_bytes", _boom)
    response = client.post("/api/search", files={"file": ("face.png", tiny_png, "image/png")})
    assert response.status_code == 400
    assert "Could not process image" in response.json()["detail"]
