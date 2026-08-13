from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.auth.deps import (
    extract_user_id_from_token,
    get_current_user_id,
    get_optional_user_id,
    invalidate_token_cache,
    raw_refresh_token_from_request,
)
from app.auth.models import RefreshToken
from app.config import REFRESH_COOKIE_NAME
from tests.fakes import AuthStore, MemorySession


def _request(*, cookie: str | None = None, authorization: str | None = None) -> Request:
    headers = []
    if cookie:
        headers.append((b"cookie", cookie.encode()))
    if authorization:
        headers.append((b"authorization", authorization.encode()))
    return Request({"type": "http", "headers": headers, "method": "GET", "path": "/"})


def test_raw_token_prefers_cookie_over_bearer():
    request = _request(
        cookie=f"{REFRESH_COOKIE_NAME}=cookie-token",
        authorization="Bearer header-token",
    )
    assert raw_refresh_token_from_request(request) == "cookie-token"


def test_raw_token_from_bearer_when_no_cookie():
    request = _request(authorization="Bearer   abc-123  ")
    assert raw_refresh_token_from_request(request) == "abc-123"


def test_raw_token_missing():
    assert raw_refresh_token_from_request(_request()) is None
    assert raw_refresh_token_from_request(_request(authorization="Token abc")) is None


def test_get_current_user_id_raises_without_token():
    with pytest.raises(HTTPException) as exc:
        get_current_user_id(_request())
    assert exc.value.status_code == 401


def test_get_optional_user_id_returns_none_without_token():
    assert get_optional_user_id(_request()) is None


def test_invalid_uuid_token_is_ignored(auth_store: AuthStore, monkeypatch):
    monkeypatch.setattr("app.auth.deps.get_session", lambda: MemorySession(auth_store))
    request = _request(cookie=f"{REFRESH_COOKIE_NAME}=not-a-uuid")
    assert extract_user_id_from_token(request) is None


def test_valid_token_resolves_user_and_caches(auth_store: AuthStore, monkeypatch):
    user_id = uuid4()
    token = str(uuid4())
    auth_store.tokens[token] = RefreshToken(
        token=token,
        user_id=user_id,
        device_id="dev",
        expires_at=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=1),
        revoked=False,
    )
    monkeypatch.setattr("app.auth.deps.get_session", lambda: MemorySession(auth_store))

    request = _request(cookie=f"{REFRESH_COOKIE_NAME}={token}")
    assert extract_user_id_from_token(request) == str(user_id)
    assert request.state.user_id == str(user_id)

    # Cached path should not need the store
    auth_store.tokens.clear()
    cached_request = _request(cookie=f"{REFRESH_COOKIE_NAME}={token}")
    assert extract_user_id_from_token(cached_request) == str(user_id)

    invalidate_token_cache(token)
    missed = _request(cookie=f"{REFRESH_COOKIE_NAME}={token}")
    assert extract_user_id_from_token(missed) is None


def test_revoked_token_is_rejected(auth_store: AuthStore, monkeypatch):
    token = str(uuid4())
    auth_store.tokens[token] = RefreshToken(
        token=token,
        user_id=uuid4(),
        device_id="dev",
        expires_at=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=1),
        revoked=True,
    )
    monkeypatch.setattr("app.auth.deps.get_session", lambda: MemorySession(auth_store))
    request = _request(cookie=f"{REFRESH_COOKIE_NAME}={token}")
    assert extract_user_id_from_token(request) is None


def test_token_cache_disabled(monkeypatch):
    monkeypatch.setattr("app.auth.deps.AUTH_TOKEN_CACHE_TTL", 0)
    from app.auth import deps

    deps._token_cache["x"] = ("user", 0.0)
    assert deps._token_cache_get("x") is None
    deps._token_cache_put("y", "user")
    assert "y" not in deps._token_cache
    deps._token_cache.clear()
