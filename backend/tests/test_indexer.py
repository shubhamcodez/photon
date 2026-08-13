from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from app import db
from app.config import DATA_DIR, EVENT_DIR, IMAGE_EXTENSIONS, PHOTOS_DIR
from app.indexer import (
    IndexProgress,
    get_status,
    ingest_zip,
    is_ignored_name,
    register_image_in_place,
    save_upload_bytes,
    save_upload_file,
    scan_event_dir,
    scan_photos_dir,
    start_indexing,
    _unique_filename,
)


def test_is_ignored_name():
    assert is_ignored_name("._hidden.jpg") is True
    assert is_ignored_name(".DS_Store") is True
    assert is_ignored_name("Thumbs.db") is True
    assert is_ignored_name("desktop.ini") is True
    assert is_ignored_name("photo.jpg") is False


def test_unique_filename_sanitizes_and_keeps_extension():
    name = _unique_filename("My Photo!.JPG")
    assert name.lower().endswith(".jpg")
    assert name.startswith("My_Photo_")
    assert _unique_filename("My Photo!.JPG") != name


def test_save_upload_file_registers_image(tiny_png: bytes):
    photo_id = save_upload_file(BytesIO(tiny_png), "hello world.png")
    assert photo_id is not None
    photo = db.get_photo(photo_id)
    assert photo is not None
    assert photo.original_name == "hello world.png"
    assert photo.width == 16
    assert Path(photo.path).is_file()
    assert Path(photo.path).suffix == ".png"


def test_save_upload_rejects_non_image():
    assert save_upload_file(BytesIO(b"nope"), "notes.txt") is None
    assert save_upload_bytes(b"nope", "notes.txt") is None


def test_ingest_zip_skips_junk(tiny_png: bytes):
    buf = BytesIO()
    with ZipFile(buf, "w") as zf:
        zf.writestr("album/keep.png", tiny_png)
        zf.writestr("album/.hidden.png", tiny_png)
        zf.writestr("album/readme.txt", b"hi")
        zf.writestr("album/", b"")
    buf.seek(0)
    added = ingest_zip(buf, "album.zip")
    assert added == 1
    assert db.stats()["total_photos"] == 1


def test_scan_photos_dir_and_event_dir(tiny_png: bytes):
    (PHOTOS_DIR / "local.png").write_bytes(tiny_png)
    (PHOTOS_DIR / "._skip.png").write_bytes(tiny_png)
    (PHOTOS_DIR / "notes.txt").write_text("no")
    assert scan_photos_dir() == 1
    assert scan_photos_dir() == 0

    nested = EVENT_DIR / "day1"
    nested.mkdir()
    (nested / "event.png").write_bytes(tiny_png)
    assert scan_event_dir() == 1
    photo = db.get_photo(2)
    assert photo is not None
    assert photo.filename == "event/event.png"


def test_register_image_in_place_skips_missing_and_duplicates(tiny_png: bytes):
    missing = DATA_DIR / "gone.jpg"
    assert register_image_in_place(missing) is None
    path = DATA_DIR / "shot.png"
    path.write_bytes(tiny_png)
    assert register_image_in_place(path) is not None
    assert register_image_in_place(path) is None


def test_start_indexing_false_when_nothing_pending():
    assert start_indexing() is False
    assert get_status()["message"] == "nothing to index"


def test_index_progress_percent():
    progress = IndexProgress(total=4, processed=1)
    payload = progress.to_dict()
    assert payload["percent"] == 25.0
    assert payload["running"] is False
    empty = IndexProgress().to_dict()
    assert empty["percent"] == 0.0


def test_image_extensions_cover_common_types():
    assert {".jpg", ".jpeg", ".png", ".webp"}.issubset(IMAGE_EXTENSIONS)
