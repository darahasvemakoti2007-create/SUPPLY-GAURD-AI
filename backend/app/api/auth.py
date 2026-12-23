"""Authentication API endpoints (register, login, refresh, logout, profile, password change)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import REFRESH_COOKIE_NAME, settings
from app.core.security import (
    ROLE_ANALYST,
    AuthConfigError,
    auth_rate_limiter,
    clear_auth_cookies,
    create_access_token,
    generate_opaque_token,
    get_current_user,
    hash_password,
    hash_refresh_token,
    set_auth_cookies,
    validate_email,
    validate_password_strength,
    verify_csrf_double_submit,
    verify_password,
)
from app.db.database import get_db
from app.db.models import RefreshToken, User

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


class RegisterRequest(BaseModel):
    """Public registration payload. Role is always assigned server-side as ANALYST."""

    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=1, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


def _client_key(request: Request, suffix: str) -> str:
    host = request.client.host if request.client else "unknown"
    return f"{host}:{suffix}"


def _iso_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def serialize_user(user: User) -> dict[str, Any]:
    """Return safe public user fields (never exposes password_hash or secrets)."""
    return {
        "id": user.id,
        "email": user.email,
        "role": user.role,
        "is_active": user.is_active,
        "created_at": _iso_utc(user.created_at),
        "updated_at": _iso_utc(user.updated_at),
    }


def _issue_session_tokens(
    db: Session,
    user: User,
    response: Response,
    replaced_token: RefreshToken | None = None,
) -> dict[str, Any]:
    try:
        access_token, expires_in = create_access_token(user)
    except AuthConfigError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    raw_refresh = generate_opaque_token()
    csrf_token = generate_opaque_token()
    now = datetime.now(timezone.utc)
    refresh_row = RefreshToken(
        user_id=user.id,
        token_hash=hash_refresh_token(raw_refresh),
        expires_at=now + timedelta(days=settings.jwt_refresh_expire_days),
    )
    db.add(refresh_row)
    db.flush()

    if replaced_token is not None:
        replaced_token.revoked_at = now
        replaced_token.replaced_by_id = refresh_row.id

    db.commit()
    db.refresh(refresh_row)
    set_auth_cookies(response, raw_refresh, csrf_token)

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": expires_in,
        "user": serialize_user(user),
    }


def _revoke_all_user_tokens(db: Session, user_id: str) -> None:
    now = datetime.now(timezone.utc)
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Register a new standard ANALYST account and start an authenticated session."""
    auth_rate_limiter.check(_client_key(request, "register"))
    try:
        email = validate_email(payload.email)
        validate_password_strength(payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    existing = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        role=ROLE_ANALYST,
        is_active=True,
    )
    db.add(user)
    try:
        db.commit()
        db.refresh(user)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from exc

    session_data = _issue_session_tokens(db, user, response)
    return {"success": True, "data": session_data}


@router.post("/login")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Authenticate with email and password, returning a short-lived access token and refresh cookie."""
    auth_rate_limiter.check(_client_key(request, "login"))
    email = (payload.email or "").strip().lower()
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()

    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated.",
        )

    session_data = _issue_session_tokens(db, user, response)
    return {"success": True, "data": session_data}


@router.post("/refresh")
def refresh_session(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Rotate refresh token cookie and issue a fresh access JWT. Detects token reuse."""
    auth_rate_limiter.check(_client_key(request, "refresh"))
    verify_csrf_double_submit(request)

    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if not raw_refresh:
        clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token missing.",
        )

    token_hash = hash_refresh_token(raw_refresh)
    token_row = db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    ).scalar_one_or_none()

    if token_row is None:
        clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token.",
        )

    # Reuse detection: if an already-revoked token is presented, revoke all tokens for this user.
    if token_row.revoked_at is not None:
        _revoke_all_user_tokens(db, token_row.user_id)
        db.commit()
        clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token reuse detected. Please sign in again.",
        )

    now = datetime.now(timezone.utc)
    expires_at = token_row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        token_row.revoked_at = now
        db.commit()
        clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has expired.",
        )

    user = db.get(User, token_row.user_id)
    if user is None or not user.is_active:
        token_row.revoked_at = now
        db.commit()
        clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is inactive or no longer exists.",
        )

    session_data = _issue_session_tokens(db, user, response, replaced_token=token_row)
    return {"success": True, "data": session_data}


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Revoke the current refresh token cookie and clear authentication cookies."""
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if raw_refresh:
        verify_csrf_double_submit(request)
        token_hash = hash_refresh_token(raw_refresh)
        token_row = db.execute(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        ).scalar_one_or_none()
        if token_row is not None and token_row.revoked_at is None:
            token_row.revoked_at = datetime.now(timezone.utc)
            db.commit()
    clear_auth_cookies(response)
    return {"success": True, "data": {"logged_out": True}}


@router.get("/me")
def get_me(current_user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Return the authenticated user's profile."""
    return {"success": True, "data": serialize_user(current_user)}


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Change the authenticated user's password and revoke all prior refresh tokens."""
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )
    try:
        validate_password_strength(payload.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    current_user.password_hash = hash_password(payload.new_password)
    _revoke_all_user_tokens(db, current_user.id)
    session_data = _issue_session_tokens(db, current_user, response)
    return {"success": True, "data": session_data}
