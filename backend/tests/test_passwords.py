from app.auth.passwords import hash_password, validate_name, validate_password, verify_password


def test_hash_and_verify_roundtrip():
    hashed = hash_password("Secret123")
    assert hashed != "Secret123"
    assert verify_password(hashed, "Secret123") is True
    assert verify_password(hashed, "wrong-pass") is False


def test_verify_password_rejects_garbage_hash():
    assert verify_password("not-an-argon2-hash", "Secret123") is False


def test_validate_password_rules():
    assert validate_password("Secret123") == []
    errors = validate_password("short")
    assert any("8 characters" in e for e in errors)
    assert any("uppercase" in e for e in errors)
    assert any("number" in e for e in errors)
    assert "lowercase" not in " ".join(errors)


def test_validate_password_requires_lowercase_and_digit():
    assert any("lowercase" in e for e in validate_password("SECRET12"))
    assert any("number" in e for e in validate_password("SecretPass"))


def test_validate_name():
    assert validate_name("Ada") is True
    assert validate_name("O'Brien") is True
    assert validate_name("Anne-Marie") is True
    assert validate_name("A") is False
    assert validate_name("Ada2") is False
    assert validate_name("  ") is False
    assert validate_name("") is False
