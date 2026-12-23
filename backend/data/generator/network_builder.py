"""Generates static multi-tier supply-chain entities and network edges.

Tables produced:
- locations (25)
- components (60)
- suppliers (120: Tier 3=45, Tier 2=45, Tier 1=30)
- manufacturers (12)
- products (10)
- supply_dependencies (~320)
- product_bom (~55)
- alternative_suppliers (~180)
"""

from __future__ import annotations

import math
import random
from collections import defaultdict
from typing import Any

from config import (
    COMPANY_SIZE_BANDS,
    DATA_ORIGIN,
    FACILITY_TYPES,
    IS_SYNTHETIC,
    PRODUCT_LINES,
    QUALIFICATION_STATUSES,
    SPECIALTY_CATEGORIES,
    TRANSPORT_MODES,
)


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2.0) ** 2
    return 2.0 * r * math.asin(math.sqrt(min(1.0, a)))


def generate_locations(rng: random.Random) -> list[dict[str, Any]]:
    """Create 25 synthetic geographic hub archetypes."""
    templates = [
        ("East Asia Port Hub A [SYN]", "EAST_ASIA", "SEA1", 31.2, 121.5, 58, 62, 68, 86, "PACIFIC"),
        ("East Asia Electronics Belt B [SYN]", "EAST_ASIA", "SEA2", 25.0, 121.5, 69, 76, 56, 88, "PACIFIC"),
        ("East Asia Industrial Corridor C [SYN]", "EAST_ASIA", "SEA3", 35.1, 129.0, 44, 52, 54, 90, "PACIFIC"),
        ("East Asia Precision Hub D [SYN]", "EAST_ASIA", "SEA4", 35.7, 139.7, 29, 72, 48, 94, "PACIFIC"),
        ("East Asia Inland Assembly E [SYN]", "EAST_ASIA", "SEA1", 29.6, 106.5, 56, 48, 52, 78, "PACIFIC"),
        ("East Asia Coastal Terminal F [SYN]", "EAST_ASIA", "SEA1", 22.5, 114.1, 59, 64, 71, 87, "MALACCA"),
        ("SE Asia Strait Hub A [SYN]", "SE_ASIA", "SNGX", 1.35, 103.8, 22, 34, 62, 95, "MALACCA"),
        ("SE Asia Manufacturing Hub B [SYN]", "SE_ASIA", "VNMX", 10.8, 106.6, 41, 59, 64, 69, "MALACCA"),
        ("SE Asia Peninsula Hub C [SYN]", "SE_ASIA", "MYSX", 5.4, 100.3, 33, 47, 52, 76, "MALACCA"),
        ("SE Asia Gateway Port D [SYN]", "SE_ASIA", "THAX", 13.7, 100.5, 45, 58, 59, 72, "MALACCA"),
        ("South Asia Coastal Hub A [SYN]", "SOUTH_ASIA", "INDX", 13.1, 80.3, 42, 61, 67, 65, "SUEZ"),
        ("South Asia Industrial Hub B [SYN]", "SOUTH_ASIA", "INDX", 19.1, 72.9, 43, 55, 69, 68, "SUEZ"),
        ("South Asia Tech Park C [SYN]", "SOUTH_ASIA", "INDX", 12.9, 77.6, 39, 32, 46, 71, "SUEZ"),
        ("MENA Logistics Hub A [SYN]", "MENA", "AEXX", 25.2, 55.3, 48, 26, 51, 85, "SUEZ"),
        ("MENA Canal Corridor B [SYN]", "MENA", "EGXX", 30.0, 32.5, 63, 29, 72, 63, "SUEZ"),
        ("Europe North Sea Port A [SYN]", "EUROPE", "NLXX", 51.9, 4.5, 18, 28, 49, 93, "INTRA_EU"),
        ("Europe Central Industrial B [SYN]", "EUROPE", "DEXX", 48.8, 9.2, 19, 22, 34, 92, "INTRA_EU"),
        ("Europe Alpine Precision C [SYN]", "EUROPE", "CHXX", 47.4, 8.5, 12, 24, 24, 96, "INTRA_EU"),
        ("Europe Eastern Assembly D [SYN]", "EUROPE", "PLXX", 51.1, 17.0, 29, 21, 36, 81, "INTRA_EU"),
        ("Europe Atlantic Hub E [SYN]", "EUROPE", "FRXX", 47.2, -1.6, 22, 26, 41, 88, "TRANSATLANTIC"),
        ("North America West Port A [SYN]", "NORTH_AMERICA", "USXX", 33.7, -118.2, 24, 57, 68, 86, "PACIFIC"),
        ("North America Midwest Hub B [SYN]", "NORTH_AMERICA", "USXX", 41.9, -87.6, 21, 31, 42, 87, "TRANSATLANTIC"),
        ("North America East Port C [SYN]", "NORTH_AMERICA", "USXX", 40.7, -74.0, 23, 35, 58, 89, "TRANSATLANTIC"),
        ("LATAM Nearshore Hub A [SYN]", "LATAM", "MXXX", 25.7, -100.3, 44, 41, 49, 70, "AMERICAS"),
        ("LATAM Atlantic Hub B [SYN]", "LATAM", "BRXX", -23.5, -46.6, 47, 38, 63, 66, "AMERICAS"),
    ]
    rows: list[dict[str, Any]] = []
    for idx, t in enumerate(templates, start=1):
        hub, region, country, lat, lon, geo, nat, port, infra, corridor = t
        rows.append({
            "location_id": f"LOC-{idx:03d}",
            "hub_name": hub,
            "region_code": region,
            "country_code": country,
            "latitude": round(lat + rng.uniform(-0.15, 0.15), 4),
            "longitude": round(lon + rng.uniform(-0.15, 0.15), 4),
            "geopolitical_risk_index": round(_clamp(geo + rng.uniform(-3.0, 3.0), 5.0, 95.0), 2),
            "natural_disaster_risk_index": round(_clamp(nat + rng.uniform(-3.0, 3.0), 5.0, 95.0), 2),
            "port_congestion_baseline": round(_clamp(port + rng.uniform(-3.0, 3.0), 10.0, 95.0), 2),
            "infrastructure_quality_score": round(_clamp(infra + rng.uniform(-2.0, 2.0), 30.0, 99.0), 2),
            "trade_corridor_group": corridor,
            "data_origin": DATA_ORIGIN,
            "is_synthetic": IS_SYNTHETIC,
        })
    return rows


def generate_components(rng: random.Random) -> list[dict[str, Any]]:
    """Create 60 synthetic components (Tier 3=24, Tier 2=22, Tier 1=14)."""
    t3_specs = [
        ("Silicon Substrate Wafer Grade-A", "SEMICONDUCTOR"),
        ("Silicon Carbide Boule Raw", "SEMICONDUCTOR"),
        ("High-Purity Copper Foil", "RAW_MATERIAL"),
        ("Rare-Earth Magnet Alloy", "RAW_MATERIAL"),
        ("Lithium Carbonate Battery Grade", "ENERGY_MODULE"),
        ("Nickel Cobalt Manganese Precursor", "ENERGY_MODULE"),
        ("Aerospace Aluminum Billet", "RAW_MATERIAL"),
        ("Stainless Steel Precision Rod", "MECHANICAL"),
        ("Ceramic Dielectric Powder", "ELECTRONICS"),
        ("Optical Quartz Glass Blank", "ELECTRONICS"),
        ("Graphite Anode Material", "ENERGY_MODULE"),
        ("Polymer Encapsulation Resin", "RAW_MATERIAL"),
        ("Lead-Free Solder Alloy", "RAW_MATERIAL"),
        ("Gold Bonding Wire Micron", "SEMICONDUCTOR"),
        ("Tungsten Contact Tip", "MECHANICAL"),
        ("Fiberglass FR4 Laminate Sheet", "ELECTRONICS"),
        ("Neodymium Oxide Powder", "RAW_MATERIAL"),
        ("Precision Bearing Steel Ring", "MECHANICAL"),
        ("Fluoropolymer Gasket Stock", "RAW_MATERIAL"),
        ("Photoresist Chemical Batch", "SEMICONDUCTOR"),
        ("Titanium Fastener Blank", "MECHANICAL"),
        ("Electrolyte Solvent Base", "ENERGY_MODULE"),
        ("Thermal Interface Compound", "ELECTRONICS"),
        ("Carbon Fiber Tow Spool", "RAW_MATERIAL"),
    ]
    t2_specs = [
        ("Multilayer Rigid PCB 12-Layer", "ELECTRONICS"),
        ("Flexible Sensor Ribbon PCB", "ELECTRONICS"),
        ("Power MOSFET Die Array", "SEMICONDUCTOR"),
        ("Edge Control Microcontroller", "SEMICONDUCTOR"),
        ("Isolated Gate Driver IC", "SEMICONDUCTOR"),
        ("Hall-Effect Current Sensor", "ELECTRONICS"),
        ("Optical Encoder Disc Assembly", "ELECTRONICS"),
        ("Brushless Stator Coil Pack", "MECHANICAL"),
        ("Harmonic Gear Reducer Core", "MECHANICAL"),
        ("Precision Linear Actuator Shaft", "MECHANICAL"),
        ("Prismatic Li-Ion Cell Pack", "ENERGY_MODULE"),
        ("Battery Thermal Cold Plate", "ENERGY_MODULE"),
        ("High-Voltage Relay Contactor", "ENERGY_MODULE"),
        ("DC-Link Film Capacitor Bank", "ELECTRONICS"),
        ("MEMS IMU Sensor Module", "SEMICONDUCTOR"),
        ("Industrial Ethernet PHY Board", "ELECTRONICS"),
        ("CNC Machined Housing Frame", "MECHANICAL"),
        ("Sealed Waterproof Connector Set", "MECHANICAL"),
        ("Active Cooling Fan Unit", "MECHANICAL"),
        ("Signal Conditioning Amplifier", "ELECTRONICS"),
        ("High-Speed ADC Converter IC", "SEMICONDUCTOR"),
        ("Power Busbar Sub-Assembly", "ENERGY_MODULE"),
    ]
    t1_specs = [
        ("Servo Drive Control Module", "ASSEMBLY"),
        ("Grid-Tie Inverter Power Stage", "ENERGY_MODULE"),
        ("Robotic Joint Actuator Unit", "MECHANICAL"),
        ("LiDAR Perception Sensor Pod", "ELECTRONICS"),
        ("Medical Imaging Detector Array", "ELECTRONICS"),
        ("Industrial Safety PLC Rack", "ASSEMBLY"),
        ("High-Density Battery Pack Module", "ENERGY_MODULE"),
        ("Autonomous Navigation Compute Box", "SEMICONDUCTOR"),
        ("Precision Motion Controller Unit", "ASSEMBLY"),
        ("Smart Transformer Monitoring Unit", "ELECTRONICS"),
        ("Multi-Axis Force Torque Assembly", "MECHANICAL"),
        ("Diagnostic Display Console Module", "ASSEMBLY"),
        ("Integrated Power Distribution Box", "ENERGY_MODULE"),
        ("Redundant Comms Gateway Module", "ELECTRONICS"),
    ]

    rows: list[dict[str, Any]] = []
    cid = 1
    for tier, specs, cost_range, lt_range in [
        (3, t3_specs, (4.0, 120.0), (10, 45)),
        (2, t2_specs, (25.0, 480.0), (18, 70)),
        (1, t1_specs, (280.0, 3200.0), (25, 105)),
    ]:
        for name, category in specs:
            crit = rng.choices(
                ["LOW", "MEDIUM", "HIGH", "CRITICAL"],
                weights=[0.18, 0.34, 0.30, 0.18] if tier == 3 else [0.10, 0.28, 0.38, 0.24],
                k=1,
            )[0]
            subst = rng.uniform(0.15, 0.55) if crit == "CRITICAL" else (
                rng.uniform(0.30, 0.72) if crit == "HIGH" else rng.uniform(0.48, 0.92)
            )
            specialized = (crit in ("CRITICAL", "HIGH")) and (rng.random() < (0.72 if tier <= 2 else 0.45))
            rows.append({
                "component_id": f"CMP-{cid:03d}",
                "component_name": f"{name} [SYN]",
                "component_tier": tier,
                "category": category,
                "unit_cost_usd": round(rng.uniform(*cost_range), 2),
                "criticality_level": crit,
                "substitutability_score": round(subst, 3),
                "standard_lead_time_days": rng.randint(*lt_range),
                "requires_specialized_tooling": specialized,
                "data_origin": DATA_ORIGIN,
                "is_synthetic": IS_SYNTHETIC,
            })
            cid += 1
    return rows


def generate_suppliers(rng: random.Random, locations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Create 120 synthetic suppliers (Tier 3=45, Tier 2=45, Tier 1=30)."""
    prefixes = [
        "ApexCore", "VeloTech", "NordForge", "StrataLink", "Kinetix", "Helios",
        "Meridian", "Vertex", "QuantumEdge", "IronWorks", "PulseGrid", "CoreFab",
        "TerraSynth", "VectorLine", "Synapti", "OmniPart", "Aegis", "Cobalt",
        "Nimbus", "Solstice", "Orion", "PrimeAxis", "Titan", "NovaChem",
    ]
    suffixes = [
        "Materials", "Components", "Systems", "Micro", "Dynamics",
        "Precision", "Industrial", "Assemblies", "Foundry", "Solutions",
    ]
    loc_weights = [
        1.8 if loc["region_code"] in ("EAST_ASIA", "SE_ASIA") else
        1.2 if loc["region_code"] in ("EUROPE", "NORTH_AMERICA") else 0.85
        for loc in locations
    ]
    rows: list[dict[str, Any]] = []
    sid = 1
    tier_plan = [(3, 45), (2, 45), (1, 30)]
    for tier, count in tier_plan:
        for i in range(count):
            loc = rng.choices(locations, weights=loc_weights, k=1)[0]
            if tier == 3:
                spec = rng.choices(SPECIALTY_CATEGORIES, weights=[0.34, 0.22, 0.16, 0.14, 0.12, 0.02], k=1)[0]
            elif tier == 2:
                spec = rng.choices(SPECIALTY_CATEGORIES, weights=[0.04, 0.24, 0.28, 0.24, 0.16, 0.04], k=1)[0]
            else:
                spec = rng.choices(SPECIALTY_CATEGORIES, weights=[0.0, 0.12, 0.26, 0.16, 0.22, 0.24], k=1)[0]
            size = rng.choices(COMPANY_SIZE_BANDS, weights=[0.32, 0.44, 0.24], k=1)[0]
            cap_base = {"SMALL": (1800, 7500), "MEDIUM": (8000, 28000), "LARGE": (30000, 95000)}[size]
            rev_base = {"SMALL": (12.0, 65.0), "MEDIUM": (70.0, 320.0), "LARGE": (350.0, 1850.0)}[size]
            tier_mult = {3: 1.35, 2: 1.0, 1: 0.72}[tier]
            name = f"{prefixes[(sid - 1) % len(prefixes)]} {suffixes[(sid * 3 + i) % len(suffixes)]} T{tier}-{sid:03d} [SYN]"
            rows.append({
                "supplier_id": f"SUP-{sid:03d}",
                "supplier_name": name,
                "tier": tier,
                "primary_location_id": loc["location_id"],
                "specialty_category": spec,
                "company_size_band": size,
                "years_operating": rng.randint(2, 42),
                "max_monthly_capacity_units": max(500, int(rng.randint(*cap_base) * tier_mult)),
                "annual_revenue_band_usd_m": round(rng.uniform(*rev_base), 2),
                "certifications_count": rng.randint(1 if size != "SMALL" else 0, 5),
                "is_critical_tier": rng.random() < (0.28 if tier == 1 else 0.20),
                "data_origin": DATA_ORIGIN,
                "is_synthetic": IS_SYNTHETIC,
            })
            sid += 1
    return rows


def generate_manufacturers(rng: random.Random, locations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Create 12 synthetic final assembly manufacturing plants."""
    preferred = [
        loc for loc in locations
        if loc["region_code"] in ("NORTH_AMERICA", "EUROPE", "EAST_ASIA", "SE_ASIA", "LATAM")
    ]
    chosen = rng.sample(preferred, 12)
    rows: list[dict[str, Any]] = []
    for idx, loc in enumerate(chosen, start=1):
        ftype = FACILITY_TYPES[(idx - 1) % len(FACILITY_TYPES)]
        rows.append({
            "manufacturer_id": f"MFG-{idx:03d}",
            "manufacturer_name": f"SynthBuild Plant {idx:02d} ({loc['region_code']}) [SYN]",
            "location_id": loc["location_id"],
            "facility_type": ftype,
            "max_monthly_output_units": rng.randint(1200, 9500),
            "baseline_utilization_pct": round(rng.uniform(62.0, 91.0), 2),
            "safety_stock_days": round(rng.uniform(10.0, 42.0), 1),
            "data_origin": DATA_ORIGIN,
            "is_synthetic": IS_SYNTHETIC,
        })
    return rows


def generate_products(rng: random.Random) -> list[dict[str, Any]]:
    """Create 10 synthetic finished products."""
    specs = [
        ("Atlas-R6 Industrial Robotic Arm", "ROBOTICS", 42500.0, 260, 0.94),
        ("FlexBot-C2 Collaborative Manipulator", "ROBOTICS", 21800.0, 540, 0.82),
        ("GridPulse-500 Solar Inverter", "ENERGY_GRID", 14600.0, 820, 0.89),
        ("VaultCore-M1 Microgrid Storage Rack", "ENERGY_GRID", 68000.0, 145, 0.96),
        ("ClearScan-DX Imaging Console", "DIAGNOSTICS", 89000.0, 95, 0.98),
        ("BioMetric-P4 Portable Diagnostic Unit", "DIAGNOSTICS", 17400.0, 430, 0.84),
        ("Vektor-L8 Autonomous Sensor Pod", "AUTONOMOUS_SENSING", 9200.0, 1180, 0.86),
        ("Horizon-S3 Perimeter LiDAR Kit", "AUTONOMOUS_SENSING", 12900.0, 690, 0.77),
        ("Nexus-PLC9 Safety Controller Rack", "INDUSTRIAL_CONTROL", 7400.0, 1340, 0.79),
        ("TorqueMax-D7 Servo Drive Cabinet", "INDUSTRIAL_CONTROL", 11200.0, 760, 0.74),
    ]
    rows: list[dict[str, Any]] = []
    for idx, (name, line, price, demand, weight) in enumerate(specs, start=1):
        rows.append({
            "product_id": f"PRD-{idx:03d}",
            "product_name": f"{name} [SYN]",
            "product_line": line,
            "unit_price_usd": round(price * rng.uniform(0.95, 1.05), 2),
            "monthly_demand_units": max(50, int(demand * rng.uniform(0.92, 1.08))),
            "revenue_criticality_weight": round(_clamp(weight + rng.uniform(-0.04, 0.04), 0.1, 1.0), 3),
            "data_origin": DATA_ORIGIN,
            "is_synthetic": IS_SYNTHETIC,
        })
    return rows


def _pick_transport_mode(loc_u: dict[str, Any], loc_v: dict[str, Any], rng: random.Random) -> str:
    if loc_u["region_code"] == loc_v["region_code"]:
        return rng.choices(["TRUCK", "RAIL", "MULTIMODAL", "AIR"], weights=[0.52, 0.24, 0.16, 0.08], k=1)[0]
    return rng.choices(["SEA", "MULTIMODAL", "AIR", "RAIL"], weights=[0.48, 0.26, 0.18, 0.08], k=1)[0]


def generate_supply_dependencies(
    rng: random.Random,
    locations: list[dict[str, Any]],
    suppliers: list[dict[str, Any]],
    manufacturers: list[dict[str, Any]],
    components: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Build strictly acyclic multi-tier directed supply edges (~320 rows).

    Guarantees:
    - Strictly Tier 3 -> Tier 2 -> Tier 1 -> Manufacturer
    - Zero duplicate (upstream, downstream, component) edges
    - ~25-30% single-source edges (is_single_source == (volume_share_pct == 100.0))
    - Demand shares sum to exactly 100.0 per (downstream_entity, component_id)
    - Every supplier has >= 1 outgoing edge; every T2/T1 supplier & MFG has incoming edges
    """
    loc_map = {l["location_id"]: l for l in locations}
    sup_by_tier: dict[int, list[dict[str, Any]]] = {1: [], 2: [], 3: []}
    for s in suppliers:
        sup_by_tier[s["tier"]].append(s)

    cmp_by_tier: dict[int, list[dict[str, Any]]] = {1: [], 2: [], 3: []}
    for c in components:
        cmp_by_tier[c["component_tier"]].append(c)

    # Pre-assign primary component specialties for each upstream supplier so multi-component
    # relationships happen naturally and realistically.
    sup_components: dict[str, list[dict[str, Any]]] = {}
    for tier in (3, 2, 1):
        pool = cmp_by_tier[tier]
        for s in sup_by_tier[tier]:
            same_cat = [c for c in pool if c["category"] == s["specialty_category"]]
            candidates = same_cat if len(same_cat) >= 2 else pool
            k = rng.randint(1, min(3, len(candidates)))
            sup_components[s["supplier_id"]] = rng.sample(candidates, k)

    # Build buyer -> list of required components plan per tier transition
    rows: list[dict[str, Any]] = []
    seen_edges: set[tuple[str, str, str]] = set()
    used_upstream: set[str] = set()
    dep_id = 1

    def add_group_edges(
        downstream_type: str,
        downstream_id: str,
        downstream_loc: dict[str, Any],
        comp: dict[str, Any],
        upstream_pool: list[dict[str, Any]],
        tier_transition: str,
        single_source_prob: float,
    ) -> None:
        nonlocal dep_id
        # Prefer upstream suppliers that already produce this component
        specialized = [u for u in upstream_pool if comp in sup_components[u["supplier_id"]]]
        # Fallback if pool too small
        if not specialized:
            specialized = upstream_pool

        is_single = rng.random() < single_source_prob or len(specialized) == 1
        n_sources = 1 if is_single else rng.choices([2, 3], weights=[0.74, 0.26], k=1)[0]
        n_sources = min(n_sources, len(specialized))

        chosen_up = rng.sample(specialized, n_sources)
        # Filter duplicates against seen_edges
        chosen_up = [u for u in chosen_up if (u["supplier_id"], downstream_id, comp["component_id"]) not in seen_edges]
        if not chosen_up:
            return

        if len(chosen_up) == 1:
            shares = [100.0]
            single_flag = True
        elif len(chosen_up) == 2:
            s1 = round(rng.uniform(52.0, 78.0), 1)
            shares = [s1, round(100.0 - s1, 1)]
            single_flag = False
        else:
            s1 = round(rng.uniform(42.0, 58.0), 1)
            s2 = round(rng.uniform(22.0, 34.0), 1)
            s3 = round(100.0 - s1 - s2, 1)
            shares = [s1, s2, s3]
            single_flag = False

        for u, share in zip(chosen_up, shares):
            u_loc = loc_map[u["primary_location_id"]]
            mode = _pick_transport_mode(u_loc, downstream_loc, rng)
            mode_mult = {"AIR": 0.65, "TRUCK": 0.85, "RAIL": 1.0, "MULTIMODAL": 1.15, "SEA": 1.25}[mode]
            lt = int(_clamp(round(comp["standard_lead_time_days"] * mode_mult * rng.uniform(0.85, 1.22)), 3, 140))
            spend = round(comp["unit_cost_usd"] * rng.uniform(180.0, 1600.0) * (share / 100.0) / 1000.0, 2)
            spend = max(12.5, spend)
            edge_key = (u["supplier_id"], downstream_id, comp["component_id"])
            seen_edges.add(edge_key)
            used_upstream.add(u["supplier_id"])

            rows.append({
                "dependency_id": f"DEP-{dep_id:04d}",
                "upstream_supplier_id": u["supplier_id"],
                "downstream_entity_type": downstream_type,
                "downstream_supplier_id": downstream_id if downstream_type == "SUPPLIER" else "",
                "downstream_manufacturer_id": downstream_id if downstream_type == "MANUFACTURER" else "",
                "component_id": comp["component_id"],
                "edge_tier_transition": tier_transition,
                "volume_share_pct": share,
                "contracted_lead_time_days": lt,
                "transport_mode": mode,
                "corridor_group": u_loc["trade_corridor_group"],
                "is_single_source": single_flag,
                "annual_spend_usd_k": spend,
                "data_origin": DATA_ORIGIN,
                "is_synthetic": IS_SYNTHETIC,
            })
            dep_id += 1

    # T3 -> T2: 45 buyers × 1-2 Tier 3 components (~125 edges target)
    for buyer in sup_by_tier[2]:
        n_comps = 2 if rng.random() < 0.72 else 1
        buyer_comps = rng.sample(cmp_by_tier[3], n_comps)
        b_loc = loc_map[buyer["primary_location_id"]]
        for comp in buyer_comps:
            add_group_edges("SUPPLIER", buyer["supplier_id"], b_loc, comp, sup_by_tier[3], "T3_TO_T2", 0.45)

    # T2 -> T1: 30 buyers × 2-3 Tier 2 components (~120 edges target)
    for buyer in sup_by_tier[1]:
        n_comps = 3 if rng.random() < 0.55 else 2
        buyer_comps = rng.sample(cmp_by_tier[2], n_comps)
        b_loc = loc_map[buyer["primary_location_id"]]
        for comp in buyer_comps:
            add_group_edges("SUPPLIER", buyer["supplier_id"], b_loc, comp, sup_by_tier[2], "T2_TO_T1", 0.42)

    # T1 -> MFG: 12 manufacturers × 3-4 Tier 1 components (~75 edges target)
    for mfg in manufacturers:
        n_comps = rng.randint(3, 4)
        mfg_comps = rng.sample(cmp_by_tier[1], n_comps)
        m_loc = loc_map[mfg["location_id"]]
        for comp in mfg_comps:
            add_group_edges("MANUFACTURER", mfg["manufacturer_id"], m_loc, comp, sup_by_tier[1], "T1_TO_MFG", 0.42)

    # Guarantee zero isolated upstream suppliers (attach any unused supplier to a valid downstream buyer)
    tier_to_target = {
        3: (sup_by_tier[2], "SUPPLIER", "T3_TO_T2"),
        2: (sup_by_tier[1], "SUPPLIER", "T2_TO_T1"),
        1: (manufacturers, "MANUFACTURER", "T1_TO_MFG"),
    }
    for tier in (3, 2, 1):
        targets, d_type, trans = tier_to_target[tier]
        for u in sup_by_tier[tier]:
            if u["supplier_id"] in used_upstream:
                continue
            comp = sup_components[u["supplier_id"]][0]
            # Pick a downstream target that doesn't already buy this component so share = 100.0 cleanly
            existing_buyers_for_comp = {
                (r["downstream_supplier_id"] if d_type == "SUPPLIER" else r["downstream_manufacturer_id"])
                for r in rows
                if r["component_id"] == comp["component_id"] and r["downstream_entity_type"] == d_type
            }
            id_key = "supplier_id" if d_type == "SUPPLIER" else "manufacturer_id"
            candidates = [t for t in targets if t[id_key] not in existing_buyers_for_comp]
            if not candidates:
                candidates = targets
            target = rng.choice(candidates)
            d_id = target[id_key]
            loc_key = "primary_location_id" if d_type == "SUPPLIER" else "location_id"
            d_loc = loc_map[target[loc_key]]
            u_loc = loc_map[u["primary_location_id"]]
            edge_key = (u["supplier_id"], d_id, comp["component_id"])
            if edge_key in seen_edges:
                continue
            mode = _pick_transport_mode(u_loc, d_loc, rng)
            rows.append({
                "dependency_id": f"DEP-{dep_id:04d}",
                "upstream_supplier_id": u["supplier_id"],
                "downstream_entity_type": d_type,
                "downstream_supplier_id": d_id if d_type == "SUPPLIER" else "",
                "downstream_manufacturer_id": d_id if d_type == "MANUFACTURER" else "",
                "component_id": comp["component_id"],
                "edge_tier_transition": trans,
                "volume_share_pct": 100.0,
                "contracted_lead_time_days": int(_clamp(comp["standard_lead_time_days"] * rng.uniform(0.9, 1.15), 3, 140)),
                "transport_mode": mode,
                "corridor_group": u_loc["trade_corridor_group"],
                "is_single_source": True,
                "annual_spend_usd_k": round(max(15.0, comp["unit_cost_usd"] * rng.uniform(220, 900) / 1000.0), 2),
                "data_origin": DATA_ORIGIN,
                "is_synthetic": IS_SYNTHETIC,
            })
            seen_edges.add(edge_key)
            used_upstream.add(u["supplier_id"])
            dep_id += 1

    # Re-normalize shares & is_single_source strictly per (downstream_entity_id, component_id)
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        d_id = r["downstream_supplier_id"] if r["downstream_entity_type"] == "SUPPLIER" else r["downstream_manufacturer_id"]
        groups[(d_id, r["component_id"])].append(r)

    for grp in groups.values():
        if len(grp) == 1:
            grp[0]["volume_share_pct"] = 100.0
            grp[0]["is_single_source"] = True
        else:
            raw_shares = [g["volume_share_pct"] for g in grp]
            total = sum(raw_shares)
            rounded = [round(s / total * 100.0, 1) for s in raw_shares]
            diff = round(100.0 - sum(rounded), 1)
            rounded[-1] = round(rounded[-1] + diff, 1)
            for g, sh in zip(grp, rounded):
                g["volume_share_pct"] = sh
                g["is_single_source"] = False

    return rows


def generate_product_bom(
    rng: random.Random,
    manufacturers: list[dict[str, Any]],
    products: list[dict[str, Any]],
    supply_dependencies: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Connect Tier 1 components received by each manufacturer to finished products (~55 rows)."""
    mfg_comps: dict[str, list[str]] = defaultdict(list)
    for dep in supply_dependencies:
        if dep["downstream_entity_type"] == "MANUFACTURER":
            cid = dep["component_id"]
            mid = dep["downstream_manufacturer_id"]
            if cid not in mfg_comps[mid]:
                mfg_comps[mid].append(cid)

    rows: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    bid = 1
    prod_ids = [p["product_id"] for p in products]

    # Ensure every product is built by at least 1 manufacturer
    mfg_products: dict[str, list[str]] = defaultdict(list)
    for idx, pid in enumerate(prod_ids):
        mfg_products[manufacturers[idx % len(manufacturers)]["manufacturer_id"]].append(pid)

    # Ensure remaining manufacturers also produce 1-2 products
    for m in manufacturers:
        mid = m["manufacturer_id"]
        if not mfg_products[mid]:
            mfg_products[mid].append(rng.choice(prod_ids))
        elif rng.random() < 0.35:
            extra = rng.choice([p for p in prod_ids if p not in mfg_products[mid]])
            mfg_products[mid].append(extra)

    for m in manufacturers:
        mid = m["manufacturer_id"]
        incoming = mfg_comps[mid]
        if not incoming:
            continue
        for pid in mfg_products[mid]:
            k = min(len(incoming), rng.randint(2, 4))
            for cid in rng.sample(incoming, k):
                key = (mid, cid, pid)
                if key in seen:
                    continue
                seen.add(key)
                rows.append({
                    "bom_id": f"BOM-{bid:03d}",
                    "manufacturer_id": mid,
                    "component_id": cid,
                    "product_id": pid,
                    "units_per_product": rng.randint(1, 6),
                    "is_mandatory": rng.random() < 0.80,
                    "data_origin": DATA_ORIGIN,
                    "is_synthetic": IS_SYNTHETIC,
                })
                bid += 1
    return rows


def generate_alternative_suppliers(
    rng: random.Random,
    locations: list[dict[str, Any]],
    suppliers: list[dict[str, Any]],
    components: list[dict[str, Any]],
    supply_dependencies: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Create ~180 candidate alternative supplier records prioritizing single-source & critical edges."""
    loc_map = {l["location_id"]: l for l in locations}
    sup_map = {s["supplier_id"]: s for s in suppliers}
    cmp_map = {c["component_id"]: c for c in components}
    sup_by_tier: dict[int, list[dict[str, Any]]] = {1: [], 2: [], 3: []}
    for s in suppliers:
        sup_by_tier[s["tier"]].append(s)

    # Unique (primary_supplier_id, component_id) pairs ordered with single-source & critical first
    pair_priority: dict[tuple[str, str], tuple[int, int]] = {}
    for dep in supply_dependencies:
        pair = (dep["upstream_supplier_id"], dep["component_id"])
        crit = 1 if cmp_map[dep["component_id"]]["criticality_level"] in ("CRITICAL", "HIGH") else 0
        single = 1 if dep["is_single_source"] else 0
        prev = pair_priority.get(pair, (0, 0))
        pair_priority[pair] = (max(prev[0], single), max(prev[1], crit))

    ordered_pairs = sorted(
        pair_priority.keys(),
        key=lambda p: (pair_priority[p][0], pair_priority[p][1], rng.random()),
        reverse=True,
    )

    rows: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    aid = 1
    target_total = 180

    for primary_id, comp_id in ordered_pairs:
        if len(rows) >= target_total:
            break
        primary = sup_map[primary_id]
        comp = cmp_map[comp_id]
        p_loc = loc_map[primary["primary_location_id"]]
        pool = [s for s in sup_by_tier[primary["tier"]] if s["supplier_id"] != primary_id]
        same_spec = [s for s in pool if s["specialty_category"] == comp["category"]]
        candidates_pool = same_spec if len(same_spec) >= 3 else pool

        n_alts = 2 if (pair_priority[(primary_id, comp_id)][0] == 1 and rng.random() < 0.55) else 1
        chosen = rng.sample(candidates_pool, min(n_alts, len(candidates_pool)))

        for cand in chosen:
            if len(rows) >= target_total:
                break
            key = (primary_id, cand["supplier_id"], comp_id)
            if key in seen:
                continue
            seen.add(key)

            c_loc = loc_map[cand["primary_location_id"]]
            same_region = (c_loc["region_code"] == p_loc["region_code"])
            dist = _haversine_km(p_loc["latitude"], p_loc["longitude"], c_loc["latitude"], c_loc["longitude"])
            qual = rng.choices(QUALIFICATION_STATUSES, weights=[0.42, 0.36, 0.22], k=1)[0]
            compat = {
                "PRE_QUALIFIED": rng.uniform(0.76, 0.99),
                "IN_REVIEW": rng.uniform(0.58, 0.86),
                "UNQUALIFIED": rng.uniform(0.32, 0.70),
            }[qual]
            sw_lt = {
                "PRE_QUALIFIED": rng.randint(7, 35),
                "IN_REVIEW": rng.randint(30, 85),
                "UNQUALIFIED": rng.randint(75, 175),
            }[qual]
            sw_cost = {
                "PRE_QUALIFIED": rng.uniform(12.0, 95.0),
                "IN_REVIEW": rng.uniform(45.0, 220.0),
                "UNQUALIFIED": rng.uniform(140.0, 520.0),
            }[qual]

            spare_pct = round(rng.uniform(8.0, 58.0), 2)
            max_avail = int(cand["max_monthly_capacity_units"] * spare_pct / 100.0)
            # Realistic trade-off: diversified region tends to be slightly pricier
            cost_delta = rng.uniform(-6.0, 22.0) if same_region else rng.uniform(4.0, 38.0)
            est_lt = int(_clamp(comp["standard_lead_time_days"] * rng.uniform(0.85, 1.35), 3, 150))
            exp_lt = int(_clamp(est_lt * rng.uniform(0.35, 0.72), 2, min(90, est_lt)))

            rows.append({
                "alt_id": f"ALT-{aid:04d}",
                "primary_supplier_id": primary_id,
                "candidate_supplier_id": cand["supplier_id"],
                "component_id": comp_id,
                "technical_compatibility_score": round(compat, 3),
                "qualification_status": qual,
                "switching_lead_time_days": sw_lt,
                "switching_cost_usd_k": round(sw_cost, 2),
                "spare_capacity_pct": spare_pct,
                "max_available_monthly_units": max_avail,
                "unit_cost_delta_pct": round(_clamp(cost_delta, -25.0, 60.0), 2),
                "candidate_location_id": cand["primary_location_id"],
                "same_region_as_primary": same_region,
                "distance_from_primary_km": round(dist, 1),
                "estimated_lead_time_days": est_lt,
                "expedited_lead_time_days": exp_lt,
                "historical_reliability_pct": round(rng.uniform(76.0, 99.4), 2),
                "data_origin": DATA_ORIGIN,
                "is_synthetic": IS_SYNTHETIC,
            })
            aid += 1

    return rows
