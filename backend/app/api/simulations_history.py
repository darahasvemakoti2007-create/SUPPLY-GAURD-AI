"""Persistence endpoints for simulation run history and comparisons."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.security import ROLE_ADMIN, ROLE_ANALYST, get_current_user, require_roles
from app.db.database import get_db
from app.db.models import User
from app.db.repositories import (
    MAX_PAGE_LIMIT,
    create_simulation_comparison,
    delete_simulation_comparison,
    delete_simulation_run,
    get_simulation_comparison,
    get_simulation_run,
    list_simulation_comparisons,
    list_simulation_runs,
    serialize_comparison,
    serialize_simulation_detail,
)
from app.db.schemas import ComparisonCreateRequest

router = APIRouter(prefix="/api/v1/simulations", tags=["Simulation History & Comparisons"])


def _envelope(data: Any) -> dict[str, Any]:
    return {
        "success": True,
        "data": data,
        "data_origin": "synthetic",
        "is_synthetic": True,
        "is_simulated": True,
    }


@router.get("/history")
def get_history(
    limit: int = Query(default=20, ge=1, le=MAX_PAGE_LIMIT),
    offset: int = Query(default=0, ge=0),
    supplier_id: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return _envelope(
            list_simulation_runs(
                db=db,
                owner_user_id=current_user.id,
                limit=limit,
                offset=offset,
                supplier_id=supplier_id,
            )
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/history/{simulation_id}")
def get_history_item(
    simulation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    row = get_simulation_run(db=db, simulation_id=simulation_id, owner_user_id=current_user.id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Simulation run not found: {simulation_id}")
    return _envelope(serialize_simulation_detail(row))


@router.delete("/history/{simulation_id}")
def delete_history_item(
    simulation_id: str,
    current_user: User = Depends(require_roles(ROLE_ANALYST, ROLE_ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    deleted = delete_simulation_run(db=db, simulation_id=simulation_id, owner_user_id=current_user.id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Simulation run not found: {simulation_id}")
    return _envelope({"deleted": True, "id": simulation_id})


@router.post("/comparisons", status_code=201)
def create_comparison(
    payload: ComparisonCreateRequest,
    current_user: User = Depends(require_roles(ROLE_ANALYST, ROLE_ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        comp = create_simulation_comparison(
            db=db,
            simulation_ids=payload.simulation_ids,
            owner_user_id=current_user.id,
            name=payload.name,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'\"")) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _envelope(serialize_comparison(comp))


@router.get("/comparisons")
def list_comparisons(
    limit: int = Query(default=20, ge=1, le=MAX_PAGE_LIMIT),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return _envelope(
            list_simulation_comparisons(
                db=db,
                owner_user_id=current_user.id,
                limit=limit,
                offset=offset,
            )
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/comparisons/{comparison_id}")
def get_comparison(
    comparison_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    row = get_simulation_comparison(db=db, comparison_id=comparison_id, owner_user_id=current_user.id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Simulation comparison not found: {comparison_id}")
    return _envelope(serialize_comparison(row))


@router.delete("/comparisons/{comparison_id}")
def remove_comparison(
    comparison_id: str,
    current_user: User = Depends(require_roles(ROLE_ANALYST, ROLE_ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    deleted = delete_simulation_comparison(
        db=db,
        comparison_id=comparison_id,
        owner_user_id=current_user.id,
    )
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Simulation comparison not found: {comparison_id}")
    return _envelope({"deleted": True, "id": comparison_id})
