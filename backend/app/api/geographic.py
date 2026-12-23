"""Geographic Intelligence API endpoints for SUPPLYGUARD AI."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.security import get_current_user

from app.services.geographic_service import (
    get_geographic_summary,
    get_location_details,
    get_region_concentration,
    get_supplier_locations,
)

router = APIRouter(
    prefix="/api/v1/geographic",
    tags=["Geographic Intelligence"],
    dependencies=[Depends(get_current_user)],
)


def _success_response(data: Any) -> dict[str, Any]:
    return {
        "success": True,
        "data": data,
        "data_origin": "synthetic",
        "is_synthetic": True,
    }


@router.get("/locations")
def supplier_locations(
    region: str | None = Query(default=None, description="Optional region code filter (e.g., EAST_ASIA)."),
    tier: int | None = Query(default=None, ge=1, le=3, description="Optional supplier tier filter (1, 2, or 3)."),
    min_risk_index: float | None = Query(
        default=None,
        ge=0.0,
        le=100.0,
        description="Optional minimum composite location risk index (0..100).",
    ),
    risk_level: str | None = Query(
        default=None,
        description="Optional location risk band filter (LOW, MEDIUM, or HIGH).",
    ),
) -> dict[str, Any]:
    """Return supplier locations with actual coordinates and optional filtering."""
    try:
        return _success_response(
            get_supplier_locations(
                region=region,
                tier=tier,
                min_risk_index=min_risk_index,
                risk_level=risk_level,
            )
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/summary")
def geographic_summary() -> dict[str, Any]:
    """Return geographic exposure summary, corridor dependency counts, and concentration HHI."""
    try:
        return _success_response(get_geographic_summary())
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/regions")
def region_concentration() -> dict[str, Any]:
    """Return supplier, manufacturer, and spend concentration grouped by region."""
    try:
        return _success_response(get_region_concentration())
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/locations/{location_id}")
def location_details(location_id: str) -> dict[str, Any]:
    """Return location attributes, validated coordinates, and hosted suppliers/manufacturers."""
    try:
        return _success_response(get_location_details(location_id))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'\"")) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
