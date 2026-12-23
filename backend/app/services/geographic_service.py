"""Geographic Intelligence service for SUPPLYGUARD AI.

Aggregates actual hub coordinates, supplier/manufacturer footprints, trade
corridor exposure, and baseline geographic/geopolitical risk indices from the
synthetic CSV datasets.

IMPORTANT:
- Uses actual coordinates from ``locations.csv``; never fabricates missing or
  invalid coordinates.
- All records are 100% synthetic (``data_origin = "synthetic"``).
"""

from __future__ import annotations

import csv
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

from app.services.graph_service import DEFAULT_DATA_DIR

PROVENANCE = {
    "data_origin": "synthetic",
    "is_synthetic": True,
}


def _load_csv(data_dir: Path, filename: str, required: bool = True) -> list[dict[str, str]]:
    path = data_dir / filename
    if not path.exists():
        if required:
            raise FileNotFoundError(f"Required dataset file not found: {path}")
        return []
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _parse_valid_coords(lat_raw: Any, lon_raw: Any) -> tuple[float | None, float | None, bool, str | None]:
    """Validate latitude [-90, 90] and longitude [-180, 180] without inventing values."""
    if lat_raw is None or lon_raw is None or str(lat_raw).strip() == "" or str(lon_raw).strip() == "":
        return None, None, False, "Missing latitude or longitude"
    try:
        lat = float(lat_raw)
        lon = float(lon_raw)
    except (TypeError, ValueError):
        return None, None, False, "Non-numeric latitude or longitude"
    if not (math.isfinite(lat) and math.isfinite(lon)):
        return None, None, False, "Non-finite latitude or longitude"
    if not (-90.0 <= lat <= 90.0):
        return None, None, False, f"Latitude out of range [-90, 90]: {lat}"
    if not (-180.0 <= lon <= 180.0):
        return None, None, False, f"Longitude out of range [-180, 180]: {lon}"
    return lat, lon, True, None


def _risk_band(index_val: float) -> str:
    if index_val >= 55.0:
        return "HIGH"
    if index_val >= 35.0:
        return "MEDIUM"
    return "LOW"


def _location_composite_risk(loc: dict[str, str]) -> float:
    geo = float(loc["geopolitical_risk_index"])
    nat = float(loc["natural_disaster_risk_index"])
    return round((geo + nat) / 2.0, 2)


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


def get_supplier_locations(
    region: str | None = None,
    tier: int | None = None,
    min_risk_index: float | None = None,
    risk_level: str | None = None,
    data_dir: Path | str = DEFAULT_DATA_DIR,
) -> dict[str, Any]:
    """Return supplier locations with actual coordinates, optionally filtered by region, tier, or risk."""
    if tier is not None and tier not in (1, 2, 3):
        raise ValueError(f"tier must be 1, 2, or 3, got {tier}.")
    if min_risk_index is not None and not (0.0 <= min_risk_index <= 100.0):
        raise ValueError(f"min_risk_index must be between 0 and 100, got {min_risk_index}.")
    if risk_level is not None and risk_level.upper() not in ("LOW", "MEDIUM", "HIGH"):
        raise ValueError(f"risk_level must be LOW, MEDIUM, or HIGH, got '{risk_level}'.")

    d = Path(data_dir)
    loc_rows = _load_csv(d, "locations.csv")
    sup_rows = _load_csv(d, "suppliers.csv")
    latest_risk, latest_period = _load_latest_risk_by_supplier(d)

    loc_map = {r["location_id"]: r for r in loc_rows}
    if region is not None:
        valid_regions = sorted({r["region_code"] for r in loc_rows})
        if region not in valid_regions:
            raise ValueError(f"Invalid region '{region}'. Valid regions: {valid_regions}")

    items: list[dict[str, Any]] = []
    invalid_coord_count = 0
    for s in sup_rows:
        sid = s["supplier_id"]
        loc_id = s["primary_location_id"]
        loc = loc_map.get(loc_id)
        if loc is None:
            invalid_coord_count += 1
            continue

        sup_tier = int(s["tier"])
        if tier is not None and sup_tier != tier:
            continue
        if region is not None and loc["region_code"] != region:
            continue

        comp_risk = _location_composite_risk(loc)
        band = _risk_band(comp_risk)
        if min_risk_index is not None and comp_risk < min_risk_index:
            continue
        if risk_level is not None and band != risk_level.upper():
            continue

        lat, lon, valid, coord_err = _parse_valid_coords(loc.get("latitude"), loc.get("longitude"))
        if not valid:
            invalid_coord_count += 1

        r_row = latest_risk.get(sid)
        items.append({
            "supplier_id": sid,
            "supplier_name": s["supplier_name"],
            "tier": sup_tier,
            "specialty_category": s["specialty_category"],
            "location_id": loc_id,
            "hub_name": loc["hub_name"],
            "region_code": loc["region_code"],
            "country_code": loc["country_code"],
            "trade_corridor_group": loc["trade_corridor_group"],
            "latitude": lat,
            "longitude": lon,
            "coordinates_valid": valid,
            "coordinate_error": coord_err,
            "geopolitical_risk_index": float(loc["geopolitical_risk_index"]),
            "natural_disaster_risk_index": float(loc["natural_disaster_risk_index"]),
            "port_congestion_baseline": float(loc["port_congestion_baseline"]),
            "infrastructure_quality_score": float(loc["infrastructure_quality_score"]),
            "composite_location_risk_index": comp_risk,
            "location_risk_level": band,
            "latest_geopolitical_exposure_score": float(r_row["geopolitical_exposure_score"]) if r_row else None,
            "latest_geographic_risk_score": float(r_row["geographic_risk_score"]) if r_row else None,
            "risk_context_period": latest_period if r_row else None,
            **PROVENANCE,
        })

    items.sort(key=lambda x: (-x["composite_location_risk_index"], x["supplier_id"]))
    return {
        "count": len(items),
        "invalid_coordinate_count": invalid_coord_count,
        "filters": {
            "region": region,
            "tier": tier,
            "min_risk_index": min_risk_index,
            "risk_level": risk_level.upper() if risk_level else None,
        },
        "risk_context_period": latest_period,
        "suppliers": items,
        **PROVENANCE,
    }


def get_region_concentration(data_dir: Path | str = DEFAULT_DATA_DIR) -> dict[str, Any]:
    """Aggregate supplier, manufacturer, and single-source exposure by geographic region."""
    d = Path(data_dir)
    loc_rows = _load_csv(d, "locations.csv")
    sup_rows = _load_csv(d, "suppliers.csv")
    mfg_rows = _load_csv(d, "manufacturers.csv")
    dep_rows = _load_csv(d, "supply_dependencies.csv")

    loc_map = {r["location_id"]: r for r in loc_rows}
    total_suppliers = len(sup_rows)

    sup_by_region: dict[str, list[dict[str, str]]] = defaultdict(list)
    mfg_by_region: dict[str, int] = defaultdict(int)
    locs_by_region: dict[str, list[dict[str, str]]] = defaultdict(list)
    ss_edges_by_region: dict[str, int] = defaultdict(int)
    total_edges_by_region: dict[str, int] = defaultdict(int)
    spend_by_region: dict[str, float] = defaultdict(float)

    for loc in loc_rows:
        locs_by_region[loc["region_code"]].append(loc)

    sup_region_map: dict[str, str] = {}
    for s in sup_rows:
        loc = loc_map.get(s["primary_location_id"])
        if loc:
            reg = loc["region_code"]
            sup_by_region[reg].append(s)
            sup_region_map[s["supplier_id"]] = reg

    for m in mfg_rows:
        loc = loc_map.get(m["location_id"])
        if loc:
            mfg_by_region[loc["region_code"]] += 1

    for dep in dep_rows:
        reg = sup_region_map.get(dep["upstream_supplier_id"])
        if not reg:
            continue
        total_edges_by_region[reg] += 1
        spend_by_region[reg] += float(dep["annual_spend_usd_k"])
        if str(dep["is_single_source"]).strip().lower() == "true":
            ss_edges_by_region[reg] += 1

    regions: list[dict[str, Any]] = []
    for reg, locs in sorted(locs_by_region.items()):
        sups = sup_by_region.get(reg, [])
        cnt = len(sups)
        tier_counts = {
            "tier_1": sum(1 for s in sups if int(s["tier"]) == 1),
            "tier_2": sum(1 for s in sups if int(s["tier"]) == 2),
            "tier_3": sum(1 for s in sups if int(s["tier"]) == 3),
        }
        avg_geo = sum(float(l["geopolitical_risk_index"]) for l in locs) / len(locs)
        avg_nat = sum(float(l["natural_disaster_risk_index"]) for l in locs) / len(locs)
        avg_port = sum(float(l["port_congestion_baseline"]) for l in locs) / len(locs)
        avg_infra = sum(float(l["infrastructure_quality_score"]) for l in locs) / len(locs)
        comp = round((avg_geo + avg_nat) / 2.0, 2)

        regions.append({
            "region_code": reg,
            "location_count": len(locs),
            "supplier_count": cnt,
            "supplier_share_pct": round(100.0 * cnt / total_suppliers, 2) if total_suppliers else 0.0,
            "tier_distribution": tier_counts,
            "manufacturer_count": mfg_by_region.get(reg, 0),
            "outgoing_dependency_count": total_edges_by_region.get(reg, 0),
            "single_source_edge_count": ss_edges_by_region.get(reg, 0),
            "annual_spend_usd_k": round(spend_by_region.get(reg, 0.0), 2),
            "avg_geopolitical_risk_index": round(avg_geo, 2),
            "avg_natural_disaster_risk_index": round(avg_nat, 2),
            "avg_port_congestion_baseline": round(avg_port, 2),
            "avg_infrastructure_quality_score": round(avg_infra, 2),
            "composite_region_risk_index": comp,
            "region_risk_level": _risk_band(comp),
            **PROVENANCE,
        })

    regions.sort(key=lambda x: (-x["supplier_count"], -x["composite_region_risk_index"], x["region_code"]))
    return {
        "total_regions": len(regions),
        "total_suppliers": total_suppliers,
        "regions": regions,
        **PROVENANCE,
    }


def get_geographic_summary(data_dir: Path | str = DEFAULT_DATA_DIR) -> dict[str, Any]:
    """Return overall geographic exposure summary across all hubs, regions, and corridors."""
    d = Path(data_dir)
    loc_rows = _load_csv(d, "locations.csv")
    sup_rows = _load_csv(d, "suppliers.csv")
    mfg_rows = _load_csv(d, "manufacturers.csv")
    dep_rows = _load_csv(d, "supply_dependencies.csv")

    reg_data = get_region_concentration(d)
    regions = reg_data["regions"]

    used_loc_ids = {s["primary_location_id"] for s in sup_rows} | {m["location_id"] for m in mfg_rows}
    unused_loc_ids = sorted(l["location_id"] for l in loc_rows if l["location_id"] not in used_loc_ids)

    corridor_counts: dict[str, int] = defaultdict(int)
    for dep in dep_rows:
        corridor_counts[dep["corridor_group"]] += 1

    valid_coords = 0
    invalid_coords = 0
    for loc in loc_rows:
        _, _, ok, _ = _parse_valid_coords(loc.get("latitude"), loc.get("longitude"))
        if ok:
            valid_coords += 1
        else:
            invalid_coords += 1

    # Herfindahl-Hirschman concentration index on supplier shares (0..10000)
    hhi = round(sum((r["supplier_share_pct"] ** 2) for r in regions), 2)
    high_risk_suppliers = sum(
        1 for s in get_supplier_locations(risk_level="HIGH", data_dir=d)["suppliers"]
    )

    return {
        "total_locations": len(loc_rows),
        "active_locations": len(loc_rows) - len(unused_loc_ids),
        "unused_location_ids": unused_loc_ids,
        "valid_coordinate_locations": valid_coords,
        "invalid_coordinate_locations": invalid_coords,
        "total_suppliers": len(sup_rows),
        "high_risk_location_suppliers": high_risk_suppliers,
        "total_manufacturers": len(mfg_rows),
        "total_regions": len(regions),
        "top_region_by_supplier_count": regions[0]["region_code"] if regions else None,
        "top_region_share_pct": regions[0]["supplier_share_pct"] if regions else 0.0,
        "regional_concentration_hhi": hhi,
        "dependency_count_by_corridor": dict(sorted(corridor_counts.items(), key=lambda kv: (-kv[1], kv[0]))),
        "methodology_note": (
            "composite_location_risk_index = mean(geopolitical_risk_index, natural_disaster_risk_index). "
            "Risk bands: HIGH >= 55, MEDIUM >= 35, LOW < 35. HHI sums squared regional supplier share percentages."
        ),
        **PROVENANCE,
    }


def get_location_details(
    location_id: str,
    data_dir: Path | str = DEFAULT_DATA_DIR,
) -> dict[str, Any]:
    """Return metadata, coordinates, suppliers, and manufacturers anchored at a location."""
    if not location_id or not isinstance(location_id, str):
        raise ValueError("location_id must be a non-empty string.")

    d = Path(data_dir)
    loc_rows = _load_csv(d, "locations.csv")
    sup_rows = _load_csv(d, "suppliers.csv")
    mfg_rows = _load_csv(d, "manufacturers.csv")
    latest_risk, latest_period = _load_latest_risk_by_supplier(d)

    loc = next((r for r in loc_rows if r["location_id"] == location_id), None)
    if loc is None:
        raise KeyError(f"Location ID not found: {location_id}")

    lat, lon, valid, coord_err = _parse_valid_coords(loc.get("latitude"), loc.get("longitude"))
    comp_risk = _location_composite_risk(loc)

    suppliers_here = []
    for s in sup_rows:
        if s["primary_location_id"] != location_id:
            continue
        r_row = latest_risk.get(s["supplier_id"])
        suppliers_here.append({
            "supplier_id": s["supplier_id"],
            "supplier_name": s["supplier_name"],
            "tier": int(s["tier"]),
            "specialty_category": s["specialty_category"],
            "company_size_band": s["company_size_band"],
            "is_critical_tier": str(s["is_critical_tier"]).strip().lower() == "true",
            "latest_on_time_delivery_rate_pct": float(r_row["on_time_delivery_rate_pct"]) if r_row else None,
            "latest_financial_stability_score": float(r_row["financial_stability_score"]) if r_row else None,
            "risk_context_period": latest_period if r_row else None,
        })
    suppliers_here.sort(key=lambda x: (x["tier"], x["supplier_id"]))

    mfgs_here = [
        {
            "manufacturer_id": m["manufacturer_id"],
            "manufacturer_name": m["manufacturer_name"],
            "facility_type": m["facility_type"],
            "max_monthly_output_units": int(m["max_monthly_output_units"]),
            "safety_stock_days": float(m["safety_stock_days"]),
        }
        for m in mfg_rows
        if m["location_id"] == location_id
    ]
    mfgs_here.sort(key=lambda x: x["manufacturer_id"])

    return {
        "location_id": loc["location_id"],
        "hub_name": loc["hub_name"],
        "region_code": loc["region_code"],
        "country_code": loc["country_code"],
        "trade_corridor_group": loc["trade_corridor_group"],
        "latitude": lat,
        "longitude": lon,
        "coordinates_valid": valid,
        "coordinate_error": coord_err,
        "geopolitical_risk_index": float(loc["geopolitical_risk_index"]),
        "natural_disaster_risk_index": float(loc["natural_disaster_risk_index"]),
        "port_congestion_baseline": float(loc["port_congestion_baseline"]),
        "infrastructure_quality_score": float(loc["infrastructure_quality_score"]),
        "composite_location_risk_index": comp_risk,
        "location_risk_level": _risk_band(comp_risk),
        "supplier_count": len(suppliers_here),
        "manufacturer_count": len(mfgs_here),
        "suppliers": suppliers_here,
        "manufacturers": mfgs_here,
        **PROVENANCE,
    }
