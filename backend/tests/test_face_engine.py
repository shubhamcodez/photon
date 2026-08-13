import numpy as np

from app.db import EMBEDDING_DIM
from app.face_engine import cosine_match, l2_normalize


def _unit(vec: list[float]) -> np.ndarray:
    arr = np.zeros(EMBEDDING_DIM, dtype=np.float32)
    arr[: len(vec)] = vec
    return arr


def test_l2_normalize():
    vectors = np.array([[3.0, 4.0], [0.0, 0.0]], dtype=np.float32)
    out = l2_normalize(vectors)
    np.testing.assert_allclose(out[0], [0.6, 0.8], rtol=1e-5)
    assert np.isfinite(out[1]).all()


def test_cosine_match_empty_gallery():
    query = _unit([1.0])
    gallery = np.zeros((0, EMBEDDING_DIM), dtype=np.float32)
    photo_ids = np.zeros((0,), dtype=np.int64)
    assert cosine_match(query, gallery, photo_ids) == []


def test_cosine_match_ranks_unique_photos_above_threshold():
    query = _unit([1.0, 0.0])
    gallery = np.stack(
        [
            _unit([1.0, 0.0]),
            _unit([0.95, 0.05]),
            _unit([0.0, 1.0]),
            _unit([0.99, 0.0]),
        ]
    )
    photo_ids = np.array([10, 10, 20, 30], dtype=np.int64)
    ranked = cosine_match(query, gallery, photo_ids, threshold=0.5, limit=10)
    ids = [pid for pid, _score in ranked]
    assert ids[0] == 10
    assert 30 in ids
    assert 20 not in ids
    scores = {pid: score for pid, score in ranked}
    assert scores[10] >= scores[30]


def test_cosine_match_respects_limit():
    query = _unit([1.0])
    gallery = np.stack([_unit([1.0]), _unit([0.9]), _unit([0.8])])
    photo_ids = np.array([1, 2, 3], dtype=np.int64)
    ranked = cosine_match(query, gallery, photo_ids, threshold=0.0, limit=2)
    assert len(ranked) == 2
    assert ranked[0][0] == 1
