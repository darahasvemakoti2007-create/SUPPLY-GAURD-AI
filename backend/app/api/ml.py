"""ML Risk Prediction API endpoints for SUPPLYGUARD AI."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.security import get_current_user

from app.services.ml_service import (
    NUMERIC_FEATURES,
    get_model_metadata,
    get_supplier_risk_explanation,
    predict_supplier_risk,
)

router = APIRouter(
    prefix="/api/v1/ml",
    tags=["ML Risk Prediction"],
    dependencies=[Depends(get_current_user)],
)


def _success_response(data: Any) -> dict[str, Any]:
    """Wrap service output in a consistent response envelope preserving provenance."""
    return {
        "success": True,
        "data": data,
        "data_origin": "synthetic",
        "is_synthetic": True,
    }


@router.get("/predictions/{supplier_id}")
def supplier_risk_prediction(
    supplier_id: str,
    feature_period: str = Query(
        default="2026-Q4",
        description="Historical observation quarter used as model input (e.g., 2026-Q4).",
    ),
) -> dict[str, Any]:
    """Predict next-quarter high-risk probability for a supplier using the saved model."""
    try:
        return _success_response(
            predict_supplier_risk(supplier_id=supplier_id, feature_period=feature_period)
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'\"")) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/explanations/{supplier_id}")
def supplier_risk_explanation(
    supplier_id: str,
    feature_period: str = Query(
        default="2026-Q4",
        description="Historical observation quarter used for the explanation (e.g., 2026-Q4).",
    ),
    top_k: int = Query(
        default=5,
        ge=1,
        le=len(NUMERIC_FEATURES),
        description=f"Number of top contributing numeric indicators to return (1..{len(NUMERIC_FEATURES)}).",
    ),
) -> dict[str, Any]:
    """Return grounded local feature deviations weighted by global permutation importance."""
    try:
        return _success_response(
            get_supplier_risk_explanation(
                supplier_id=supplier_id,
                feature_period=feature_period,
                top_k=top_k,
            )
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'\"")) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/model/metadata")
def model_metadata() -> dict[str, Any]:
    """Return saved model metadata, split definitions, validation/test metrics, and provenance."""
    try:
        return _success_response(get_model_metadata())
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
