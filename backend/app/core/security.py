"""Authentication, Argon2id hashing, JWT validation, CSRF, and RBAC helpers."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Callable

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import CSRF_COOKIE_NAME, REFRESH_COOKIE_NAME, settings
from app.db.database import get_db
from app.db.models import User

ROLE_ADMIN = "ADMIN"
ROLE_ANALYST = "ANALYST"
ROLE_VIEWER = "VIEWER"
VALID_ROLES = (ROLE_ADMIN, ROLE_ANALYST, ROLE_VIEWER)

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
JWT_ALGORITHM = "HS256"
MIN_JWT_SECRET_LEN = 32

_password_hasher = PasswordHasher(time_cost=2, memory_cost=65536, parallelism=2)
_bearer_scheme = HTTPBearer(auto_error=False)


class AuthConfigError(RuntimeError):
    """Raised when required authentication configuration (JWT_SECRET_KEY) is missing or weak."""


def _require_jwt_secret() -> str:
    secret = settings.jwt_secret_key
    if not secret or len(secret) < MIN_JWT_SECRET_LEN:
        raise AuthConfigError(
            "JWT_SECRET_KEY is missing or shorter than 32 characters. "
            "Configure a strong random JWT_SECRET_KEY in backend/.env."
        )
    return secret


def validate_email(email: str) -> str:
    cleaned = (email or "").strip().lower()
    if not EMAIL_RE.match(cleaned) or len(cleaned) > 254:
        raise ValueError("Please provide a valid email address.")
    return cleaned


def validate_password_strength(password: str) -> None:
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if len(password) > 128:
        raise ValueError("Password must not exceed 128 characters.")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise ValueError("Password must contain at least one letter and one number.")


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False
    except Exception:
        return False


def hash_refresh_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_opaque_token() -> str:
    return secrets.token_urlsafe(32)


def create_access_token(user: User) -> tuple[str, int]:
    """Create a short-lived signed HS256 JWT access token."""
    secret = _require_jwt_secret()
    now = datetime.now(timezone.utc)
    expires_in = settings.jwt_access_expire_minutes * 60
    payload = {
        "sub": user.id,
        "email": user.email,
        "role": user.role,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_in)).timestamp()),
    }
    token = jwt.encode(payload, secret, algorithm=JWT_ALGORITHM)
    return token, expires_in


def decode_access_token(token: str) -> dict:
    secret = _require_jwt_secret()
    try:
        payload = jwt.decode(token, secret, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Access token has expired.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid access token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    if payload.get("type") != "access" or not payload.get("sub"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid access token type.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return payload


def verify_csrf_double_submit(request: Request) -> None:
    """Enforce double-submit CSRF cookie + X-CSRF-Token header on cookie-authenticated endpoints."""
    cookie_token = request.cookies.get(CSRF_COOKIE_NAME)
    header_token = request.headers.get("X-CSRF-Token")
    if not cookie_token or not header_token or not hmac.compare_digest(cookie_token, header_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF token validation failed.",
        )


def set_auth_cookies(response, raw_refresh: str, csrf_token: str) -> None:  # noqa: ANN001
    max_age = settings.jwt_refresh_expire_days * 86400
    samesite_mode = "none" if settings.cookie_secure else "lax"
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_refresh,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=samesite_mode,
        max_age=max_age,
        path="/api/v1/auth",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=samesite_mode,
        max_age=max_age,
        path="/",
    )


def clear_auth_cookies(response) -> None:  # noqa: ANN001
    samesite_mode = "none" if settings.cookie_secure else "lax"
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path="/api/v1/auth",
        secure=settings.cookie_secure,
        samesite=samesite_mode,
    )
    response.delete_cookie(
        key=CSRF_COOKIE_NAME,
        path="/",
        secure=settings.cookie_secure,
        samesite=samesite_mode,
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = decode_access_token(credentials.credentials)
    except AuthConfigError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    user = db.get(User, str(payload["sub"]))
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is inactive or no longer exists.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def require_roles(*allowed_roles: str) -> Callable[[User], User]:
    """Dependency enforcing backend role-based access control."""

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this action.",
            )
        return current_user

    return _checker


class SlidingWindowRateLimiter:
    """Thread-safe in-memory per-IP rate limiter for authentication endpoints."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, max_requests: int | None = None, window_seconds: int | None = None) -> None:
        limit = max_requests if max_requests is not None else settings.auth_rate_limit_max
        window = window_seconds if window_seconds is not None else settings.auth_rate_limit_window_seconds
        now = time.monotonic()
        cutoff = now - window
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, int(window - (now - bucket[0])))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many authentication attempts. Please try again later.",
                    headers={"Retry-After": str(retry_after)},
                )
            bucket.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


auth_rate_limiter = SlidingWindowRateLimiter()
