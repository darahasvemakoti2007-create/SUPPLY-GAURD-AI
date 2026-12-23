"""Controlled CLI command to create or promote the first ADMIN account.

Usage (inside WSL backend/.venv-linux):
    python -m app.core.bootstrap_admin --email admin@example.com --password <strong-password>

Never grants ADMIN via any public registration HTTP endpoint.
"""

from __future__ import annotations

import argparse
import getpass
import sys

from sqlalchemy import select

from app.core.config import settings
from app.core.security import (
    ROLE_ADMIN,
    hash_password,
    validate_email,
    validate_password_strength,
)
from app.db.database import create_db_engine, create_session_factory
from app.db.models import User


def bootstrap_admin(email: str, password: str) -> User:
    normalized = validate_email(email)
    validate_password_strength(password)
    engine = create_db_engine(settings.database_url)
    Session = create_session_factory(engine)
    try:
        with Session() as db:
            existing = db.execute(select(User).where(User.email == normalized)).scalar_one_or_none()
            if existing is not None:
                existing.role = ROLE_ADMIN
                existing.is_active = True
                existing.password_hash = hash_password(password)
                db.commit()
                db.refresh(existing)
                return existing
            user = User(
                email=normalized,
                password_hash=hash_password(password),
                role=ROLE_ADMIN,
                is_active=True,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            return user
    finally:
        engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description="Bootstrap first SUPPLYGUARD AI ADMIN account")
    parser.add_argument("--email", required=True, help="Admin email address")
    parser.add_argument("--password", default=None, help="Admin password (prompts interactively if omitted)")
    args = parser.parse_args()

    password = args.password if args.password is not None else getpass.getpass("Admin password: ")
    user = bootstrap_admin(args.email, password)
    print(f"ADMIN account ready: {user.email} (id={user.id}, role={user.role})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
