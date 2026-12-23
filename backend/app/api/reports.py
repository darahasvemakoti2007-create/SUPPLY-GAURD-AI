"""Executive PDF Report Generation API endpoints for SUPPLYGUARD AI."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import ROLE_ADMIN, ROLE_ANALYST, get_current_user, require_roles
from app.db.database import get_db
from app.db.models import User
from app.db.repositories import (
    MAX_PAGE_LIMIT,
    delete_report_record,
    get_report_record,
    list_report_records,
    save_report_record,
    serialize_report_record,
)
from app.services.report_service import generate_supplier_pdf_report

router = APIRouter(prefix="/api/v1/reports", tags=["Executive PDF Reports"])


class SupplierPdfReportRequest(BaseModel):
    """Input payload for generating an in-memory executive supplier PDF report."""

    supplier_id: str = Field(..., min_length=1, description="Target supplier ID (e.g., SUP-095).")
    feature_period: str = Field(
        default="2026-Q4",
        description="Historical observation quarter for ML prediction & explanation.",
    )
    include_simulation: bool = Field(
        default=False,
        description="Whether to include a hypothetical cascading failure simulation section.",
    )
    scenario_type: str = Field(
        default="supplier_shutdown",
        description="Simulation scenario type (used when include_simulation=true).",
    )
    severity: float = Field(
        default=100.0,
        ge=0.0,
        le=100.0,
        description="Simulation severity percentage (0–100, used when include_simulation=true).",
    )


@router.post("/supplier-pdf")
def export_supplier_pdf_report(
    payload: SupplierPdfReportRequest,
    request: Request,
    current_user: User = Depends(require_roles(ROLE_ANALYST, ROLE_ADMIN)),
    db: Session = Depends(get_db),
) -> Response:
    """Generate an in-memory PDF risk report and persist metadata only (no PDF bytes stored)."""
    graph = getattr(request.app.state, "graph", None)
    try:
        pdf_bytes, filename = generate_supplier_pdf_report(
            supplier_id=payload.supplier_id,
            feature_period=payload.feature_period,
            include_simulation=payload.include_simulation,
            scenario_type=payload.scenario_type,
            severity=payload.severity,
            graph=graph,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'\"")) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    record = save_report_record(
        db=db,
        supplier_id=payload.supplier_id,
        feature_period=payload.feature_period,
        include_simulation=payload.include_simulation,
        scenario_type=payload.scenario_type,
        severity=payload.severity,
        filename=filename,
        owner_user_id=current_user.id,
    )

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Report-ID": record.id,
            "X-Data-Origin": "synthetic",
            "X-Is-Synthetic": "true",
        },
    )


@router.get("/history")
def get_report_history(
    limit: int = Query(default=20, ge=1, le=MAX_PAGE_LIMIT),
    offset: int = Query(default=0, ge=0),
    supplier_id: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """List metadata-only PDF report generation records (no binaries stored)."""
    try:
        return {
            "success": True,
            "data": list_report_records(
                db=db,
                owner_user_id=current_user.id,
                limit=limit,
                offset=offset,
                supplier_id=supplier_id,
            ),
            "data_origin": "synthetic",
            "is_synthetic": True,
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/history/{report_id}")
def get_report_history_item(
    report_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    row = get_report_record(db=db, report_id=report_id, owner_user_id=current_user.id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Report record not found: {report_id}")
    return {
        "success": True,
        "data": serialize_report_record(row),
        "data_origin": "synthetic",
        "is_synthetic": True,
    }


@router.delete("/history/{report_id}")
def delete_report_history_item(
    report_id: str,
    current_user: User = Depends(require_roles(ROLE_ANALYST, ROLE_ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    deleted = delete_report_record(db=db, report_id=report_id, owner_user_id=current_user.id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Report record not found: {report_id}")
    return {
        "success": True,
        "data": {"deleted": True, "id": report_id},
        "data_origin": "synthetic",
        "is_synthetic": True,
    }
