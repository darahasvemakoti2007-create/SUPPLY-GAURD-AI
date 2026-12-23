"""Supplier Intelligence 360 API endpoints for SUPPLYGUARD AI (P8)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.database import get_db
from app.db.models import User
from app.services.supplier_intelligence_service import (
    get_supplier_360_profile,
    get_supplier_directory_filters,
    list_suppliers_directory,
)

router = APIRouter(
    prefix="/api/v1/suppliers",
    tags=["Supplier Intelligence 360"],
    dependencies=[Depends(get_current_user)],
)


def _get_graph(request: Request):
    graph = getattr(request.app.state, "graph", None)
    if graph is None:
        raise HTTPException(status_code=503, detail="Supply-chain graph is not initialized.")
    return graph


def _envelope(data: Any) -> dict[str, Any]:
    return {
        "success": True,
        "data": data,
        "data_origin": "synthetic",
        "is_synthetic": True,
    }


@router.get("")
def supplier_directory(
    request: Request,
    search: str | None = Query(default=None, max_length=120),
    tier: int | None = Query(default=None, ge=1, le=5),
    region: str | None = Query(default=None, max_length=32),
    risk_level: str | None = Query(default=None, max_length=24),
    sort_by: str = Query(default="criticality_score_100"),
    sort_order: str = Query(default="desc"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    feature_period: str = Query(default="2026-Q4"),
) -> dict[str, Any]:
    """Return a searchable, filterable, sortable, paginated supplier directory."""
    graph = _get_graph(request)
    try:
        data = list_suppliers_directory(
            graph=graph,
            search=search,
            tier=tier,
            region=region,
            risk_level=risk_level,
            sort_by=sort_by,
            sort_order=sort_order,
            limit=limit,
            offset=offset,
            feature_period=feature_period,
        )
        return _envelope(data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/filters")
def supplier_directory_filters(request: Request) -> dict[str, Any]:
    """Return distinct available tiers, regions, and risk levels for filtering."""
    graph = _get_graph(request)
    return _envelope(get_supplier_directory_filters(graph=graph))


@router.get("/{supplier_id}/profile")
def supplier_profile(
    supplier_id: str,
    request: Request,
    feature_period: str = Query(default="2026-Q4"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return comprehensive Supplier Intelligence 360 profile for a single supplier."""
    graph = _get_graph(request)
    try:
        data = get_supplier_360_profile(
            supplier_id=supplier_id,
            graph=graph,
            db=db,
            owner_user_id=current_user.id,
            feature_period=feature_period,
        )
        return _envelope(data)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'\"")) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
