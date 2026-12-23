"""Transparent, deterministic alternative supplier recommendation engine.

Ranks backup candidates from ``alternative_suppliers.csv`` enriched with actual
supplier, component, location, and latest historical risk-indicator records.

IMPORTANT:
- Candidate suitability score is distinct from verified qualification readiness.
  An ``IN_REVIEW`` or ``UNQUALIFIED`` supplier is NEVER marked production-ready.
- All records are 100% synthetic (``data_origin = "synthetic"``).
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from app.services.graph_service import DEFAULT_DATA_DIR

QUALIFICATION_SCORES = {
    "PRE_QUALIFIED": 1.00,
    "IN_REVIEW": 0.50,
    "UNQUALIFIED": 0.15,
}
QUALIFICATION_RANK = {
    "PRE_QUALIFIED": 3,
    "IN_REVIEW": 2,
    "UNQUALIFIED": 1,
}

WEIGHTS = {
    "qualification": 0.25,
    "compatibility": 0.15,
    "capacity": 0.15,
    "switching_lead_time": 0.15,
    "cost": 0.10,
    "geographic_risk_and_diversification": 0.10,
    "supplier_risk_context": 0.10,
}

PROVENANCE = {
    "data_origin": "synthetic",
    "is_synthetic": True,
}


def _clamp(val: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, val))


def _to_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() == "true"


def _load_csv(data_dir: Path, filename: str, required: bool = True) -> list[dict[str, str]]:
    path = data_dir / filename
    if not path.exists():
        if required:
            raise FileNotFoundError(f"Required dataset file not found: {path}")
        return []
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _load_latest_risk_by_supplier(data_dir: Path) -> tuple[dict[str, dict[str, str]], str | None]:
    rows = _load_csv(data_dir, "risk_indicators_history.csv", required=False)
    if not rows:
        return {}, None
    max_idx = max(int(r["period_index"]) for r in rows)
    latest_period = None
    out: dict[str, dict[str, str]] = {}
    for r in rows:
        if int(r["period_index"]) == max_idx:
            out[r["supplier_id"]] = r
            latest_period = r["period_id"]
    return out, latest_period


def recommend_alternative_suppliers(
    supplier_id: str,
    component_id: str | None = None,
    top_k: int = 5,
    data_dir: Path | str = DEFAULT_DATA_DIR,
) -> dict[str, Any]:
    """Recommend ranked alternative suppliers for a primary supplier (and optional component)."""
    if not supplier_id or not isinstance(supplier_id, str):
        raise ValueError("supplier_id must be a non-empty string.")
    if not isinstance(top_k, int) or isinstance(top_k, bool) or top_k < 1 or top_k > 20:
        raise ValueError(f"top_k must be an integer between 1 and 20, got {top_k}.")

    d = Path(data_dir)
    suppliers = {r["supplier_id"]: r for r in _load_csv(d, "suppliers.csv")}
    components = {r["component_id"]: r for r in _load_csv(d, "components.csv")}
    locations = {r["location_id"]: r for r in _load_csv(d, "locations.csv")}
    alt_rows = _load_csv(d, "alternative_suppliers.csv")
    deps = _load_csv(d, "supply_dependencies.csv")
    latest_risk, latest_period = _load_latest_risk_by_supplier(d)

    if supplier_id not in suppliers:
        raise KeyError(f"Supplier ID not found: {supplier_id}")
    if component_id is not None and component_id not in components:
        raise KeyError(f"Component ID not found: {component_id}")

    primary_sup = suppliers[supplier_id]
    primary_comps = sorted({
        r["component_id"] for r in deps if r["upstream_supplier_id"] == supplier_id
    })

    # Filter candidate rows, strictly excluding the original/failed supplier
    matching = [
        r for r in alt_rows
        if r["primary_supplier_id"] == supplier_id
        and r["candidate_supplier_id"] != supplier_id
        and (component_id is None or r["component_id"] == component_id)
    ]

    if not matching:
        return {
            "primary_supplier": {
                "supplier_id": supplier_id,
                "supplier_name": primary_sup["supplier_name"],
                "tier": int(primary_sup["tier"]),
                "location_id": primary_sup["primary_location_id"],
                "supplied_component_ids": primary_comps,
            },
            "requested_component_id": component_id,
            "top_k": top_k,
            "total_candidates_found": 0,
            "recommendations": [],
            "message": (
                f"No compatible alternative suppliers found for supplier '{supplier_id}'"
                + (f" and component '{component_id}'." if component_id else ".")
            ),
            "scoring_weights": WEIGHTS,
            "risk_context_period": latest_period,
            **PROVENANCE,
        }

    scored: list[dict[str, Any]] = []
    for row in matching:
        cand_id = row["candidate_supplier_id"]
        cid = row["component_id"]
        cand_sup = suppliers.get(cand_id)
        cmp_row = components.get(cid)
        cand_loc = locations.get(row["candidate_location_id"])
        risk_row = latest_risk.get(cand_id)

        missing_warnings: list[str] = []
        trade_offs: list[str] = []
        reasons: list[str] = []

        qual_status = row["qualification_status"]
        qual_score = QUALIFICATION_SCORES.get(qual_status, 0.0)
        is_prod_ready = qual_status == "PRE_QUALIFIED"

        if is_prod_ready:
            reasons.append("Pre-qualified status enables faster ramp-up than unverified vendors.")
        elif qual_status == "IN_REVIEW":
            trade_offs.append("Qualification is IN_REVIEW; NOT production-ready without completing approval.")
        else:
            trade_offs.append("Qualification is UNQUALIFIED; requires full onboarding and validation.")

        compat = _clamp(float(row["technical_compatibility_score"]))
        if compat >= 0.80:
            reasons.append(f"High technical compatibility ({compat:.2f}).")
        elif compat < 0.60:
            trade_offs.append(f"Lower technical compatibility ({compat:.2f}) may require tooling/spec changes.")

        spare_pct = float(row["spare_capacity_pct"])
        cap_score = _clamp(spare_pct / 60.0)
        max_avail = int(row["max_available_monthly_units"])
        if spare_pct >= 35.0:
            reasons.append(f"Substantial spare capacity ({spare_pct:.1f}%, {max_avail:,} units/mo).")
        elif spare_pct < 20.0:
            trade_offs.append(f"Tight spare capacity ({spare_pct:.1f}%, {max_avail:,} units/mo).")

        sw_days = int(row["switching_lead_time_days"])
        sw_score = _clamp(1.0 - sw_days / 180.0)
        if sw_days <= 30:
            reasons.append(f"Short switching lead time ({sw_days} days).")
        elif sw_days >= 75:
            trade_offs.append(f"Long switching lead time ({sw_days} days) limits immediate disruption recovery.")

        cost_delta = float(row["unit_cost_delta_pct"])
        cost_score = _clamp(1.0 - (cost_delta + 10.0) / 70.0)
        if cost_delta <= 5.0:
            reasons.append(f"Competitive unit cost delta ({cost_delta:+.1f}% vs. primary).")
        elif cost_delta >= 20.0:
            trade_offs.append(f"Higher unit cost ({cost_delta:+.1f}% vs. primary).")

        same_region = _to_bool(row["same_region_as_primary"])
        div_component = 0.35 if same_region else 1.0
        if cand_loc is not None:
            geo_risk = float(cand_loc["geopolitical_risk_index"])
            nat_risk = float(cand_loc["natural_disaster_risk_index"])
            loc_safety = _clamp(1.0 - ((geo_risk + nat_risk) / 2.0) / 100.0)
            geo_score = 0.60 * loc_safety + 0.40 * div_component
            if not same_region:
                reasons.append(f"Geographic diversification ({cand_loc['region_code']} vs. primary region).")
            else:
                trade_offs.append("Same region as primary supplier; exposed to correlated regional disruptions.")
        else:
            missing_warnings.append(f"Location metadata missing for {row['candidate_location_id']}; geographic risk component excluded.")
            geo_score = div_component

        # Supplier operational & financial risk context (no invented defaults)
        risk_parts: list[float] = []
        if risk_row is not None:
            otd = float(risk_row["on_time_delivery_rate_pct"])
            fin = float(risk_row["financial_stability_score"])
            risk_parts.append(_clamp(otd / 100.0))
            risk_parts.append(_clamp(fin / 100.0))
            if fin < 55.0:
                trade_offs.append(f"Lower latest financial stability score ({fin:.1f}/100 in {latest_period}).")
            if otd >= 92.0:
                reasons.append(f"Strong recent on-time delivery ({otd:.1f}% in {latest_period}).")
        else:
            missing_warnings.append(
                "Latest risk_indicators_history record unavailable; used historical_reliability_pct only (financial score missing)."
            )
            risk_parts.append(_clamp(float(row["historical_reliability_pct"]) / 100.0))
        risk_ctx_score = sum(risk_parts) / len(risk_parts)

        weighted_breakdown = {
            "qualification": round(qual_score * WEIGHTS["qualification"] * 100.0, 2),
            "compatibility": round(compat * WEIGHTS["compatibility"] * 100.0, 2),
            "capacity": round(cap_score * WEIGHTS["capacity"] * 100.0, 2),
            "switching_lead_time": round(sw_score * WEIGHTS["switching_lead_time"] * 100.0, 2),
            "cost": round(cost_score * WEIGHTS["cost"] * 100.0, 2),
            "geographic_risk_and_diversification": round(geo_score * WEIGHTS["geographic_risk_and_diversification"] * 100.0, 2),
            "supplier_risk_context": round(risk_ctx_score * WEIGHTS["supplier_risk_context"] * 100.0, 2),
        }
        total_score = round(sum(weighted_breakdown.values()), 2)

        scored.append({
            "candidate_supplier_id": cand_id,
            "candidate_supplier_name": cand_sup["supplier_name"] if cand_sup else None,
            "candidate_tier": int(cand_sup["tier"]) if cand_sup else None,
            "component_id": cid,
            "component_name": cmp_row["component_name"] if cmp_row else None,
            "alt_id": row["alt_id"],
            "qualification_status": qual_status,
            "is_production_ready": is_prod_ready,
            "suitability_score_100": total_score,
            "score_breakdown": weighted_breakdown,
            "attributes": {
                "technical_compatibility_score": round(compat, 3),
                "spare_capacity_pct": round(spare_pct, 2),
                "max_available_monthly_units": max_avail,
                "switching_lead_time_days": sw_days,
                "switching_cost_usd_k": float(row["switching_cost_usd_k"]),
                "unit_cost_delta_pct": round(cost_delta, 2),
                "estimated_lead_time_days": int(row["estimated_lead_time_days"]),
                "expedited_lead_time_days": int(row["expedited_lead_time_days"]),
                "historical_reliability_pct": float(row["historical_reliability_pct"]),
                "candidate_location_id": row["candidate_location_id"],
                "candidate_region_code": cand_loc["region_code"] if cand_loc else None,
                "same_region_as_primary": same_region,
                "distance_from_primary_km": float(row["distance_from_primary_km"]),
                "latest_financial_stability_score": float(risk_row["financial_stability_score"]) if risk_row else None,
                "latest_on_time_delivery_rate_pct": float(risk_row["on_time_delivery_rate_pct"]) if risk_row else None,
            },
            "why_recommended": reasons or ["Meets baseline component compatibility criteria in synthetic dataset."],
            "trade_offs": trade_offs,
            "missing_data_warnings": missing_warnings,
            "_qual_rank": QUALIFICATION_RANK.get(qual_status, 0),
        })

    # Deterministic sort: highest score, then qualification readiness, then fastest switch, then IDs
    scored.sort(
        key=lambda x: (
            -x["suitability_score_100"],
            -x["_qual_rank"],
            x["attributes"]["switching_lead_time_days"],
            x["candidate_supplier_id"],
            x["component_id"],
        )
    )

    top_results = []
    for rank_idx, item in enumerate(scored[:top_k], start=1):
        cleaned = {k: v for k, v in item.items() if k != "_qual_rank"}
        cleaned["rank"] = rank_idx
        top_results.append(cleaned)

    return {
        "primary_supplier": {
            "supplier_id": supplier_id,
            "supplier_name": primary_sup["supplier_name"],
            "tier": int(primary_sup["tier"]),
            "location_id": primary_sup["primary_location_id"],
            "supplied_component_ids": primary_comps,
        },
        "requested_component_id": component_id,
        "top_k": top_k,
        "total_candidates_found": len(scored),
        "pre_qualified_count": sum(1 for s in scored if s["is_production_ready"]),
        "recommendations": top_results,
        "scoring_weights": WEIGHTS,
        "risk_context_period": latest_period,
        "qualification_disclaimer": (
            "Candidate suitability score does NOT equal verified qualification. "
            "Only candidates with qualification_status='PRE_QUALIFIED' have is_production_ready=true."
        ),
        **PROVENANCE,
    }
