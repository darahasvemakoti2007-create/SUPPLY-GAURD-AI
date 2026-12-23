"""Supplier Intelligence 360 aggregation service for SUPPLYGUARD AI (P8).

Strictly reuses existing graph, ML, recommendation, and persistence services.
Does NOT duplicate risk calculations or invent missing supplier fields.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.db.repositories import list_simulation_runs
from app.services.graph_service import (
    DEFAULT_DATA_DIR,
    calculate_supplier_criticality,
    get_downstream_impact,
    get_supplier_dependencies,
    identify_single_points_of_failure,
)
from app.services.ml_service import (
    DEFAULT_ARTIFACT_DIR,
    get_supplier_risk_explanation,
    predict_all_suppliers_risk,
    predict_supplier_risk,
)
from app.services.recommendation_service import recommend_alternative_suppliers

PROVENANCE = {
    "data_origin": "synthetic",
    "is_synthetic": True,
}

VALID_SORT_FIELDS = frozenset({
    "supplier_id",
    "supplier_name",
    "tier",
    "region_code",
    "criticality_score_100",
    "risk_probability",
    "single_source_exposure",
    "dependent_products",
    "dependent_manufacturers",
    "on_time_delivery_rate_pct",
})


def _load_csv_rows(data_dir: Path, filename: str) -> list[dict[str, str]]:
    path = data_dir / filename
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _safe_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _safe_int(val: Any) -> int | None:
    if val is None or val == "":
        return None
    try:
        return int(float(val))
    except (TypeError, ValueError):
        return None


def _load_latest_indicators_by_supplier(
    data_dir: Path,
) -> tuple[dict[str, dict[str, str]], str | None]:
    rows = _load_csv_rows(data_dir, "risk_indicators_history.csv")
    if not rows:
        return {}, None
    max_idx = max(int(r["period_index"]) for r in rows)
    latest_period: str | None = None
    out: dict[str, dict[str, str]] = {}
    for r in rows:
        if int(r["period_index"]) == max_idx:
            out[r["supplier_id"]] = r
            latest_period = r.get("period_id")
    return out, latest_period


def _load_supplier_history_series(
    supplier_id: str,
    data_dir: Path,
) -> list[dict[str, Any]]:
    rows = [
        r for r in _load_csv_rows(data_dir, "risk_indicators_history.csv")
        if r.get("supplier_id") == supplier_id
    ]
    rows.sort(key=lambda r: int(r.get("period_index", 0)))
    series: list[dict[str, Any]] = []
    for r in rows:
        series.append({
            "period_id": r.get("period_id"),
            "period_index": _safe_int(r.get("period_index")),
            "on_time_delivery_rate_pct": _safe_float(r.get("on_time_delivery_rate_pct")),
            "order_fill_rate_pct": _safe_float(r.get("order_fill_rate_pct")),
            "defect_rate_ppm": _safe_float(r.get("defect_rate_ppm")),
            "quality_audit_score": _safe_float(r.get("quality_audit_score")),
            "capacity_utilization_pct": _safe_float(r.get("capacity_utilization_pct")),
            "lead_time_mean_days": _safe_float(r.get("lead_time_mean_days")),
            "financial_stability_score": _safe_float(r.get("financial_stability_score")),
            "geopolitical_exposure_score": _safe_float(r.get("geopolitical_exposure_score")),
            "geographic_risk_score": _safe_float(r.get("geographic_risk_score")),
            "inventory_coverage_days": _safe_float(r.get("inventory_coverage_days")),
            "prior_disruption_count_2q": _safe_int(r.get("prior_disruption_count_2q")),
        })
    return series


def _load_alt_counts_by_supplier(data_dir: Path) -> dict[str, dict[str, int]]:
    counts: dict[str, dict[str, int]] = {}
    for r in _load_csv_rows(data_dir, "alternative_suppliers.csv"):
        pid = r.get("primary_supplier_id")
        if not pid or r.get("candidate_supplier_id") == pid:
            continue
        bucket = counts.setdefault(pid, {"total": 0, "pre_qualified": 0})
        bucket["total"] += 1
        if (r.get("qualification_status") or "").upper() == "PRE_QUALIFIED":
            bucket["pre_qualified"] += 1
    return counts


def _build_directory_items(
    graph: Any,
    feature_period: str = "2026-Q4",
    data_dir: Path | str = DEFAULT_DATA_DIR,
    artifact_dir: Path | str = DEFAULT_ARTIFACT_DIR,
) -> tuple[list[dict[str, Any]], str | None]:
    d = Path(data_dir)
    criticality = calculate_supplier_criticality(graph=graph)
    suppliers_meta = {r["supplier_id"]: r for r in _load_csv_rows(d, "suppliers.csv")}
    locations_meta = {r["location_id"]: r for r in _load_csv_rows(d, "locations.csv")}
    latest_ind, latest_period = _load_latest_indicators_by_supplier(d)
    alt_counts = _load_alt_counts_by_supplier(d)

    # Batch ML risk predictions (gracefully omitted if artifact unavailable)
    risk_map: dict[str, dict[str, Any]] = {}
    try:
        risk_map = predict_all_suppliers_risk(
            feature_period=feature_period,
            data_dir=d,
            artifact_dir=artifact_dir,
        )
    except (FileNotFoundError, ValueError):
        risk_map = {}

    spof_counts: dict[str, int] = {}
    try:
        for spof in identify_single_points_of_failure(graph=graph):
            sid = spof["supplier_id"]
            spof_counts[sid] = spof_counts.get(sid, 0) + 1
    except FileNotFoundError:
        pass

    items: list[dict[str, Any]] = []
    for crit in criticality:
        sid = crit["supplier_id"]
        s_meta = suppliers_meta.get(sid, {})
        loc_id = crit.get("location_id") or s_meta.get("primary_location_id")
        loc_meta = locations_meta.get(loc_id, {}) if loc_id else {}
        ind = latest_ind.get(sid, {})
        risk = risk_map.get(sid, {})
        alts = alt_counts.get(sid, {"total": 0, "pre_qualified": 0})

        items.append({
            "supplier_id": sid,
            "supplier_name": crit.get("supplier_name") or s_meta.get("supplier_name") or sid,
            "tier": crit.get("tier") if crit.get("tier") is not None else _safe_int(s_meta.get("tier")),
            "specialty_category": s_meta.get("specialty_category") or None,
            "company_size_band": s_meta.get("company_size_band") or None,
            "location_id": loc_id or None,
            "hub_name": loc_meta.get("hub_name") or None,
            "region_code": crit.get("region_code") or loc_meta.get("region_code") or None,
            "country_code": loc_meta.get("country_code") or None,
            "criticality_score_100": crit.get("criticality_score_100", 0.0),
            "single_source_exposure": crit.get("single_source_exposure", 0.0),
            "spof_count": spof_counts.get(sid, 0),
            "dependent_manufacturers": crit.get("dependent_manufacturers", 0),
            "dependent_products": crit.get("dependent_products", 0),
            "risk_probability": risk.get("risk_probability"),
            "risk_category": risk.get("risk_category"),
            "feature_period": risk.get("feature_period") or latest_period,
            "on_time_delivery_rate_pct": _safe_float(ind.get("on_time_delivery_rate_pct")),
            "financial_stability_score": _safe_float(ind.get("financial_stability_score")),
            "alternative_count": alts["total"],
            "pre_qualified_alternatives": alts["pre_qualified"],
            **PROVENANCE,
        })
    return items, latest_period


def get_supplier_directory_filters(
    graph: Any,
    data_dir: Path | str = DEFAULT_DATA_DIR,
) -> dict[str, Any]:
    """Return distinct filter options for the Supplier Intelligence 360 directory."""
    items, latest_period = _build_directory_items(graph=graph, data_dir=data_dir)
    tiers = sorted({i["tier"] for i in items if i["tier"] is not None})
    regions = sorted({i["region_code"] for i in items if i["region_code"]})
    risk_levels = sorted({i["risk_category"] for i in items if i["risk_category"]})
    return {
        "tiers": tiers,
        "regions": regions,
        "risk_levels": risk_levels,
        "latest_period": latest_period,
        "total_suppliers": len(items),
        **PROVENANCE,
    }


def list_suppliers_directory(
    graph: Any,
    search: str | None = None,
    tier: int | None = None,
    region: str | None = None,
    risk_level: str | None = None,
    sort_by: str = "criticality_score_100",
    sort_order: str = "desc",
    limit: int = 20,
    offset: int = 0,
    feature_period: str = "2026-Q4",
    data_dir: Path | str = DEFAULT_DATA_DIR,
    artifact_dir: Path | str = DEFAULT_ARTIFACT_DIR,
) -> dict[str, Any]:
    """Return a filtered, sorted, paginated supplier directory enriched with risk & topology."""
    if limit < 1 or limit > 100:
        raise ValueError("limit must be between 1 and 100.")
    if offset < 0:
        raise ValueError("offset must be >= 0.")
    if sort_by not in VALID_SORT_FIELDS:
        raise ValueError(f"Unsupported sort_by '{sort_by}'. Valid fields: {sorted(VALID_SORT_FIELDS)}")
    order = (sort_order or "desc").lower()
    if order not in ("asc", "desc"):
        raise ValueError("sort_order must be 'asc' or 'desc'.")

    items, latest_period = _build_directory_items(
        graph=graph,
        feature_period=feature_period,
        data_dir=data_dir,
        artifact_dir=artifact_dir,
    )

    if search:
        q = search.strip().lower()
        items = [
            i for i in items
            if q in (i["supplier_id"] or "").lower()
            or q in (i["supplier_name"] or "").lower()
            or q in (i["region_code"] or "").lower()
            or q in (i["hub_name"] or "").lower()
            or q in (i["specialty_category"] or "").lower()
        ]
    if tier is not None:
        items = [i for i in items if i["tier"] == tier]
    if region:
        reg_norm = region.strip().upper()
        items = [i for i in items if (i["region_code"] or "").upper() == reg_norm]
    if risk_level:
        lvl_norm = risk_level.strip().upper()
        items = [i for i in items if (i["risk_category"] or "").upper() == lvl_norm]

    reverse = order == "desc"

    def _sort_key(row: dict[str, Any]) -> tuple[bool, Any]:
        val = row.get(sort_by)
        if val is None:
            return (True, "" if isinstance(sort_by, str) else 0)
        if isinstance(val, str):
            return (False, val.lower())
        return (False, val)

    # Keep None values at the end regardless of sort direction
    non_null = [r for r in items if r.get(sort_by) is not None]
    nulls = [r for r in items if r.get(sort_by) is None]
    non_null.sort(key=lambda r: _sort_key(r)[1], reverse=reverse)
    sorted_items = non_null + nulls

    total = len(sorted_items)
    page = sorted_items[offset: offset + limit]

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "sort_by": sort_by,
        "sort_order": order,
        "feature_period": feature_period,
        "latest_period": latest_period,
        "items": page,
        **PROVENANCE,
    }


def get_supplier_360_profile(
    supplier_id: str,
    graph: Any,
    db: Session,
    owner_user_id: str,
    feature_period: str = "2026-Q4",
    data_dir: Path | str = DEFAULT_DATA_DIR,
    artifact_dir: Path | str = DEFAULT_ARTIFACT_DIR,
) -> dict[str, Any]:
    """Build a complete Supplier Intelligence 360 profile reusing existing services."""
    d = Path(data_dir)
    if supplier_id not in graph:
        raise KeyError(f"Supplier ID not found: {supplier_id}")
    node = graph.nodes[supplier_id]
    if node.get("entity_type") != "supplier":
        raise ValueError(f"Entity '{supplier_id}' is not a supplier.")

    locations_meta = {r["location_id"]: r for r in _load_csv_rows(d, "locations.csv")}
    loc_id = node.get("location_id")
    loc_meta = locations_meta.get(loc_id, {}) if loc_id else {}

    dependencies = get_supplier_dependencies(supplier_id, graph=graph)
    impact = get_downstream_impact(supplier_id, graph=graph)

    criticality_row = next(
        (c for c in calculate_supplier_criticality(graph=graph) if c["supplier_id"] == supplier_id),
        None,
    )
    spofs = [
        s for s in identify_single_points_of_failure(graph=graph)
        if s["supplier_id"] == supplier_id
    ]

    # Connected unique components
    comp_map: dict[str, dict[str, Any]] = {}
    for edge in dependencies["upstream"] + dependencies["downstream"]:
        cid = edge.get("component_id")
        if cid and cid not in comp_map:
            comp_map[cid] = {
                "component_id": cid,
                "component_name": edge.get("component_name"),
                "is_single_source": bool(edge.get("is_single_source")),
            }

    risk_prediction: dict[str, Any] | None = None
    risk_explanation: dict[str, Any] | None = None
    try:
        risk_prediction = predict_supplier_risk(
            supplier_id=supplier_id,
            feature_period=feature_period,
            data_dir=d,
            artifact_dir=artifact_dir,
        )
        risk_explanation = get_supplier_risk_explanation(
            supplier_id=supplier_id,
            feature_period=feature_period,
            top_k=6,
            data_dir=d,
            artifact_dir=artifact_dir,
        )
    except (FileNotFoundError, KeyError, ValueError):
        pass

    alternatives = recommend_alternative_suppliers(
        supplier_id=supplier_id,
        top_k=5,
        data_dir=d,
    )

    history = _load_supplier_history_series(supplier_id, d)
    user_simulations = list_simulation_runs(
        db=db,
        owner_user_id=owner_user_id,
        limit=10,
        offset=0,
        supplier_id=supplier_id,
    )

    return {
        "supplier": {
            "supplier_id": supplier_id,
            "supplier_name": node.get("name") or supplier_id,
            "tier": node.get("tier"),
            "specialty_category": node.get("specialty_category"),
            "company_size_band": node.get("company_size_band"),
            "max_monthly_capacity_units": node.get("max_monthly_capacity_units"),
            "annual_revenue_band_usd_m": node.get("annual_revenue_band_usd_m"),
            "certifications_count": node.get("certifications_count"),
            "is_critical_tier": node.get("is_critical_tier"),
            "location": {
                "location_id": loc_id,
                "hub_name": loc_meta.get("hub_name"),
                "region_code": node.get("region_code") or loc_meta.get("region_code"),
                "country_code": node.get("country_code") or loc_meta.get("country_code"),
                "trade_corridor_group": loc_meta.get("trade_corridor_group"),
                "latitude": _safe_float(loc_meta.get("latitude")),
                "longitude": _safe_float(loc_meta.get("longitude")),
                "geopolitical_risk_index": node.get("geopolitical_risk_index"),
                "natural_disaster_risk_index": node.get("natural_disaster_risk_index"),
            },
        },
        "criticality": criticality_row,
        "risk_prediction": risk_prediction,
        "risk_explanation": risk_explanation,
        "connected_components": sorted(comp_map.values(), key=lambda c: c["component_id"]),
        "single_points_of_failure": spofs,
        "dependencies": dependencies,
        "downstream_impact": impact,
        "alternatives": alternatives,
        "history": history,
        "simulation_history": user_simulations["items"],
        "simulation_history_total": user_simulations["total"],
        **PROVENANCE,
    }
