from app.config import PEOPLE_DIR
from app.people import display_name, list_people_files, slugify_name, sync_people_from_disk


def test_slugify_name():
    assert slugify_name("Ada Lovelace") == "ada-lovelace"
    assert slugify_name("  Anne-Marie  ") == "anne-marie"
    assert slugify_name("@@@") == "person"


def test_display_name():
    assert display_name("ada_lovelace") == "Ada Lovelace"
    assert display_name("anne-marie") == "Anne Marie"
    assert display_name("   ") == "Person"


def test_sync_people_from_disk_registers_new_files(tiny_png: bytes):
    (PEOPLE_DIR / "Ada Lovelace.png").write_bytes(tiny_png)
    (PEOPLE_DIR / "._skip.png").write_bytes(tiny_png)
    (PEOPLE_DIR / "notes.txt").write_text("no")
    files = list_people_files()
    assert [p.name for p in files] == ["Ada Lovelace.png"]
    assert sync_people_from_disk() == 1
    assert sync_people_from_disk() == 0
    from app import db

    person = db.get_person_by_slug("ada-lovelace")
    assert person is not None
    assert person.name == "Ada Lovelace"
