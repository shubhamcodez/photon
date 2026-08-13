"""HttpOnly cookie for the opaque session token (same pattern as Exituity)."""

from __future__ import annotations

from typing import Any

from starlette.responses import JSONResponse, Response

from app.config import PHOTON_ENV, REFRESH_COOKIE_NAME, REFRESH_TOKEN_MAX_AGE_SECONDS


def _cookie_secure() -> bool:
    return PHOTON_ENV == "production"


def refresh_cookie_set_kwargs() -> dict[str, Any]:
    return {
        "httponly": True,
        "secure": _cookie_secure(),
        "samesite": "lax",
        "path": "/",
        "max_age": REFRESH_TOKEN_MAX_AGE_SECONDS,
    }


def attach_refresh_cookie(response: Response, token: str) -> Response:
    kw = refresh_cookie_set_kwargs()
    response.set_cookie(
        REFRESH_COOKIE_NAME,
        token,
        max_age=kw["max_age"],
        httponly=kw["httponly"],
        secure=kw["secure"],
        samesite=kw["samesite"],
        path=kw["path"],
    )
    return response


def clear_refresh_cookie(response: Response) -> Response:
    response.delete_cookie(
        REFRESH_COOKIE_NAME,
        path="/",
        httponly=True,
        secure=_cookie_secure(),
        samesite="lax",
    )
    return response


def json_response_with_refresh_cookie(
    content: dict, token: str, status_code: int = 200
) -> JSONResponse:
    response = JSONResponse(content=content, status_code=status_code)
    attach_refresh_cookie(response, token)
    return response
