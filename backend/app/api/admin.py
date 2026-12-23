"""Administrator user-management API endpoints (RBAC: ADMIN only)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.auth import _revoke_all_user_tokens, serialize_user
from app.core.security import ROLE_ADMIN, VALID_ROLES, require_roles
from app.db.database import get_db
from app.db.models import User

router = APIRouter(prefix="/api/v1/admin", tags=["Administration"])


class UpdateUserRequest(BaseModel):
    role: str | None = None
    is_active: bool | None = None


@router.get("/users")
def list_users(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _admin: User = Depends(require_roles(ROLE_ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """List user accounts without exposing password hashes or token secrets."""
    total = int(db.execute(select(func.count(User.id))).scalar_one())
    rows = db.execute(
        select(User).order_by(User.created_at.desc()).limit(limit).offset(offset)
    ).scalars().all()
    return {
        "success": True,
        "data": {
            "total": total,
            "limit": limit,
            "offset": offset,
            "items": [serialize_user(u) for u in rows],
        },
    }


@router.patch("/users/{user_id}")
def update_user(
    user_id: str,
    payload: UpdateUserRequest,
    admin_user: User = Depends(require_roles(ROLE_ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Update a user's role or active status with self-lockout and last-admin protections."""
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    if payload.role is not None:
        new_role = payload.role.strip().upper()
        if new_role not in VALID_ROLES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid role '{payload.role}'. Allowed: {', '.join(VALID_ROLES)}.",
            )
    else:
        new_role = target.role

    new_active = target.is_active if payload.is_active is None else payload.is_active

    if target.id == admin_user.id and (not new_active or new_role != ROLE_ADMIN):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Administrators cannot deactivate or demote their own account.",
        )

    # Prevent removing the last active administrator
    losing_admin = target.role == ROLE_ADMIN and target.is_active and (new_role != ROLE_ADMIN or not new_active)
    if losing_admin:
        active_admins = int(
            db.execute(
                select(func.count(User.id)).where(
                    User.role == ROLE_ADMIN,
                    User.is_active.is_(True),
                )
            ).scalar_one()
        )
        if active_admins <= 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot demote or deactivate the last active administrator.",
            )

    target.role = new_role
    target.is_active = new_active
    if not new_active:
        _revoke_all_user_tokens(db, target.id)

    db.commit()
    db.refresh(target)
    return {"success": True, "data": serialize_user(target)}
