"""Network Intelligence API endpoints for SUPPLYGUARD AI."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from app.core.security import get_current_user

from app.services.graph_service import (
    calculate_supplier_criticality,
    get_downstream_impact,
    get_graph_data,
    get_network_summary,
    get_supplier_dependencies,
    identify_single_points_of_failure,
)

router = APIRouter(
    prefix="/api/v1/network",
    tags=["Network Intelligence"],
    dependencies=[Depends(get_current_user)],
)


def _get_graph(request: Request):
    """Retrieve the shared NetworkX MultiDiGraph initialized during app startup."""
    graph = getattr(request.app.state, "graph", None)
    if graph is None:
        raise HTTPException(
            status_code=503,
            detail="Supply-chain graph is not initialized.",
        )
    return graph


def _success_response(data: Any) -> dict[str, Any]:
    """Wrap service output in a consistent response envelope preserving provenance."""
    return {
        "success": True,
        "data": data,
        "data_origin": "synthetic",
        "is_synthetic": True,
    }


@router.get("/summary")
def network_summary(request: Request) -> dict[str, Any]:
    """Return high-level supply-chain network statistics and graph properties."""
    graph = _get_graph(request)
    return _success_response(get_network_summary(graph=graph))


@router.get("/graph")
def network_graph(request: Request) -> dict[str, Any]:
    """Return complete JSON-serializable nodes and edges of the MultiDiGraph."""
    graph = _get_graph(request)
    return _success_response(get_graph_data(graph=graph))


@router.get("/criticality")
def supplier_criticality(request: Request) -> dict[str, Any]:
    """Return supplier criticality rankings derived from the supply-chain graph."""
    graph = _get_graph(request)
    return _success_response(calculate_supplier_criticality(graph=graph))


@router.get("/single-points-of-failure")
def single_points_of_failure(request: Request) -> dict[str, Any]:
    """Return single-source supplier-component dependencies lacking a pre-qualified alternative."""
    graph = _get_graph(request)
    try:
        return _success_response(identify_single_points_of_failure(graph=graph))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/suppliers/{supplier_id}/dependencies")
def supplier_dependencies(supplier_id: str, request: Request) -> dict[str, Any]:
    """Return upstream and downstream dependency edges for a specific supplier."""
    graph = _get_graph(request)
    try:
        return _success_response(get_supplier_dependencies(supplier_id, graph=graph))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'\"")) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/suppliers/{supplier_id}/impact")
def supplier_impact(supplier_id: str, request: Request) -> dict[str, Any]:
    """Return downstream suppliers, manufacturers, and products affected by a supplier disruption."""
    graph = _get_graph(request)
    try:
        return _success_response(get_downstream_impact(supplier_id, graph=graph))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'\"")) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
