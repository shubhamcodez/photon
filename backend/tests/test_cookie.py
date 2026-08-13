from fastapi.responses import JSONResponse

from app.auth.cookie import (
    attach_refresh_cookie,
    clear_refresh_cookie,
    json_response_with_refresh_cookie,
    refresh_cookie_set_kwargs,
)
from app.config import REFRESH_COOKIE_NAME, REFRESH_TOKEN_MAX_AGE_SECONDS


def test_cookie_kwargs_are_httponly_lax_in_development():
    kwargs = refresh_cookie_set_kwargs()
    assert kwargs["httponly"] is True
    assert kwargs["secure"] is False
    assert kwargs["samesite"] == "lax"
    assert kwargs["path"] == "/"
    assert kwargs["max_age"] == REFRESH_TOKEN_MAX_AGE_SECONDS


def test_cookie_secure_in_production(monkeypatch):
    monkeypatch.setattr("app.auth.cookie.PHOTON_ENV", "production")
    assert refresh_cookie_set_kwargs()["secure"] is True


def test_attach_and_clear_refresh_cookie():
    response = JSONResponse({"ok": True})
    attach_refresh_cookie(response, "token-value")
    header = response.headers.get("set-cookie", "")
    assert REFRESH_COOKIE_NAME in header
    assert "token-value" in header
    assert "HttpOnly" in header

    clear_refresh_cookie(response)
    cookies = [
        value.decode()
        for key, value in response.raw_headers
        if key.lower() == b"set-cookie"
    ]
    assert any(REFRESH_COOKIE_NAME in item for item in cookies)
    assert any("max-age=0" in item.lower() for item in cookies)


def test_json_response_with_refresh_cookie_sets_status():
    response = json_response_with_refresh_cookie({"success": True}, "abc", status_code=201)
    assert response.status_code == 201
    assert REFRESH_COOKIE_NAME in response.headers.get("set-cookie", "")
