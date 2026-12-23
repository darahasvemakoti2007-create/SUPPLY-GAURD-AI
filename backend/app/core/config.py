"""Centralized backend configuration loaded from environment variables.

Uses ``python-dotenv`` (already installed) when a local ``backend/.env`` file
is present, without requiring external configuration frameworks.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[2]
ENV_FILE = BACKEND_DIR / ".env"

# Load local backend/.env if present; never override explicitly set process env vars
if ENV_FILE.exists():
    load_dotenv(ENV_FILE, override=False)

DEFAULT_CORS_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_GEMINI_TIMEOUT_SECONDS = 30.0
DEFAULT_DATABASE_URL = "sqlite:///data/db/supplyguard.db"
DEFAULT_JWT_ACCESS_EXPIRE_MINUTES = 15
DEFAULT_JWT_REFRESH_EXPIRE_DAYS = 7
DEFAULT_AUTH_RATE_LIMIT_MAX = 15
DEFAULT_AUTH_RATE_LIMIT_WINDOW_SECONDS = 60
REFRESH_COOKIE_NAME = "sg_refresh"
CSRF_COOKIE_NAME = "sg_csrf"


def _parse_cors_origins(raw: str | None) -> list[str]:
    if not raw or not raw.strip():
        return list(DEFAULT_CORS_ORIGINS)
    origins = [
        item.strip().rstrip("/")
        for item in raw.split(",")
        if item.strip() and item.strip() != "*"
    ]
    return origins or list(DEFAULT_CORS_ORIGINS)


def _resolve_backend_path(raw: str | None, default_rel: str) -> Path:
    value = (raw or "").strip() or default_rel
    candidate = Path(value)
    if candidate.is_absolute():
        return candidate.resolve()
    return (BACKEND_DIR / candidate).resolve()


def _parse_positive_float(raw: str | None, default: float) -> float:
    if not raw or not raw.strip():
        return default
    try:
        value = float(raw.strip())
        return value if value > 0 else default
    except ValueError:
        return default


def _resolve_database_url(raw: str | None, app_env: str = "development") -> str:
    """Normalize DATABASE_URL for SQLite (local default) and Neon/PostgreSQL (psycopg 3).

    Never logs or echoes the raw connection string (which may contain credentials).
    Raises ValueError in production when DATABASE_URL is missing or uses an invalid scheme.
    """
    value = (raw or "").strip()
    if not value:
        if app_env == "production":
            raise ValueError(
                "DATABASE_URL is required when APP_ENV=production. "
                "Configure a PostgreSQL URL (postgresql+psycopg://USER:PASSWORD@HOST/DATABASE?sslmode=require)."
            )
        value = DEFAULT_DATABASE_URL

    if value.startswith("sqlite"):
        if value.startswith("sqlite:///") and not value.startswith("sqlite:////") and value != "sqlite:///:memory:":
            rel = value[len("sqlite:///"):]
            abs_path = (BACKEND_DIR / rel).resolve()
            return f"sqlite:///{abs_path.as_posix()}"
        return value

    # Normalize standard PostgreSQL schemes to SQLAlchemy psycopg 3 driver
    if value.startswith("postgres://"):
        value = "postgresql+psycopg://" + value[len("postgres://"):]
    elif value.startswith("postgresql://"):
        value = "postgresql+psycopg://" + value[len("postgresql://"):]

    if value.startswith("postgresql+psycopg://"):
        parts = urlsplit(value)
        if not parts.hostname or not parts.path or parts.path == "/":
            raise ValueError(
                "Invalid PostgreSQL DATABASE_URL: hostname and database name are required."
            )
        query_items = dict(parse_qsl(parts.query, keep_blank_values=True))
        # Ensure SSL is required for Neon serverless endpoints when sslmode is not specified
        if parts.hostname.lower().endswith(".neon.tech") and "sslmode" not in query_items:
            query_items["sslmode"] = "require"
        normalized_query = urlencode(query_items)
        return urlunsplit((parts.scheme, parts.netloc, parts.path, normalized_query, parts.fragment))

    raise ValueError(
        "Unsupported DATABASE_URL scheme. Expected 'sqlite:///' (local) or 'postgresql+psycopg://' (PostgreSQL)."
    )


def _parse_bool(raw: str | None, default: bool = False) -> bool:
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _parse_positive_int(raw: str | None, default: int) -> int:
    if not raw or not raw.strip():
        return default
    try:
        value = int(raw.strip())
        return value if value > 0 else default
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings for the SUPPLYGUARD AI FastAPI backend."""

    app_env: str
    cors_origins: tuple[str, ...]
    data_dir: Path
    model_dir: Path
    database_url: str
    gemini_api_key: str | None
    gemini_model: str
    gemini_timeout_seconds: float
    jwt_secret_key: str | None
    jwt_access_expire_minutes: int
    jwt_refresh_expire_days: int
    cookie_secure: bool
    auth_rate_limit_max: int
    auth_rate_limit_window_seconds: int

    @classmethod
    def from_env(cls) -> "Settings":
        app_env = os.getenv("APP_ENV", "development").strip().lower() or "development"
        cors_origins = tuple(_parse_cors_origins(os.getenv("CORS_ORIGINS")))
        data_dir = _resolve_backend_path(os.getenv("DATA_DIR"), "data/synthetic")
        model_dir = _resolve_backend_path(os.getenv("MODEL_DIR"), "ml")
        database_url = _resolve_database_url(os.getenv("DATABASE_URL"), app_env=app_env)
        raw_key = (os.getenv("GEMINI_API_KEY") or "").strip()
        gemini_api_key = raw_key if raw_key else None
        gemini_model = (os.getenv("GEMINI_MODEL") or "").strip() or DEFAULT_GEMINI_MODEL
        gemini_timeout_seconds = _parse_positive_float(
            os.getenv("GEMINI_TIMEOUT_SECONDS"),
            DEFAULT_GEMINI_TIMEOUT_SECONDS,
        )
        raw_jwt = (os.getenv("JWT_SECRET_KEY") or "").strip()
        jwt_secret_key = raw_jwt if raw_jwt else None
        jwt_access_expire_minutes = _parse_positive_int(
            os.getenv("JWT_ACCESS_EXPIRE_MINUTES"),
            DEFAULT_JWT_ACCESS_EXPIRE_MINUTES,
        )
        jwt_refresh_expire_days = _parse_positive_int(
            os.getenv("JWT_REFRESH_EXPIRE_DAYS"),
            DEFAULT_JWT_REFRESH_EXPIRE_DAYS,
        )
        cookie_secure = _parse_bool(os.getenv("COOKIE_SECURE"), default=(app_env == "production"))
        auth_rate_limit_max = _parse_positive_int(
            os.getenv("AUTH_RATE_LIMIT_MAX"),
            DEFAULT_AUTH_RATE_LIMIT_MAX,
        )
        auth_rate_limit_window_seconds = _parse_positive_int(
            os.getenv("AUTH_RATE_LIMIT_WINDOW_SECONDS"),
            DEFAULT_AUTH_RATE_LIMIT_WINDOW_SECONDS,
        )
        return cls(
            app_env=app_env,
            cors_origins=cors_origins,
            data_dir=data_dir,
            model_dir=model_dir,
            database_url=database_url,
            gemini_api_key=gemini_api_key,
            gemini_model=gemini_model,
            gemini_timeout_seconds=gemini_timeout_seconds,
            jwt_secret_key=jwt_secret_key,
            jwt_access_expire_minutes=jwt_access_expire_minutes,
            jwt_refresh_expire_days=jwt_refresh_expire_days,
            cookie_secure=cookie_secure,
            auth_rate_limit_max=auth_rate_limit_max,
            auth_rate_limit_window_seconds=auth_rate_limit_window_seconds,
        )


settings = Settings.from_env()
