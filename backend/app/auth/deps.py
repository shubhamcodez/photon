"""FastAPI auth dependencies: cookie/Bearer session → user_id."""

from __future__ import annotations

import logging
import threading
import time
import uuid
from typing import Optional

from fastapi import Depends, HTTPException, Request, status

from app.auth.models import RefreshToken, User
from app.auth.pg import get_session
from app.config import AUTH_TOKEN_CACHE_TTL, REFRESH_COOKIE_NAME

logger = logging.getLogger("photon.auth")

_TOKEN_CACHE_MAX_ENTRIES = 5000
_token_cache: dict[str, tuple[str, float]] = {}
_token_cache_lock = threading.Lock()


def _token_cache_get(token: str) -> Optional[str]:
    if AUTH_TOKEN_CACHE_TTL <= 0:
        return None
    now = time.monotonic()
    with _token_cache_lock:
        entry = _token_cache.get(token)
        if not entry:
            return None
        user_id, cached_at = entry
        if now - cached_at > AUTH_TOKEN_CACHE_TTL:
            _token_cache.pop(token, None)
            return None
        return user_id


def _token_cache_put(token: str, user_id: str) -> None:
    if AUTH_TOKEN_CACHE_TTL <= 0:
        return
    with _token_cache_lock:
        if len(_token_cache) >= _TOKEN_CACHE_MAX_ENTRIES:
            _token_cache.clear()
        _token_cache[token] = (user_id, time.monotonic())


def invalidate_token_cache(token: Optional[str] = None) -> None:
    with _token_cache_lock:
        if token is None:
            _token_cache.clear()
        else:
            _token_cache.pop(token, None)


def raw_refresh_token_from_request(request: Request) -> Optional[str]:
    cookie_token = request.cookies.get(REFRESH_COOKIE_NAME)
    if cookie_token:
        t = cookie_token.strip()
        if t:
            return t
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        parts = auth_header.split(" ", 1)
        if len(parts) > 1:
            t = parts[1].strip()
            if t:
                return t
    return None


def _user_id_for_token(token: str) -> Optional[str]:
    try:
        uuid.UUID(token)
    except ValueError:
        return None

    cached = _token_cache_get(token)
    if cached:
        return cached

    session = get_session()
    try:
        row = (
            session.query(RefreshToken)
            .filter(RefreshToken.token == token, RefreshToken.revoked.is_(False))
            .first()
        )
        if row and row.is_valid():
            user_id = str(row.user_id)
            _token_cache_put(token, user_id)
            return user_id
        return None
    finally:
        session.close()


def extract_user_id_from_token(request: Request) -> Optional[str]:
    cached = getattr(request.state, "user_id", None)
    if cached:
        return cached
    token = raw_refresh_token_from_request(request)
    if not token:
        return None
    user_id = _user_id_for_token(token)
    if user_id:
        request.state.user_id = user_id
    return user_id


def get_current_user_id(request: Request) -> str:
    if getattr(request.state, "user_id", None):
        return request.state.user_id
    user_id = extract_user_id_from_token(request)
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Sign in to continue.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    request.state.user_id = user_id
    return user_id


def get_optional_user_id(request: Request) -> Optional[str]:
    if getattr(request.state, "user_id", None):
        return request.state.user_id
    return extract_user_id_from_token(request)


def get_current_user(user_id: str = Depends(get_current_user_id)) -> User:
    session = get_session()
    try:
        user = session.query(User).filter(User.id == uuid.UUID(user_id)).first()
        if not user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
        session.expunge(user)
        return user
    finally:
        session.close()
