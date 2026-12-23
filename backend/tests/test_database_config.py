"""Tests for dual SQLite (local) and Neon PostgreSQL (production) database configuration.

Does NOT connect to any live PostgreSQL or Neon database.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from alembic.config import Config
from sqlalchemy import text

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import _parse_cors_origins, _resolve_database_url  # noqa: E402
from app.db.database import create_db_engine  # noqa: E402


class TestDatabaseConfig(unittest.TestCase):
    def test_sqlite_default_in_development(self) -> None:
        url = _resolve_database_url(None, app_env="development")
        self.assertTrue(url.startswith("sqlite:///"))
        self.assertTrue(url.endswith("data/db/supplyguard.db"))

    def test_sqlite_memory_and_absolute_paths_preserved(self) -> None:
        self.assertEqual(
            _resolve_database_url("sqlite:///:memory:", app_env="development"),
            "sqlite:///:memory:",
        )
        abs_url = "sqlite:////var/data/supplyguard.db"
        self.assertEqual(
            _resolve_database_url(abs_url, app_env="production"),
            abs_url,
        )

    def test_production_requires_database_url(self) -> None:
        with self.assertRaises(ValueError):
            _resolve_database_url("", app_env="production")
        with self.assertRaises(ValueError):
            _resolve_database_url(None, app_env="production")

    def test_postgresql_scheme_normalization(self) -> None:
        # postgres:// -> postgresql+psycopg://
        self.assertEqual(
            _resolve_database_url("postgres://u:p@db.example.com:5432/app", app_env="production"),
            "postgresql+psycopg://u:p@db.example.com:5432/app",
        )
        # postgresql:// -> postgresql+psycopg://
        self.assertEqual(
            _resolve_database_url("postgresql://u:p@db.example.com/app", app_env="production"),
            "postgresql+psycopg://u:p@db.example.com/app",
        )
        # Neon URL automatically gets sslmode=require when omitted
        neon_url = _resolve_database_url(
            "postgresql://u:p@ep-cool-pooler.us-east-2.aws.neon.tech/neondb",
            app_env="production",
        )
        self.assertEqual(
            neon_url,
            "postgresql+psycopg://u:p@ep-cool-pooler.us-east-2.aws.neon.tech/neondb?sslmode=require",
        )
        # Explicit sslmode is preserved
        explicit = "postgresql+psycopg://u:p@ep-cool.aws.neon.tech/neondb?sslmode=verify-full"
        self.assertEqual(
            _resolve_database_url(explicit, app_env="production"),
            explicit,
        )

    def test_invalid_database_url_rejected_without_leaking_secret(self) -> None:
        with self.assertRaises(ValueError) as ctx:
            _resolve_database_url("mysql://secret_user:SUPER_SECRET@host/db", app_env="production")
        self.assertNotIn("SUPER_SECRET", str(ctx.exception))

        with self.assertRaises(ValueError) as ctx2:
            _resolve_database_url("postgresql+psycopg://user:SUPER_SECRET@/onlypath", app_env="production")
        self.assertNotIn("SUPER_SECRET", str(ctx2.exception))

    def test_sqlite_engine_enforces_foreign_keys(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            url = f"sqlite:///{(Path(tmp) / 'fk_test.db').as_posix()}"
            engine = create_db_engine(url)
            with engine.connect() as conn:
                fk_val = conn.execute(text("PRAGMA foreign_keys")).scalar_one()
            self.assertEqual(fk_val, 1)
            engine.dispose()

    def test_postgresql_engine_constructs_with_psycopg_and_pre_ping(self) -> None:
        # Does NOT connect to a live database; validates SQLAlchemy dialect & pool options.
        engine = create_db_engine(
            "postgresql+psycopg://USER:PASS@ep-demo.us-east-2.aws.neon.tech/neondb?sslmode=require"
        )
        try:
            self.assertEqual(engine.dialect.name, "postgresql")
            self.assertEqual(engine.dialect.driver, "psycopg")
            self.assertTrue(engine.pool._pre_ping)  # noqa: SLF001
        finally:
            engine.dispose()

    def test_alembic_config_points_to_backend_script_location(self) -> None:
        cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        self.assertEqual(cfg.get_main_option("script_location"), "alembic")

    def test_alembic_config_preserves_percent_encoded_postgres_password(self) -> None:
        raw_url = (
            "postgresql+psycopg://neon_user:p%40ss%23word%25ok"
            "@ep-demo.us-east-2.aws.neon.tech/neondb?sslmode=require"
        )
        normalized = _resolve_database_url(raw_url, app_env="production")
        self.assertEqual(normalized, raw_url)

        cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        cfg.set_main_option("sqlalchemy.url", normalized.replace("%", "%%"))
        # ConfigParser decodes '%%' back to '%' so SQLAlchemy receives the exact original URL.
        self.assertEqual(cfg.get_main_option("sqlalchemy.url"), raw_url)
        section = cfg.get_section(cfg.config_ini_section, {})
        self.assertEqual(section["sqlalchemy.url"], raw_url)

    def test_cors_strips_wildcard_origin(self) -> None:
        origins = _parse_cors_origins("*, https://supplyguard-ai-ten.vercel.app/")
        self.assertEqual(origins, ["https://supplyguard-ai-ten.vercel.app"])
        self.assertNotIn("*", origins)


if __name__ == "__main__":
    unittest.main()
