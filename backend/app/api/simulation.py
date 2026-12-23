"""Cascading Failure Simulation API endpoints for SUPPLYGUARD AI."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import ROLE_ADMIN, ROLE_ANALYST, require_roles
from app.db.database import get_db
from app.db.models import User
from app.db.repositories import save_simulation_run
from app.services.simulation_service import run_cascading_simulation

router = APIRouter(prefix="/api/v1/simulation", tags=["Cascading Failure Simulation"])


class SimulationRequest(BaseModel):
    """Request payload for running a deterministic cascading failure simulation."""

    supplier_id: str = Field(..., min_length=1, description="Supplier node ID to disrupt (e.g., SUP-095).")
    scenario_type: str = Field(
        default="supplier_shutdown",
        description="Disruption scenario type (supported: supplier_shutdown, supplier_disruption).",
    )
    severity: float = Field(
        default=100.0,
        ge=0.0,
        le=100.0,
        description="Disruption severity percentage from 0 to 100.",
    )
    feature_period: str | None = Field(
        default=None,
        description="Optional historical quarter (e.g., 2026-Q4) for contextual buffer metrics.",
    )


def _get_graph(request: Request):
    graph = getattr(request.app.state, "graph", None)
    if graph is None:
        raise HTTPException(
            status_code=503,
            detail="Supply-chain graph is not initialized.",
        )
    return graph


@router.post("/run")
def run_simulation(
    payload: SimulationRequest,
    request: Request,
    current_user: User = Depends(require_roles(ROLE_ANALYST, ROLE_ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Execute a deterministic cascading failure simulation and persist the completed run."""
    graph = _get_graph(request)
    try:
        result = run_cascading_simulation(
            supplier_id=payload.supplier_id,
            scenario_type=payload.scenario_type,
            severity=payload.severity,
            feature_period=payload.feature_period,
            graph=graph,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'\"")) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    saved = save_simulation_run(
        db=db,
        supplier_id=payload.supplier_id,
        scenario_type=payload.scenario_type,
        severity=payload.severity,
        feature_period=payload.feature_period,
        result_json=result,
        owner_user_id=current_user.id,
    )
    enriched = {**result, "persisted_id": saved.id}

    return {
        "success": True,
        "data": enriched,
        "persisted_id": saved.id,
        "data_origin": "synthetic",
        "is_synthetic": True,
        "is_simulated": True,
    }
