"""Deterministic cascading failure simulation engine for SUPPLYGUARD AI.

Reuses the canonical NetworkX MultiDiGraph built by ``graph_service.py`` and
propagates node disruption impacts downstream along directed supply edges in
topological order.

IMPORTANT:
- Produces **simulated**, deterministic demo outputs based on 100% synthetic data.
- Simulated impacts are NOT real-world disruption forecasts.
"""

from __future__ import annotations

import csv
import math
from pathlib import Path
from typing import Any

import networkx as nx

from app.services.graph_service import (
    DEFAULT_DATA_DIR,
    get_downstream_impact,
    get_supplier_dependencies,
    load_supply_chain_graph,
)

SUPPORTED_SCENARIO_TYPES = ("supplier_shutdown", "supplier_disruption")

# Simplified deterministic mitigation credit when an alternative supplier exists
# for a directly impacted (supplier_id, component_id) relationship.
ALT_MITIGATION_FACTOR = {
    "PRE_QUALIFIED": 0.35,
    "IN_REVIEW": 0.15,
    "UNQUALIFIED": 0.0,
    "NONE": 0.0,
}

PROVENANCE = {
    "data_origin": "synthetic",
    "is_synthetic": True,
    "is_simulated": True,
}

ASSUMPTIONS_AND_LIMITATIONS = [
    "Deterministic topological propagation over a static synthetic MultiDiGraph; does not model dynamic rerouting over time.",
    "Mitigation credit for alternative suppliers is simplified (PRE_QUALIFIED: 35%, IN_REVIEW: 15%, UNQUALIFIED/NONE: 0%) and assumes partial buffer rather than instant zero-cost replacement.",
    "Non-mandatory BOM edges propagate 50% of upstream manufacturer impact; mandatory BOM edges propagate 100%.",
    "Downstream node impact is capped at 100% by summing incoming affected edge shares.",
    "Results are simulated demo outputs on 100% synthetic data and do NOT represent real-world disruption predictions or real company impacts.",
]


def _load_csv_optional(data_dir: Path, filename: str) -> list[dict[str, str]]:
    path = data_dir / filename
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _impact_band(score: float) -> str:
    if score >= 0.70:
        return "CRITICAL"
    if score >= 0.45:
        return "HIGH"
    if score >= 0.20:
        return "MEDIUM"
    if score > 0.0:
        return "LOW"
    return "NONE"


def _best_alternative_for_pair(
    alt_rows: list[dict[str, str]],
    supplier_id: str,
    component_id: str,
) -> dict[str, Any]:
    candidates = [
        r for r in alt_rows
        if r["primary_supplier_id"] == supplier_id and r["component_id"] == component_id
    ]
    if not candidates:
        return {
            "status": "NONE",
            "candidate_count": 0,
            "best_candidate_id": None,
            "mitigation_factor": ALT_MITIGATION_FACTOR["NONE"],
        }
    rank = {"PRE_QUALIFIED": 3, "IN_REVIEW": 2, "UNQUALIFIED": 1}
    best = max(
        candidates,
        key=lambda r: (
            rank.get(r["qualification_status"], 0),
            float(r["technical_compatibility_score"]),
            -int(r["switching_lead_time_days"]),
        ),
    )
    status = best["qualification_status"]
    return {
        "status": status,
        "candidate_count": len(candidates),
        "best_candidate_id": best["candidate_supplier_id"],
        "switching_lead_time_days": int(best["switching_lead_time_days"]),
        "mitigation_factor": ALT_MITIGATION_FACTOR.get(status, 0.0),
    }


def _lookup_period_context(
    data_dir: Path,
    supplier_id: str,
    feature_period: str,
) -> dict[str, Any]:
    hist_rows = _load_csv_optional(data_dir, "risk_indicators_history.csv")
    if not hist_rows:
        return {}
    valid_periods = sorted({r["period_id"] for r in hist_rows})
    if feature_period not in valid_periods:
        raise ValueError(
            f"Invalid feature_period '{feature_period}'. Valid periods: {valid_periods}"
        )
    for r in hist_rows:
        if r["supplier_id"] == supplier_id and r["period_id"] == feature_period:
            return {
                "period_id": feature_period,
                "inventory_coverage_days": float(r["inventory_coverage_days"]),
                "capacity_utilization_pct": float(r["capacity_utilization_pct"]),
                "on_time_delivery_rate_pct": float(r["on_time_delivery_rate_pct"]),
            }
    return {}


def run_cascading_simulation(
    supplier_id: str,
    scenario_type: str = "supplier_shutdown",
    severity: float = 100.0,
    feature_period: str | None = None,
    graph: nx.MultiDiGraph | None = None,
    data_dir: Path | str = DEFAULT_DATA_DIR,
) -> dict[str, Any]:
    """Run a deterministic cascading failure simulation starting at ``supplier_id``."""
    if scenario_type not in SUPPORTED_SCENARIO_TYPES:
        raise ValueError(
            f"Unsupported scenario_type '{scenario_type}'. "
            f"Supported types: {list(SUPPORTED_SCENARIO_TYPES)}"
        )
    if not isinstance(severity, (int, float)) or isinstance(severity, bool) or not math.isfinite(severity):
        raise ValueError("severity must be a finite number between 0 and 100.")
    if severity < 0.0 or severity > 100.0:
        raise ValueError(f"severity must be between 0 and 100 (inclusive), got {severity}.")

    resolved_dir = Path(data_dir)
    G = graph if graph is not None else load_supply_chain_graph(resolved_dir)

    # Reuse graph_service validation and reachability helpers
    deps = get_supplier_dependencies(supplier_id, graph=G)
    downstream_info = get_downstream_impact(supplier_id, graph=G)

    period_context: dict[str, Any] = {}
    if feature_period is not None:
        period_context = _lookup_period_context(resolved_dir, supplier_id, feature_period)

    alt_rows = _load_csv_optional(resolved_dir, "alternative_suppliers.csv")
    root_attrs = dict(G.nodes[supplier_id])
    root_loss = float(severity) / 100.0

    # Evaluate direct component impacts & alternative supplier mitigation on outgoing edges
    direct_edge_loss: dict[str, float] = {}
    affected_components_map: dict[str, dict[str, Any]] = {}
    direct_spend_at_risk = 0.0
    unmitigated_single_source_components = 0

    for edge in deps["downstream"]:
        edge_id = edge["edge_id"]
        cid = str(edge["component_id"])
        share = float(edge["volume_share_pct"] or 0.0) / 100.0
        spend = float(edge["annual_spend_usd_k"] or 0.0)
        is_ss = bool(edge["is_single_source"])

        alt_info = _best_alternative_for_pair(alt_rows, supplier_id, cid)
        raw_loss = root_loss * share
        eff_loss = raw_loss * (1.0 - float(alt_info["mitigation_factor"]))
        direct_edge_loss[edge_id] = eff_loss

        if root_loss > 0.0:
            direct_spend_at_risk += spend * eff_loss

        comp_entry = affected_components_map.get(cid)
        if comp_entry is None:
            is_unmitigated_ss = is_ss and alt_info["status"] != "PRE_QUALIFIED" and root_loss > 0.0
            if is_unmitigated_ss:
                unmitigated_single_source_components += 1
            affected_components_map[cid] = {
                "component_id": cid,
                "component_name": edge.get("component_name"),
                "is_single_source": is_ss,
                "affected_edge_count": 1,
                "annual_spend_usd_k": round(spend, 2),
                "raw_loss_pct": round(raw_loss * 100.0, 2),
                "effective_loss_pct": round(eff_loss * 100.0, 2),
                "best_alternative": alt_info,
            }
        else:
            comp_entry["affected_edge_count"] += 1
            comp_entry["is_single_source"] = comp_entry["is_single_source"] or is_ss
            comp_entry["annual_spend_usd_k"] = round(comp_entry["annual_spend_usd_k"] + spend, 2)
            comp_entry["raw_loss_pct"] = round(max(comp_entry["raw_loss_pct"], raw_loss * 100.0), 2)
            comp_entry["effective_loss_pct"] = round(max(comp_entry["effective_loss_pct"], eff_loss * 100.0), 2)

    # Topological wave propagation along DAG
    node_impact: dict[str, float] = {supplier_id: root_loss}
    hop_map: dict[str, int] = {}
    for row in downstream_info["affected_suppliers"]:
        hop_map[row["supplier_id"]] = int(row["hop_distance"])
    for row in downstream_info["affected_manufacturers"]:
        hop_map[row["manufacturer_id"]] = int(row["hop_distance"])
    for row in downstream_info["affected_products"]:
        hop_map[row["product_id"]] = int(row["hop_distance"])

    if root_loss > 0.0:
        for node in nx.topological_sort(G):
            if node not in hop_map:
                continue
            incoming_loss = 0.0
            for u, _v, key, attrs in G.in_edges(node, keys=True, data=True):
                u_imp = node_impact.get(u, 0.0)
                if u_imp <= 0.0:
                    continue
                if u == supplier_id:
                    incoming_loss += direct_edge_loss.get(str(key), 0.0)
                elif attrs.get("relationship_type") == "produces_product":
                    factor = 1.0 if attrs.get("is_mandatory") else 0.5
                    incoming_loss += u_imp * factor
                else:
                    share = float(attrs.get("volume_share_pct") or 0.0) / 100.0
                    incoming_loss += u_imp * share
            if incoming_loss > 0.0:
                node_impact[node] = min(1.0, incoming_loss)

    affected_suppliers: list[dict[str, Any]] = []
    affected_manufacturers: list[dict[str, Any]] = []
    affected_products: list[dict[str, Any]] = []

    if root_loss > 0.0:
        for row in downstream_info["affected_suppliers"]:
            nid = row["supplier_id"]
            imp = node_impact.get(nid, 0.0)
            if imp > 0.0:
                affected_suppliers.append({
                    **row,
                    "impact_score_pct": round(imp * 100.0, 2),
                    "impact_level": _impact_band(imp),
                })
        for row in downstream_info["affected_manufacturers"]:
            nid = row["manufacturer_id"]
            imp = node_impact.get(nid, 0.0)
            if imp > 0.0:
                affected_manufacturers.append({
                    **row,
                    "impact_score_pct": round(imp * 100.0, 2),
                    "impact_level": _impact_band(imp),
                })
        for row in downstream_info["affected_products"]:
            nid = row["product_id"]
            imp = node_impact.get(nid, 0.0)
            if imp > 0.0:
                affected_products.append({
                    **row,
                    "impact_score_pct": round(imp * 100.0, 2),
                    "impact_level": _impact_band(imp),
                })

    all_downstream_scores = [
        x["impact_score_pct"]
        for x in (affected_suppliers + affected_manufacturers + affected_products)
    ]
    total_affected = len(all_downstream_scores)
    peak_pct = round(max(all_downstream_scores), 2) if all_downstream_scores else 0.0
    avg_pct = round(sum(all_downstream_scores) / total_affected, 2) if total_affected else 0.0
    critical_cnt = sum(
        1 for x in (affected_suppliers + affected_manufacturers + affected_products)
        if x["impact_level"] == "CRITICAL"
    )
    high_cnt = sum(
        1 for x in (affected_suppliers + affected_manufacturers + affected_products)
        if x["impact_level"] == "HIGH"
    )

    overall_band = _impact_band(peak_pct / 100.0) if total_affected > 0 else "NONE"
    sim_id = f"SIM-{supplier_id}-S{int(round(severity))}"

    return {
        "simulation_id": sim_id,
        "scenario_type": scenario_type,
        "severity": float(severity),
        "feature_period": feature_period,
        "failed_supplier": {
            "supplier_id": supplier_id,
            "supplier_name": root_attrs.get("name"),
            "tier": root_attrs.get("tier"),
            "location_id": root_attrs.get("location_id"),
            "region_code": root_attrs.get("region_code"),
            "specialty_category": root_attrs.get("specialty_category"),
            "period_context": period_context or None,
        },
        "affected_components": sorted(
            affected_components_map.values(),
            key=lambda x: (-x["effective_loss_pct"], x["component_id"]),
        ) if root_loss > 0.0 else [],
        "affected_nodes_by_entity_type": {
            "suppliers": affected_suppliers,
            "manufacturers": affected_manufacturers,
            "products": affected_products,
        },
        "affected_suppliers": affected_suppliers,
        "affected_manufacturers": affected_manufacturers,
        "affected_products": affected_products,
        "total_affected_entities": total_affected,
        "entity_impact_counts": {
            "suppliers": len(affected_suppliers),
            "manufacturers": len(affected_manufacturers),
            "products": len(affected_products),
        },
        "criticality_impact_summary": {
            "overall_severity_band": overall_band,
            "peak_downstream_impact_pct": peak_pct,
            "avg_downstream_impact_pct": avg_pct,
            "critical_nodes_count": critical_cnt,
            "high_impact_nodes_count": high_cnt,
            "unmitigated_single_source_components": unmitigated_single_source_components,
            "direct_annual_spend_at_risk_usd_k": round(direct_spend_at_risk, 2),
        },
        "assumptions_and_limitations": ASSUMPTIONS_AND_LIMITATIONS,
        **PROVENANCE,
    }
