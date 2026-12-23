"""Alternative Supplier Recommendation API endpoints for SUPPLYGUARD AI."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.security import get_current_user

from app.services.recommendation_service import recommend_alternative_suppliers

router = APIRouter(
    prefix="/api/v1/recommendations",
    tags=["Alternative Supplier Recommendations"],
    dependencies=[Depends(get_current_user)],
)


@router.get("/suppliers/{supplier_id}")
def get_supplier_recommendations(
    supplier_id: str,
    component_id: str | None = Query(
        default=None,
        description="Optional component ID to filter alternative suppliers.",
    ),
    top_k: int = Query(
        default=5,
        ge=1,
        le=20,
        description="Maximum number of ranked alternative suppliers to return (1..20).",
    ),
) -> dict[str, Any]:
    """Return ranked alternative suppliers with transparent scoring breakdowns and trade-offs."""
    try:
        data = recommend_alternative_suppliers(
            supplier_id=supplier_id,
            component_id=component_id,
            top_k=top_k,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'\"")) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return {
        "success": True,
        "data": data,
        "data_origin": "synthetic",
        "is_synthetic": True,
    }
