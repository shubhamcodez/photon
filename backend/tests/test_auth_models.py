from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app.auth.models import RefreshToken, User, utc_now


def test_user_to_public():
    created = utc_now()
    user = User(
        id=uuid4(),
        first_name="Ada",
        last_name="Lovelace",
        email="ada@example.com",
        phone=None,
        password_hash="hash",
        email_verified=False,
        role="user",
        created_at=created,
        updated_at=created,
    )
    public = user.to_public()
    assert public["firstName"] == "Ada"
    assert public["lastName"] == "Lovelace"
    assert public["email"] == "ada@example.com"
    assert public["role"] == "user"
    assert public["emailVerified"] is False
    assert public["id"] == str(user.id)
    assert public["createdAt"] == created.isoformat()


def test_refresh_token_is_valid():
    token = RefreshToken(
        token="abc",
        user_id=uuid4(),
        device_id="dev",
        expires_at=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=1),
        revoked=False,
    )
    assert token.is_valid() is True


def test_refresh_token_invalid_when_revoked():
    token = RefreshToken(
        token="abc",
        user_id=uuid4(),
        device_id="dev",
        expires_at=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=1),
        revoked=True,
    )
    assert token.is_valid() is False


def test_refresh_token_invalid_when_expired():
    token = RefreshToken(
        token="abc",
        user_id=uuid4(),
        device_id="dev",
        expires_at=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(seconds=1),
        revoked=False,
    )
    assert token.is_valid() is False


def test_refresh_token_invalid_without_expiry():
    token = RefreshToken(
        token="abc",
        user_id=uuid4(),
        device_id="dev",
        expires_at=None,  # type: ignore[arg-type]
        revoked=False,
    )
    token.expires_at = None
    assert token.is_valid() is False
