from PIL import Image

from app.config import DATA_DIR
from app.thumbs import THUMB_MAX, get_or_create_thumb, thumb_path


def test_get_or_create_thumb_writes_jpeg():
    source = DATA_DIR / "source.png"
    Image.new("RGB", (800, 600), "blue").save(source)
    out = get_or_create_thumb(42, source)
    assert out is not None
    assert out == thumb_path(42)
    assert out.is_file()
    with Image.open(out) as img:
        assert img.format == "JPEG"
        assert max(img.size) <= THUMB_MAX


def test_get_or_create_thumb_reuses_cache():
    source = DATA_DIR / "source.png"
    Image.new("RGB", (64, 64), "green").save(source)
    first = get_or_create_thumb(7, source)
    assert first is not None
    mtime = first.stat().st_mtime
    second = get_or_create_thumb(7, source)
    assert second == first
    assert second.stat().st_mtime == mtime


def test_get_or_create_thumb_missing_source():
    assert get_or_create_thumb(1, DATA_DIR / "missing.jpg") is None
