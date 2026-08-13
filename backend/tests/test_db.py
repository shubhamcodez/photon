import numpy as np
import pytest

from app import db
from app.db import EMBEDDING_DIM, _pack_embedding, _unpack_embedding


def _embedding(seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    vec = rng.standard_normal(EMBEDDING_DIM).astype(np.float32)
    return vec / np.linalg.norm(vec)


def test_pack_embedding_rejects_wrong_dim():
    with pytest.raises(ValueError, match="512-d"):
        _pack_embedding(np.zeros(8, dtype=np.float32))


def test_pack_unpack_roundtrip():
    original = _embedding(1)
    restored = _unpack_embedding(_pack_embedding(original))
    np.testing.assert_array_equal(original, restored)


def test_insert_and_get_photo():
    photo_id = db.insert_photo("a.jpg", "A.JPG", "/tmp/a.jpg", 100, 80)
    assert photo_id == 1
    photo = db.get_photo(1)
    assert photo is not None
    assert photo.filename == "a.jpg"
    assert photo.original_name == "A.JPG"
    assert photo.width == 100
    assert photo.indexed == 0
    assert db.insert_photo("a.jpg", "dup", "/tmp/dup.jpg") is None
    assert db.photo_exists_by_filename("a.jpg") is True
    assert db.photo_exists_by_filename("missing.jpg") is False


def test_list_photos_newest_first_and_pagination():
    db.insert_photo("one.jpg", "one.jpg", "/tmp/one.jpg")
    db.insert_photo("two.jpg", "two.jpg", "/tmp/two.jpg")
    db.insert_photo("three.jpg", "three.jpg", "/tmp/three.jpg")
    photos, total = db.list_photos(limit=2, offset=0)
    assert total == 3
    assert [p.filename for p in photos] == ["three.jpg", "two.jpg"]
    photos, total = db.list_photos(limit=2, offset=2)
    assert total == 3
    assert [p.filename for p in photos] == ["one.jpg"]


def test_unindexed_mark_and_stats():
    pid = db.insert_photo("a.jpg", "a.jpg", "/tmp/a.jpg")
    assert pid is not None
    assert len(db.list_unindexed()) == 1
    db.mark_photo_indexed(pid, face_count=2)
    assert db.list_unindexed() == []
    stats = db.stats()
    assert stats["total_photos"] == 1
    assert stats["indexed_photos"] == 1
    assert stats["pending_photos"] == 0
    assert stats["total_faces"] == 0


def test_insert_faces_and_load_embeddings():
    pid = db.insert_photo("a.jpg", "a.jpg", "/tmp/a.jpg")
    assert pid is not None
    emb = _embedding(7)
    db.insert_faces(pid, [(emb, (1.0, 2.0, 3.0, 4.0), 0.9)])
    gallery, photo_ids = db.load_all_embeddings()
    assert gallery.shape == (1, EMBEDDING_DIM)
    assert photo_ids.tolist() == [pid]
    np.testing.assert_allclose(gallery[0], emb, rtol=1e-6)


def test_load_all_embeddings_empty():
    gallery, photo_ids = db.load_all_embeddings()
    assert gallery.shape == (0, EMBEDDING_DIM)
    assert photo_ids.shape == (0,)


def test_featured_photo_prefers_intimate_landscape():
    wide = db.insert_photo("wide.jpg", "wide.jpg", "/tmp/wide.jpg", 200, 100)
    tall = db.insert_photo("tall.jpg", "tall.jpg", "/tmp/tall.jpg", 100, 200)
    crowd = db.insert_photo("crowd.jpg", "crowd.jpg", "/tmp/crowd.jpg", 300, 200)
    assert wide and tall and crowd
    db.mark_photo_indexed(tall, face_count=1)
    db.mark_photo_indexed(crowd, face_count=8)
    db.mark_photo_indexed(wide, face_count=2)
    featured = db.get_featured_photo()
    assert featured is not None
    assert featured.id == wide


def test_featured_falls_back_to_any_indexed_face():
    pid = db.insert_photo("tall.jpg", "tall.jpg", "/tmp/tall.jpg", 100, 200)
    assert pid is not None
    db.mark_photo_indexed(pid, face_count=1)
    featured = db.get_featured_photo()
    assert featured is not None
    assert featured.id == pid


def test_featured_falls_back_to_any_photo():
    pid = db.insert_photo("raw.jpg", "raw.jpg", "/tmp/raw.jpg")
    featured = db.get_featured_photo()
    assert featured is not None
    assert featured.id == pid
    assert db.get_featured_photo() is not None


def test_featured_none_when_empty():
    assert db.get_featured_photo() is None


def test_people_crud_and_public_payload():
    pid = db.insert_person("ada", "Ada", "/tmp/ada.jpg")
    assert pid == 1
    assert db.insert_person("ada", "Ada", "/tmp/ada.jpg") is None
    person = db.get_person_by_slug("ada")
    assert person is not None
    assert person.name == "Ada"
    public = person.to_public()
    assert public["ready"] is False
    assert public["thumb_url"] == "/people/ada/photo"
    assert public["search_url"] == "/api/search/person/ada"

    emb = _embedding(3)
    db.set_person_embedding(pid, emb, face_count=1, error=None)
    person = db.get_person_by_slug("ada")
    assert person is not None
    assert person.face_count == 1
    assert person.to_public()["ready"] is True
    np.testing.assert_allclose(person.embedding_array(), emb, rtol=1e-6)
    assert db.list_people()[0].slug == "ada"


def test_reset_face_index_clears_embeddings():
    pid = db.insert_photo("a.jpg", "a.jpg", "/tmp/a.jpg")
    person_id = db.insert_person("ada", "Ada", "/tmp/ada.jpg")
    assert pid and person_id
    db.insert_faces(pid, [(_embedding(1), (0, 0, 1, 1), 1.0)])
    db.mark_photo_indexed(pid, face_count=1)
    db.set_person_embedding(person_id, _embedding(2), face_count=1, error=None)

    result = db.reset_face_index()
    assert result["deleted_faces"] == 1
    assert result["photos_queued"] == 1
    photo = db.get_photo(pid)
    assert photo is not None
    assert photo.indexed == 0
    assert photo.face_count == 0
    gallery, _ = db.load_all_embeddings()
    assert gallery.shape[0] == 0
    person = db.get_person_by_slug("ada")
    assert person is not None
    assert person.embedding is None
    assert person.embedding_array() is None
