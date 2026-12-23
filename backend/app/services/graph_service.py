"""Reusable NetworkX MultiDiGraph service for SUPPLYGUARD AI.

Builds the canonical directed multi-tier supply-chain graph from the synthetic
CSV datasets under ``backend/data/synthetic/`` while preserving all parallel
component dependency and BOM edges.

All returned records carry explicit synthetic provenance metadata
(``data_origin = "synthetic"``, ``is_synthetic = True``).
"""

from __future__ import annotations

import csv
import math
from pathlib import Path
from typing import Any

import networkx as nx

# Default path: <repo_root>/backend/data/synthetic
DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "synthetic"

REQUIRED_CSV_FILES = (
    "locations.csv",
    "suppliers.csv",
    "manufacturers.csv",
    "components.csv",
    "products.csv",
    "supply_dependencies.csv",
    "product_bom.csv",
    "alternative_suppliers.csv",
)

PROVENANCE = {"data_origin": "synthetic", "is_synthetic": True}


def _to_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() == "true"


def _load_csv(data_dir: Path, filename: str) -> list[dict[str, str]]:
    path = data_dir / filename
    if not path.exists():
        raise FileNotFoundError(f"Required dataset file not found: {path}")
    with path.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError(f"Dataset file is empty: {path}")
    return rows


def _ensure_graph(
    graph: nx.MultiDiGraph | None,
    data_dir: Path | str,
) -> nx.MultiDiGraph:
    if graph is not None:
        if not isinstance(graph, nx.MultiDiGraph):
            raise TypeError(
                f"Expected nx.MultiDiGraph to preserve parallel edges, got {type(graph).__name__}."
            )
        return graph
    return load_supply_chain_graph(data_dir)


def _validate_supplier_id(graph: nx.MultiDiGraph, supplier_id: str) -> dict[str, Any]:
    if not supplier_id or not isinstance(supplier_id, str):
        raise ValueError("supplier_id must be a non-empty string.")
    if supplier_id not in graph:
        raise KeyError(f"Supplier ID not found in supply-chain graph: {supplier_id}")
    attrs = dict(graph.nodes[supplier_id])
    if attrs.get("entity_type") != "supplier":
        raise ValueError(
            f"Node '{supplier_id}' exists but is entity_type='{attrs.get('entity_type')}', not 'supplier'."
        )
    return attrs


def load_supply_chain_graph(data_dir: Path | str = DEFAULT_DATA_DIR) -> nx.MultiDiGraph:
    """Load synthetic CSV files and construct the canonical directed MultiDiGraph.

    Nodes represent Tier 3/2/1 suppliers, manufacturers, and final products.
    Edges are keyed by ``dependency_id`` or ``bom_id`` so parallel component
    relationships between the same node pair are never overwritten.
    """
    resolved_dir = Path(data_dir)
    if not resolved_dir.exists():
        raise FileNotFoundError(f"Supply-chain data directory does not exist: {resolved_dir}")

    missing = [name for name in REQUIRED_CSV_FILES if not (resolved_dir / name).exists()]
    if missing:
        raise FileNotFoundError(
            f"Missing required CSV files in {resolved_dir}: {', '.join(missing)}"
        )

    locations = {r["location_id"]: r for r in _load_csv(resolved_dir, "locations.csv")}
    components = {r["component_id"]: r for r in _load_csv(resolved_dir, "components.csv")}
    suppliers = _load_csv(resolved_dir, "suppliers.csv")
    manufacturers = _load_csv(resolved_dir, "manufacturers.csv")
    products = _load_csv(resolved_dir, "products.csv")
    dependencies = _load_csv(resolved_dir, "supply_dependencies.csv")
    boms = _load_csv(resolved_dir, "product_bom.csv")

    G = nx.MultiDiGraph()
    G.graph["name"] = "SUPPLYGUARD_AI_MULTI_TIER_SUPPLY_CHAIN"
    G.graph["data_dir"] = str(resolved_dir)
    G.graph.update(PROVENANCE)

    # 1. Supplier nodes (Tier 3, Tier 2, Tier 1)
    for row in suppliers:
        sid = row["supplier_id"]
        loc_id = row["primary_location_id"]
        loc = locations.get(loc_id, {})
        G.add_node(
            sid,
            id=sid,
            name=row["supplier_name"],
            entity_type="supplier",
            tier=int(row["tier"]),
            location_id=loc_id,
            region_code=loc.get("region_code"),
            country_code=loc.get("country_code"),
            specialty_category=row["specialty_category"],
            company_size_band=row["company_size_band"],
            max_monthly_capacity_units=int(row["max_monthly_capacity_units"]),
            annual_revenue_band_usd_m=float(row["annual_revenue_band_usd_m"]),
            certifications_count=int(row["certifications_count"]),
            is_critical_tier=_to_bool(row["is_critical_tier"]),
            geopolitical_risk_index=float(loc["geopolitical_risk_index"]) if loc else None,
            natural_disaster_risk_index=float(loc["natural_disaster_risk_index"]) if loc else None,
            data_origin=row.get("data_origin", "synthetic"),
            is_synthetic=_to_bool(row.get("is_synthetic", True)),
        )

    # 2. Manufacturer nodes
    for row in manufacturers:
        mid = row["manufacturer_id"]
        loc_id = row["location_id"]
        loc = locations.get(loc_id, {})
        G.add_node(
            mid,
            id=mid,
            name=row["manufacturer_name"],
            entity_type="manufacturer",
            tier=None,
            location_id=loc_id,
            region_code=loc.get("region_code"),
            country_code=loc.get("country_code"),
            facility_type=row["facility_type"],
            max_monthly_output_units=int(row["max_monthly_output_units"]),
            baseline_utilization_pct=float(row["baseline_utilization_pct"]),
            safety_stock_days=float(row["safety_stock_days"]),
            data_origin=row.get("data_origin", "synthetic"),
            is_synthetic=_to_bool(row.get("is_synthetic", True)),
        )

    # 3. Product nodes
    for row in products:
        pid = row["product_id"]
        G.add_node(
            pid,
            id=pid,
            name=row["product_name"],
            entity_type="product",
            tier=None,
            location_id=None,
            region_code=None,
            country_code=None,
            product_line=row["product_line"],
            unit_price_usd=float(row["unit_price_usd"]),
            monthly_demand_units=int(row["monthly_demand_units"]),
            revenue_criticality_weight=float(row["revenue_criticality_weight"]),
            data_origin=row.get("data_origin", "synthetic"),
            is_synthetic=_to_bool(row.get("is_synthetic", True)),
        )

    # 4. Directed supply_dependencies edges (keyed by dependency_id)
    for row in dependencies:
        dep_id = row["dependency_id"]
        u = row["upstream_supplier_id"]
        dtype = row["downstream_entity_type"]
        if dtype == "SUPPLIER":
            v = row["downstream_supplier_id"]
            rel_type = "supplies_supplier"
        elif dtype == "MANUFACTURER":
            v = row["downstream_manufacturer_id"]
            rel_type = "supplies_manufacturer"
        else:
            raise ValueError(f"Unknown downstream_entity_type '{dtype}' in {dep_id}")

        if u not in G or v not in G:
            raise ValueError(f"Edge {dep_id} references unknown node(s): {u} -> {v}")

        cid = row["component_id"]
        cmp_row = components.get(cid, {})
        G.add_edge(
            u,
            v,
            key=dep_id,
            edge_id=dep_id,
            dependency_id=dep_id,
            bom_id=None,
            component_id=cid,
            component_name=cmp_row.get("component_name"),
            component_criticality=cmp_row.get("criticality_level"),
            edge_tier_transition=row["edge_tier_transition"],
            volume_share_pct=float(row["volume_share_pct"]),
            annual_spend_usd_k=float(row["annual_spend_usd_k"]),
            contracted_lead_time_days=int(row["contracted_lead_time_days"]),
            transport_mode=row["transport_mode"],
            corridor_group=row["corridor_group"],
            is_single_source=_to_bool(row["is_single_source"]),
            relationship_type=rel_type,
            data_origin=row.get("data_origin", "synthetic"),
            is_synthetic=_to_bool(row.get("is_synthetic", True)),
        )

    # 5. Directed product_bom edges (keyed by bom_id)
    for row in boms:
        bom_id = row["bom_id"]
        u = row["manufacturer_id"]
        v = row["product_id"]
        if u not in G or v not in G:
            raise ValueError(f"BOM edge {bom_id} references unknown node(s): {u} -> {v}")
        cid = row["component_id"]
        cmp_row = components.get(cid, {})
        G.add_edge(
            u,
            v,
            key=bom_id,
            edge_id=bom_id,
            dependency_id=None,
            bom_id=bom_id,
            component_id=cid,
            component_name=cmp_row.get("component_name"),
            component_criticality=cmp_row.get("criticality_level"),
            volume_share_pct=None,
            annual_spend_usd_k=None,
            contracted_lead_time_days=None,
            is_single_source=None,
            units_per_product=int(row["units_per_product"]),
            is_mandatory=_to_bool(row["is_mandatory"]),
            relationship_type="produces_product",
            data_origin=row.get("data_origin", "synthetic"),
            is_synthetic=_to_bool(row.get("is_synthetic", True)),
        )

    return G


def _project_simple_digraph(graph: nx.MultiDiGraph) -> nx.DiGraph:
    """Explicitly project MultiDiGraph -> simple DiGraph for algorithms like centrality.

    Combines parallel edges into aggregated attributes without silent overwriting.
    """
    simple = nx.DiGraph()
    for n, attrs in graph.nodes(data=True):
        simple.add_node(n, **attrs)
    for u, v, _key, attrs in graph.edges(keys=True, data=True):
        if simple.has_edge(u, v):
            existing = simple[u][v]
            existing["components"].append(attrs.get("component_id"))
            existing["edge_ids"].append(attrs.get("edge_id"))
            existing["edge_count"] += 1
            if attrs.get("annual_spend_usd_k") is not None:
                existing["total_annual_spend_usd_k"] += float(attrs["annual_spend_usd_k"])
            if attrs.get("contracted_lead_time_days") is not None:
                existing["max_lead_time_days"] = max(
                    existing["max_lead_time_days"], int(attrs["contracted_lead_time_days"])
                )
            if attrs.get("is_single_source"):
                existing["any_single_source"] = True
        else:
            simple.add_edge(
                u,
                v,
                components=[attrs.get("component_id")],
                edge_ids=[attrs.get("edge_id")],
                edge_count=1,
                total_annual_spend_usd_k=float(attrs.get("annual_spend_usd_k") or 0.0),
                max_lead_time_days=int(attrs.get("contracted_lead_time_days") or 0),
                any_single_source=bool(attrs.get("is_single_source")),
            )
    return simple


def get_network_summary(
    graph: nx.MultiDiGraph | None = None,
    data_dir: Path | str = DEFAULT_DATA_DIR,
) -> dict[str, Any]:
    """Return structural counts, tier distribution, and DAG/connectivity properties."""
    G = _ensure_graph(graph, data_dir)

    entity_counts = {"supplier": 0, "manufacturer": 0, "product": 0}
    tier_distribution = {"tier_1": 0, "tier_2": 0, "tier_3": 0}
    for _, attrs in G.nodes(data=True):
        etype = attrs.get("entity_type")
        if etype in entity_counts:
            entity_counts[etype] += 1
        if etype == "supplier":
            tier = attrs.get("tier")
            tier_distribution[f"tier_{tier}"] = tier_distribution.get(f"tier_{tier}", 0) + 1

    edge_type_counts: dict[str, int] = {}
    pair_counts: dict[tuple[str, str], int] = {}
    single_source_edges = 0
    supply_edges = 0

    for u, v, _k, attrs in G.edges(keys=True, data=True):
        rt = str(attrs.get("relationship_type"))
        edge_type_counts[rt] = edge_type_counts.get(rt, 0) + 1
        pair_counts[(u, v)] = pair_counts.get((u, v), 0) + 1
        if rt in ("supplies_supplier", "supplies_manufacturer"):
            supply_edges += 1
            if attrs.get("is_single_source"):
                single_source_edges += 1

    parallel_edge_pairs = sum(1 for c in pair_counts.values() if c > 1)
    isolated_nodes = sorted(nx.isolates(G))

    return {
        "node_count": G.number_of_nodes(),
        "edge_count": G.number_of_edges(),
        "entity_counts": entity_counts,
        "tier_distribution": tier_distribution,
        "edge_type_counts": edge_type_counts,
        "parallel_edge_pairs": parallel_edge_pairs,
        "single_source_edge_count": single_source_edges,
        "single_source_edge_pct": round(100.0 * single_source_edges / supply_edges, 2) if supply_edges else 0.0,
        "is_dag": bool(nx.is_directed_acyclic_graph(G)),
        "self_loop_count": nx.number_of_selfloops(G),
        "isolated_node_count": len(isolated_nodes),
        "isolated_nodes": isolated_nodes,
        "weakly_connected_components": nx.number_weakly_connected_components(G),
        "graph_type": "MultiDiGraph",
        **PROVENANCE,
    }


def get_supplier_dependencies(
    supplier_id: str,
    graph: nx.MultiDiGraph | None = None,
    data_dir: Path | str = DEFAULT_DATA_DIR,
) -> dict[str, Any]:
    """Return all parallel upstream and downstream edges for a given supplier."""
    G = _ensure_graph(graph, data_dir)
    sup_attrs = _validate_supplier_id(G, supplier_id)

    upstream: list[dict[str, Any]] = []
    for u, _v, key, attrs in G.in_edges(supplier_id, keys=True, data=True):
        u_attrs = G.nodes[u]
        upstream.append({
            "edge_id": key,
            "source_id": u,
            "source_name": u_attrs.get("name"),
            "source_entity_type": u_attrs.get("entity_type"),
            "source_tier": u_attrs.get("tier"),
            "component_id": attrs.get("component_id"),
            "component_name": attrs.get("component_name"),
            "volume_share_pct": attrs.get("volume_share_pct"),
            "annual_spend_usd_k": attrs.get("annual_spend_usd_k"),
            "contracted_lead_time_days": attrs.get("contracted_lead_time_days"),
            "transport_mode": attrs.get("transport_mode"),
            "corridor_group": attrs.get("corridor_group"),
            "is_single_source": attrs.get("is_single_source"),
            "relationship_type": attrs.get("relationship_type"),
        })

    downstream: list[dict[str, Any]] = []
    for _u, v, key, attrs in G.out_edges(supplier_id, keys=True, data=True):
        v_attrs = G.nodes[v]
        downstream.append({
            "edge_id": key,
            "target_id": v,
            "target_name": v_attrs.get("name"),
            "target_entity_type": v_attrs.get("entity_type"),
            "target_tier": v_attrs.get("tier"),
            "component_id": attrs.get("component_id"),
            "component_name": attrs.get("component_name"),
            "volume_share_pct": attrs.get("volume_share_pct"),
            "annual_spend_usd_k": attrs.get("annual_spend_usd_k"),
            "contracted_lead_time_days": attrs.get("contracted_lead_time_days"),
            "transport_mode": attrs.get("transport_mode"),
            "corridor_group": attrs.get("corridor_group"),
            "is_single_source": attrs.get("is_single_source"),
            "relationship_type": attrs.get("relationship_type"),
        })

    upstream.sort(key=lambda x: x["edge_id"])
    downstream.sort(key=lambda x: x["edge_id"])

    return {
        "supplier_id": supplier_id,
        "supplier_name": sup_attrs.get("name"),
        "tier": sup_attrs.get("tier"),
        "upstream_count": len(upstream),
        "downstream_count": len(downstream),
        "upstream": upstream,
        "downstream": downstream,
        **PROVENANCE,
    }


def get_downstream_impact(
    supplier_id: str,
    graph: nx.MultiDiGraph | None = None,
    data_dir: Path | str = DEFAULT_DATA_DIR,
) -> dict[str, Any]:
    """Identify all downstream suppliers, manufacturers, and products reachable from a supplier."""
    G = _ensure_graph(graph, data_dir)
    sup_attrs = _validate_supplier_id(G, supplier_id)

    # Shortest directed path lengths to every reachable downstream node
    distances = nx.single_source_shortest_path_length(G, supplier_id)
    distances.pop(supplier_id, None)

    affected_suppliers: list[dict[str, Any]] = []
    affected_manufacturers: list[dict[str, Any]] = []
    affected_products: list[dict[str, Any]] = []

    for node_id, hops in sorted(distances.items(), key=lambda kv: (kv[1], kv[0])):
        attrs = G.nodes[node_id]
        etype = attrs.get("entity_type")
        if etype == "supplier":
            affected_suppliers.append({
                "supplier_id": node_id,
                "name": attrs.get("name"),
                "tier": attrs.get("tier"),
                "location_id": attrs.get("location_id"),
                "hop_distance": int(hops),
            })
        elif etype == "manufacturer":
            affected_manufacturers.append({
                "manufacturer_id": node_id,
                "name": attrs.get("name"),
                "location_id": attrs.get("location_id"),
                "facility_type": attrs.get("facility_type"),
                "hop_distance": int(hops),
            })
        elif etype == "product":
            affected_products.append({
                "product_id": node_id,
                "name": attrs.get("name"),
                "product_line": attrs.get("product_line"),
                "monthly_demand_units": attrs.get("monthly_demand_units"),
                "revenue_criticality_weight": attrs.get("revenue_criticality_weight"),
                "hop_distance": int(hops),
            })

    return {
        "supplier_id": supplier_id,
        "supplier_name": sup_attrs.get("name"),
        "tier": sup_attrs.get("tier"),
        "total_downstream_nodes": len(distances),
        "affected_supplier_count": len(affected_suppliers),
        "affected_manufacturer_count": len(affected_manufacturers),
        "affected_product_count": len(affected_products),
        "affected_suppliers": affected_suppliers,
        "affected_manufacturers": affected_manufacturers,
        "affected_products": affected_products,
        **PROVENANCE,
    }


def calculate_supplier_criticality(
    graph: nx.MultiDiGraph | None = None,
    data_dir: Path | str = DEFAULT_DATA_DIR,
) -> list[dict[str, Any]]:
    """Calculate composite criticality score [0.0, 1.0] for every supplier.

    Weighted components:
      - 0.30 * normalized downstream reachability
      - 0.20 * normalized betweenness centrality (on explicit DiGraph projection)
      - 0.25 * single-source outgoing exposure share
      - 0.25 * normalized dependent manufacturers + products count
    """
    G = _ensure_graph(graph, data_dir)
    simple_G = _project_simple_digraph(G)
    betweenness = nx.betweenness_centrality(simple_G, normalized=True)

    supplier_ids = sorted(
        n for n, attrs in G.nodes(data=True) if attrs.get("entity_type") == "supplier"
    )
    raw_rows: list[dict[str, Any]] = []
    max_reach = 1
    max_bc = max((float(betweenness.get(sid, 0.0)) for sid in supplier_ids), default=0.0)
    max_dep_mp = 1

    for sid in supplier_ids:
        desc = nx.descendants(G, sid)
        reach = len(desc)
        dep_mfgs = sum(1 for n in desc if G.nodes[n].get("entity_type") == "manufacturer")
        dep_prds = sum(1 for n in desc if G.nodes[n].get("entity_type") == "product")
        dep_mp = dep_mfgs + dep_prds

        out_edges = list(G.out_edges(sid, data=True))
        if out_edges:
            ss_exposure = sum(1 for _, _, a in out_edges if a.get("is_single_source")) / len(out_edges)
        else:
            ss_exposure = 0.0

        bc_val = float(betweenness.get(sid, 0.0))
        max_reach = max(max_reach, reach)
        max_dep_mp = max(max_dep_mp, dep_mp)

        attrs = G.nodes[sid]
        raw_rows.append({
            "supplier_id": sid,
            "supplier_name": attrs.get("name"),
            "tier": attrs.get("tier"),
            "location_id": attrs.get("location_id"),
            "region_code": attrs.get("region_code"),
            "downstream_reachability": reach,
            "betweenness_centrality": bc_val,
            "single_source_exposure": ss_exposure,
            "dependent_manufacturers": dep_mfgs,
            "dependent_products": dep_prds,
            "_dep_mp": dep_mp,
        })

    results: list[dict[str, Any]] = []
    for r in raw_rows:
        reach_norm = r["downstream_reachability"] / max_reach if max_reach > 0 else 0.0
        bc_norm = r["betweenness_centrality"] / max_bc if max_bc > 0 else 0.0
        ss_norm = r["single_source_exposure"]
        mp_norm = r["_dep_mp"] / max_dep_mp if max_dep_mp > 0 else 0.0

        score = 0.30 * reach_norm + 0.20 * bc_norm + 0.25 * ss_norm + 0.25 * mp_norm
        score = max(0.0, min(1.0, score))
        if not math.isfinite(score):
            raise ValueError(f"Non-finite criticality score computed for {r['supplier_id']}")

        results.append({
            "supplier_id": r["supplier_id"],
            "supplier_name": r["supplier_name"],
            "tier": r["tier"],
            "location_id": r["location_id"],
            "region_code": r["region_code"],
            "criticality_score": round(score, 4),
            "criticality_score_100": round(score * 100.0, 2),
            "downstream_reachability": r["downstream_reachability"],
            "downstream_reachability_norm": round(reach_norm, 4),
            "betweenness_centrality": round(r["betweenness_centrality"], 6),
            "betweenness_centrality_norm": round(bc_norm, 4),
            "single_source_exposure": round(ss_norm, 4),
            "dependent_manufacturers": r["dependent_manufacturers"],
            "dependent_products": r["dependent_products"],
            **PROVENANCE,
        })

    results.sort(key=lambda x: (-x["criticality_score"], x["supplier_id"]))
    return results


def identify_single_points_of_failure(
    graph: nx.MultiDiGraph | None = None,
    data_dir: Path | str = DEFAULT_DATA_DIR,
) -> list[dict[str, Any]]:
    """Find single-source (supplier, component) relationships with NO PRE_QUALIFIED alternative."""
    resolved_dir = Path(data_dir)
    G = _ensure_graph(graph, resolved_dir)
    alt_rows = _load_csv(resolved_dir, "alternative_suppliers.csv")

    alts_by_pair: dict[tuple[str, str], list[dict[str, str]]] = {}
    for row in alt_rows:
        pair = (row["primary_supplier_id"], row["component_id"])
        alts_by_pair.setdefault(pair, []).append(row)

    # Group single-source edges by (upstream_supplier_id, component_id)
    ss_edges_by_pair: dict[tuple[str, str], list[tuple[str, str, str, dict[str, Any]]]] = {}
    for u, v, key, attrs in G.edges(keys=True, data=True):
        if attrs.get("relationship_type") in ("supplies_supplier", "supplies_manufacturer"):
            if attrs.get("is_single_source"):
                pair = (u, str(attrs.get("component_id")))
                ss_edges_by_pair.setdefault(pair, []).append((u, v, key, attrs))

    spofs: list[dict[str, Any]] = []
    for (sup_id, comp_id), edge_list in sorted(ss_edges_by_pair.items()):
        candidates = alts_by_pair.get((sup_id, comp_id), [])
        pre_qual = sum(1 for a in candidates if a["qualification_status"] == "PRE_QUALIFIED")
        if pre_qual > 0:
            continue

        in_review = sum(1 for a in candidates if a["qualification_status"] == "IN_REVIEW")
        unqual = sum(1 for a in candidates if a["qualification_status"] == "UNQUALIFIED")

        sup_attrs = G.nodes[sup_id]
        desc = nx.descendants(G, sup_id)
        affected_products = sorted(n for n in desc if G.nodes[n].get("entity_type") == "product")
        total_spend = round(sum(float(a.get("annual_spend_usd_k") or 0.0) for _, _, _, a in edge_list), 2)
        direct_buyers = sorted({v for _, v, _, _ in edge_list})
        first_attrs = edge_list[0][3]

        spofs.append({
            "supplier_id": sup_id,
            "supplier_name": sup_attrs.get("name"),
            "tier": sup_attrs.get("tier"),
            "component_id": comp_id,
            "component_name": first_attrs.get("component_name"),
            "component_criticality": first_attrs.get("component_criticality"),
            "dependency_ids": sorted(k for _, _, k, _ in edge_list),
            "direct_buyers": direct_buyers,
            "annual_spend_usd_k": total_spend,
            "pre_qualified_alternatives": 0,
            "in_review_alternatives": in_review,
            "unqualified_alternatives": unqual,
            "downstream_products_at_risk": affected_products,
            "downstream_product_count": len(affected_products),
            **PROVENANCE,
        })

    spofs.sort(key=lambda x: (-x["downstream_product_count"], -x["annual_spend_usd_k"], x["supplier_id"]))
    return spofs


def get_graph_data(
    graph: nx.MultiDiGraph | None = None,
    data_dir: Path | str = DEFAULT_DATA_DIR,
) -> dict[str, Any]:
    """Serialize the canonical MultiDiGraph into JSON-compatible nodes and edges."""
    G = _ensure_graph(graph, data_dir)

    nodes: list[dict[str, Any]] = []
    for node_id in sorted(G.nodes()):
        attrs = dict(G.nodes[node_id])
        nodes.append({"id": node_id, **attrs})

    edges: list[dict[str, Any]] = []
    for u, v, key, attrs in sorted(G.edges(keys=True, data=True), key=lambda e: str(e[2])):
        edges.append({
            "id": str(key),
            "key": str(key),
            "source": u,
            "target": v,
            **dict(attrs),
        })

    return {
        "nodes": nodes,
        "edges": edges,
        "metadata": {
            "node_count": len(nodes),
            "edge_count": len(edges),
            "graph_type": "MultiDiGraph",
            **PROVENANCE,
        },
    }
