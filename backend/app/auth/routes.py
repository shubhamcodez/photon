"""Signup, login, logout, and session refresh."""

from __future__ import annotations

import hashlib
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, EmailStr, Field

from app.auth.cookie import (
    attach_refresh_cookie,
    clear_refresh_cookie,
    json_response_with_refresh_cookie,
)
from app.auth.deps import (
    get_current_user,
    invalidate_token_cache,
    raw_refresh_token_from_request,
)
from app.auth.models import RefreshToken, User
from app.auth.passwords import hash_password, validate_name, validate_password, verify_password
from app.auth.pg import get_session
from app.config import REFRESH_TOKEN_MAX_AGE_SECONDS

logger = logging.getLogger("photon.auth")
router = APIRouter(prefix="/api/auth", tags=["Auth"])
REFRESH_TOKEN_EXPIRY = timedelta(seconds=REFRESH_TOKEN_MAX_AGE_SECONDS)


class SignupRequest(BaseModel):
    firstName: str = Field(min_length=2, max_length=100)
    lastName: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str
    phone: Optional[str] = None
    device_id: Optional[str] = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    device_id: Optional[str] = None


class LogoutRequest(BaseModel):
    device_id: Optional[str] = None


def _device_id(request: Request, data: Optional[dict[str, Any]] = None) -> str:
    device_id = (data or {}).get("device_id")
    if device_id:
        return str(device_id)
    user_agent = request.headers.get("User-Agent", "unknown")
    ip_address = request.client.host if request.client else "unknown"
    return hashlib.md5(f"{ip_address}:{user_agent}".encode()).hexdigest()


def _issue_token(session, user_id: uuid.UUID, device_id: str, *, revoke_existing: bool) -> str:
    if revoke_existing:
        existing = (
            session.query(RefreshToken)
            .filter_by(user_id=user_id, device_id=device_id, revoked=False)
            .all()
        )
        revoked_at = datetime.now(timezone.utc).replace(tzinfo=None)
        for row in existing:
            row.revoked = True
            row.revoked_at = revoked_at
            invalidate_token_cache(row.token)

    token = str(uuid.uuid4())
    session.add(
        RefreshToken(
            token=token,
            user_id=user_id,
            device_id=device_id,
            expires_at=datetime.now(timezone.utc).replace(tzinfo=None) + REFRESH_TOKEN_EXPIRY,
        )
    )
    session.commit()
    return token


def _auth_payload(user: User, message: str) -> dict[str, Any]:
    return {
        "success": True,
        "message": message,
        "expires_in": int(REFRESH_TOKEN_EXPIRY.total_seconds()),
        "data": user.to_public(),
    }


@router.post("/signup", status_code=status.HTTP_201_CREATED)
def signup(request: Request, body: SignupRequest):
    pw_errors = validate_password(body.password)
    if pw_errors:
        raise HTTPException(status_code=400, detail="; ".join(pw_errors))
    if not validate_name(body.firstName):
        raise HTTPException(
            status_code=400,
            detail="First name can only contain letters, spaces, hyphens, and apostrophes",
        )
    if not validate_name(body.lastName):
        raise HTTPException(
            status_code=400,
            detail="Last name can only contain letters, spaces, hyphens, and apostrophes",
        )

    email = str(body.email).strip().lower()
    session = get_session()
    try:
        if session.query(User).filter_by(email=email).first():
            raise HTTPException(status_code=400, detail="This email is already registered")

        phone = body.phone.strip() if body.phone else None
        user = User(
            first_name=body.firstName.strip(),
            last_name=body.lastName.strip(),
            email=email,
            phone=phone or None,
            password_hash=hash_password(body.password),
            email_verified=False,
            role="user",
        )
        session.add(user)
        session.flush()
        token = _issue_token(
            session, user.id, _device_id(request, body.model_dump()), revoke_existing=False
        )
        payload = _auth_payload(user, "Account created. You are signed in.")
        return json_response_with_refresh_cookie(payload, token, status_code=201)
    except HTTPException:
        session.rollback()
        raise
    except Exception:
        session.rollback()
        logger.exception("Signup failed")
        raise HTTPException(status_code=500, detail="Could not create account")
    finally:
        session.close()


@router.post("/login")
def login(request: Request, body: LoginRequest):
    email = str(body.email).strip().lower()
    session = get_session()
    try:
        user = session.query(User).filter_by(email=email).first()
        if not user or not verify_password(user.password_hash, body.password):
            raise HTTPException(status_code=401, detail="Invalid email or password")

        token = _issue_token(
            session, user.id, _device_id(request, body.model_dump()), revoke_existing=True
        )
        payload = _auth_payload(user, "Login successful")
        return json_response_with_refresh_cookie(payload, token)
    except HTTPException:
        session.rollback()
        raise
    except Exception:
        session.rollback()
        logger.exception("Login failed")
        raise HTTPException(status_code=500, detail="Could not sign in")
    finally:
        session.close()


@router.post("/logout")
def logout(request: Request, body: LogoutRequest | None = None):
    token = raw_refresh_token_from_request(request)
    session = get_session()
    try:
        if token:
            row = session.query(RefreshToken).filter_by(token=token, revoked=False).first()
            if row:
                row.revoked = True
                row.revoked_at = datetime.now(timezone.utc).replace(tzinfo=None)
                session.commit()
                invalidate_token_cache(token)
    finally:
        session.close()

    response = JSONResponse({"success": True, "message": "Signed out"})
    clear_refresh_cookie(response)
    return response


@router.post("/refresh")
def refresh(request: Request):
    token = raw_refresh_token_from_request(request)
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required")

    session = get_session()
    try:
        row = (
            session.query(RefreshToken)
            .filter(RefreshToken.token == token, RefreshToken.revoked.is_(False))
            .first()
        )
        if not row or not row.is_valid():
            raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")
        user = session.query(User).filter_by(id=row.user_id).first()
        if not user:
            raise HTTPException(status_code=401, detail="User not found")
        payload = _auth_payload(user, "Session refreshed")
        response = JSONResponse(payload)
        attach_refresh_cookie(response, token)
        return response
    finally:
        session.close()


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {"success": True, "data": user.to_public()}
