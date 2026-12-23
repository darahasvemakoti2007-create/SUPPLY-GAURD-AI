"""Automated validation suite covering all 14 mandatory schema & integrity checks.

Works with pure Python stdlib; if NetworkX is installed in the environment, it also
cross-checks using a real nx.MultiDiGraph().
"""

from __future__ import annotations

import csv
import hashlib
import math
from collections import defaultdict, deque
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from config import (
    APPROX_RANGES,
    COMPANY_SIZE_BANDS,
    CRITICALITY_LEVELS,
    DOWNSTREAM_ENTITY_TYPES,
    EDGE_TIER_TRANSITIONS,
    EXPECTED_COUNTS,
    FACILITY_TYPES,
    FORBIDDEN_LEAKAGE_FIELDS,
    INFERENCE_PERIOD,
    METADATA_EXCLUDED_FIELDS,
    ML_CATEGORICAL_FEATURES,
    ML_NUMERIC_FEATURES,
    PRODUCT_LINES,
    QUALIFICATION_STATUSES,
    QUARTERS,
    QUARTER_BY_ID,
    RECOVERY_SHAPES,
    REGION_CODES,
    RISK_LABEL_TIERS,
    SCENARIO_TYPES,
    SCOPE_TYPES,
    SPECIALTY_CATEGORIES,
    TABLE_COLUMNS,
    TEST_FEATURE_PERIODS,
    TRADE_CORRIDOR_GROUPS,
    TRAIN_FEATURE_PERIODS,
    TRANSPORT_MODES,
    VAL_FEATURE_PERIODS,
)


def _to_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() == "true"


def _roc_auc_binary(scores: list[float], labels: list[int]) -> float:
    """Exact rank-based ROC-AUC (Mann-Whitney U) with tie handling."""
    pairs = sorted(zip(scores, labels), key=lambda x: x[0])
    n_pos = sum(labels)
    n_neg = len(labels) - n_pos
    if n_pos == 0 or n_neg == 0:
        return 0.5
    rank_sum_pos = 0.0
    i = 0
    n = len(pairs)
    while i < n:
        j = i + 1
        while j < n and pairs[j][0] == pairs[i][0]:
            j += 1
        avg_rank = 0.5 * (i + 1 + j)
        for k in range(i, j):
            if pairs[k][1] == 1:
                rank_sum_pos += avg_rank
        i = j
    auc = (rank_sum_pos - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg)
    return max(auc, 1.0 - auc)


def _load_csv_tables(data_dir: Path) -> dict[str, list[dict[str, str]]]:
    tables: dict[str, list[dict[str, str]]] = {}
    for name, expected_cols in TABLE_COLUMNS.items():
        path = data_dir / f"{name}.csv"
        if not path.exists():
            raise FileNotFoundError(f"Missing required CSV: {path}")
        with path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            if tuple(reader.fieldnames or ()) != expected_cols:
                raise ValueError(f"Column mismatch in {name}.csv: got {reader.fieldnames}, expected {expected_cols}")
            tables[name] = list(reader)
    return tables


def _hash_directory_csvs(data_dir: Path) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for name in sorted(TABLE_COLUMNS.keys()):
        p = data_dir / f"{name}.csv"
        hashes[name] = hashlib.sha256(p.read_bytes()).hexdigest()
    return hashes


def run_all_validations(
    data_dir: Path,
    repro_compare_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Run all 14 validation checks and return structured PASS/FAIL results."""
    results: list[dict[str, Any]] = []

    def record(check_id: int, name: str, passed: bool, detail: str) -> None:
        results.append({
            "id": check_id,
            "name": name,
            "status": "PASS" if passed else "FAIL",
            "detail": detail,
        })

    tables = _load_csv_tables(data_dir)
    locs = tables["locations"]
    sups = tables["suppliers"]
    mfgs = tables["manufacturers"]
    cmps = tables["components"]
    prds = tables["products"]
    deps = tables["supply_dependencies"]
    boms = tables["product_bom"]
    alts = tables["alternative_suppliers"]
    hist = tables["risk_indicators_history"]
    evs = tables["disruption_events"]
    lbls = tables["supplier_risk_labels"]

    # 1. Expected row counts
    count_issues: list[str] = []
    for tname, exact in EXPECTED_COUNTS.items():
        got = len(tables[tname])
        if got != exact:
            count_issues.append(f"{tname}={got} (expected {exact})")
    for tname, (lo, hi) in APPROX_RANGES.items():
        got = len(tables[tname])
        if not (lo <= got <= hi):
            count_issues.append(f"{tname}={got} (expected {lo}..{hi})")
    # Tier split check
    tier_counts = {1: 0, 2: 0, 3: 0}
    for s in sups:
        tier_counts[int(s["tier"])] += 1
    if tier_counts != {1: 30, 2: 45, 3: 45}:
        count_issues.append(f"supplier tiers={tier_counts} (expected {{1:30, 2:45, 3:45}})")
    record(1, "Expected row counts (all 11 entities)", not count_issues,
           "All exact & target ranges satisfied" if not count_issues else "; ".join(count_issues))

    # 2. Primary key uniqueness + composite unique constraints
    pk_map = {
        "locations": "location_id",
        "suppliers": "supplier_id",
        "manufacturers": "manufacturer_id",
        "components": "component_id",
        "products": "product_id",
        "supply_dependencies": "dependency_id",
        "product_bom": "bom_id",
        "alternative_suppliers": "alt_id",
        "risk_indicators_history": "record_id",
        "disruption_events": "event_id",
        "supplier_risk_labels": "label_id",
    }
    pk_issues: list[str] = []
    for tname, pk in pk_map.items():
        vals = [r[pk] for r in tables[tname]]
        if len(vals) != len(set(vals)):
            pk_issues.append(f"Duplicate PK in {tname}.{pk}")
    # Composite unique constraints
    dep_comp = [
        (r["upstream_supplier_id"], r["downstream_supplier_id"] or r["downstream_manufacturer_id"], r["component_id"])
        for r in deps
    ]
    if len(dep_comp) != len(set(dep_comp)):
        pk_issues.append("Duplicate composite key in supply_dependencies")
    bom_comp = [(r["manufacturer_id"], r["component_id"], r["product_id"]) for r in boms]
    if len(bom_comp) != len(set(bom_comp)):
        pk_issues.append("Duplicate composite key in product_bom")
    alt_comp = [(r["primary_supplier_id"], r["candidate_supplier_id"], r["component_id"]) for r in alts]
    if len(alt_comp) != len(set(alt_comp)):
        pk_issues.append("Duplicate composite key in alternative_suppliers")
    record(2, "Primary & composite key uniqueness", not pk_issues,
           "All PKs and composite keys unique" if not pk_issues else "; ".join(pk_issues))

    # 3. Foreign key integrity + cross-table consistency
    loc_ids = {r["location_id"] for r in locs}
    sup_map = {r["supplier_id"]: r for r in sups}
    loc_map = {r["location_id"]: r for r in locs}
    mfg_ids = {r["manufacturer_id"] for r in mfgs}
    cmp_map = {r["component_id"]: r for r in cmps}
    prd_ids = {r["product_id"] for r in prds}
    fk_issues: list[str] = []

    for s in sups:
        if s["primary_location_id"] not in loc_ids:
            fk_issues.append(f"suppliers {s['supplier_id']} bad location_id")
    for m in mfgs:
        if m["location_id"] not in loc_ids:
            fk_issues.append(f"manufacturers {m['manufacturer_id']} bad location_id")

    mfg_incoming_comp: set[tuple[str, str]] = set()
    sup_comp_pairs: set[tuple[str, str]] = set()
    for d in deps:
        if d["upstream_supplier_id"] not in sup_map or d["component_id"] not in cmp_map:
            fk_issues.append(f"supply_dependencies {d['dependency_id']} bad upstream/component FK")
        sup_comp_pairs.add((d["upstream_supplier_id"], d["component_id"]))
        dtype = d["downstream_entity_type"]
        ds, dm = d["downstream_supplier_id"], d["downstream_manufacturer_id"]
        if dtype == "SUPPLIER" and (not ds or dm or ds not in sup_map):
            fk_issues.append(f"supply_dependencies {d['dependency_id']} bad downstream supplier exclusivity/FK")
        elif dtype == "MANUFACTURER" and (not dm or ds or dm not in mfg_ids):
            fk_issues.append(f"supply_dependencies {d['dependency_id']} bad downstream mfg exclusivity/FK")
        if dtype == "MANUFACTURER":
            mfg_incoming_comp.add((dm, d["component_id"]))

    for b in boms:
        if b["manufacturer_id"] not in mfg_ids or b["component_id"] not in cmp_map or b["product_id"] not in prd_ids:
            fk_issues.append(f"product_bom {b['bom_id']} bad FK")
        elif (b["manufacturer_id"], b["component_id"]) not in mfg_incoming_comp:
            fk_issues.append(f"product_bom {b['bom_id']} broken T1->MFG->PRD path")
        elif int(cmp_map[b["component_id"]]["component_tier"]) != 1:
            fk_issues.append(f"product_bom {b['bom_id']} non-Tier-1 component")

    for a in alts:
        if a["primary_supplier_id"] not in sup_map or a["candidate_supplier_id"] not in sup_map:
            fk_issues.append(f"alternative_suppliers {a['alt_id']} bad supplier FK")
        elif a["primary_supplier_id"] == a["candidate_supplier_id"]:
            fk_issues.append(f"alternative_suppliers {a['alt_id']} self-backup")
        elif sup_map[a["primary_supplier_id"]]["tier"] != sup_map[a["candidate_supplier_id"]]["tier"]:
            fk_issues.append(f"alternative_suppliers {a['alt_id']} mismatched tier")
        if (a["primary_supplier_id"], a["component_id"]) not in sup_comp_pairs:
            fk_issues.append(f"alternative_suppliers {a['alt_id']} missing incumbent pair in supply_dependencies")
        cand_loc = sup_map[a["candidate_supplier_id"]]["primary_location_id"]
        if a["candidate_location_id"] != cand_loc:
            fk_issues.append(f"alternative_suppliers {a['alt_id']} location mismatch")
        prim_reg = loc_map[sup_map[a["primary_supplier_id"]]["primary_location_id"]]["region_code"]
        cand_reg = loc_map[cand_loc]["region_code"]
        if _to_bool(a["same_region_as_primary"]) != (prim_reg == cand_reg):
            fk_issues.append(f"alternative_suppliers {a['alt_id']} same_region mismatch")

    for h in hist:
        if h["supplier_id"] not in sup_map:
            fk_issues.append(f"risk_indicators_history {h['record_id']} bad supplier_id")
    for l in lbls:
        if l["supplier_id"] not in sup_map:
            fk_issues.append(f"supplier_risk_labels {l['label_id']} bad supplier_id")
    for e in evs:
        st = e["scope_type"]
        filled = [
            k for k in ("affected_supplier_id", "affected_location_id", "affected_corridor_group", "affected_component_id")
            if e[k] != ""
        ]
        if len(filled) != 1:
            fk_issues.append(f"disruption_events {e['event_id']} scope exclusivity violated ({filled})")
        elif st == "NODE" and e["affected_supplier_id"] not in sup_map:
            fk_issues.append(f"disruption_events {e['event_id']} bad supplier FK")
        elif st == "LOCATION" and e["affected_location_id"] not in loc_ids:
            fk_issues.append(f"disruption_events {e['event_id']} bad location FK")
        elif st == "CORRIDOR" and e["affected_corridor_group"] not in TRADE_CORRIDOR_GROUPS:
            fk_issues.append(f"disruption_events {e['event_id']} bad corridor vocab")
        elif st == "COMPONENT" and e["affected_component_id"] not in cmp_map:
            fk_issues.append(f"disruption_events {e['event_id']} bad component FK")

    record(3, "Foreign key & cross-table integrity", not fk_issues,
           "All FKs, scope exclusivity, BOM paths & alt consistency valid" if not fk_issues else f"{len(fk_issues)} issues: {fk_issues[0]}")

    # 4. No invalid nulls + synthetic provenance check
    null_issues: list[str] = []
    allowed_empty = {
        "supply_dependencies": {"downstream_supplier_id", "downstream_manufacturer_id"},
        "disruption_events": {"affected_supplier_id", "affected_location_id", "affected_corridor_group", "affected_component_id"},
    }
    for tname, rows in tables.items():
        opt = allowed_empty.get(tname, set())
        for r in rows:
            if r["data_origin"] != "synthetic" or not _to_bool(r["is_synthetic"]):
                null_issues.append(f"{tname} missing synthetic provenance")
                break
            for k, v in r.items():
                if k in opt:
                    continue
                if v is None or v == "" or str(v).lower() in ("nan", "inf", "-inf", "none"):
                    null_issues.append(f"{tname}.{k} invalid null/nan")
                    break
    record(4, "No invalid nulls & 100% synthetic provenance", not null_issues,
           "Zero invalid nulls; all rows tagged synthetic" if not null_issues else "; ".join(null_issues[:3]))

    # 5. Numeric bounds, demand shares & categorical constraints
    bound_issues: list[str] = []
    for l in locs:
        if l["region_code"] not in REGION_CODES or l["trade_corridor_group"] not in TRADE_CORRIDOR_GROUPS:
            bound_issues.append(f"locations {l['location_id']} invalid enum")
        if not (-90 <= float(l["latitude"]) <= 90 and -180 <= float(l["longitude"]) <= 180):
            bound_issues.append(f"locations {l['location_id']} bad lat/lon")
    for s in sups:
        if s["specialty_category"] not in SPECIALTY_CATEGORIES or s["company_size_band"] not in COMPANY_SIZE_BANDS:
            bound_issues.append(f"suppliers {s['supplier_id']} invalid enum")
    for m in mfgs:
        if m["facility_type"] not in FACILITY_TYPES:
            bound_issues.append(f"manufacturers {m['manufacturer_id']} invalid enum")
    for c in cmps:
        if c["criticality_level"] not in CRITICALITY_LEVELS or not (0.0 <= float(c["substitutability_score"]) <= 1.0):
            bound_issues.append(f"components {c['component_id']} invalid value")
    for p in prds:
        if p["product_line"] not in PRODUCT_LINES:
            bound_issues.append(f"products {p['product_id']} invalid enum")

    share_groups: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for d in deps:
        if d["downstream_entity_type"] not in DOWNSTREAM_ENTITY_TYPES or d["transport_mode"] not in TRANSPORT_MODES:
            bound_issues.append(f"supply_dependencies {d['dependency_id']} invalid enum")
        if d["corridor_group"] not in TRADE_CORRIDOR_GROUPS:
            bound_issues.append(f"supply_dependencies {d['dependency_id']} invalid corridor")
        d_id = d["downstream_supplier_id"] or d["downstream_manufacturer_id"]
        share_groups[(d_id, d["component_id"])].append(d)
    for (d_id, cid), grp in share_groups.items():
        s_total = sum(float(g["volume_share_pct"]) for g in grp)
        if abs(s_total - 100.0) > 0.5:
            bound_issues.append(f"share sum {s_total} != 100 for {(d_id, cid)}")
        expected_single = (len(grp) == 1)
        for g in grp:
            if _to_bool(g["is_single_source"]) != expected_single:
                bound_issues.append(f"is_single_source mismatch on {g['dependency_id']}")

    for a in alts:
        if a["qualification_status"] not in QUALIFICATION_STATUSES:
            bound_issues.append(f"alt {a['alt_id']} invalid status")
        if int(a["expedited_lead_time_days"]) > int(a["estimated_lead_time_days"]):
            bound_issues.append(f"alt {a['alt_id']} expedited > estimated LT")
        cand_cap = int(sup_map[a["candidate_supplier_id"]]["max_monthly_capacity_units"])
        max_allowed = round(cand_cap * float(a["spare_capacity_pct"]) / 100.0) + 1
        if int(a["max_available_monthly_units"]) > max_allowed:
            bound_issues.append(f"alt {a['alt_id']} max_available exceeds spare capacity")

    for e in evs:
        if e["scenario_type"] not in SCENARIO_TYPES or e["recovery_shape"] not in RECOVERY_SHAPES:
            bound_issues.append(f"event {e['event_id']} invalid enum")
        sd = date.fromisoformat(e["start_date"])
        ed = date.fromisoformat(e["end_date"])
        if ed != sd + timedelta(days=int(e["duration_days"])):
            bound_issues.append(f"event {e['event_id']} end_date mismatch")
    present_scenarios = {e["scenario_type"] for e in evs}
    if present_scenarios != set(SCENARIO_TYPES):
        bound_issues.append(f"Missing scenario types: {set(SCENARIO_TYPES) - present_scenarios}")

    for h in hist:
        if not (0 <= float(h["financial_stability_score"]) <= 100):
            bound_issues.append(f"hist {h['record_id']} fin out of bounds")
        if not (0 <= float(h["on_time_delivery_rate_pct"]) <= 100):
            bound_issues.append(f"hist {h['record_id']} otd out of bounds")
        if not (0 <= float(h["upstream_single_source_ratio"]) <= 1):
            bound_issues.append(f"hist {h['record_id']} upstream_single_source_ratio out of bounds")
        if int(sup_map[h["supplier_id"]]["tier"]) == 3 and float(h["upstream_single_source_ratio"]) != 0.0:
            bound_issues.append(f"hist {h['record_id']} Tier 3 non-zero upstream_single_source_ratio")

    for l in lbls:
        if l["risk_label_tier"] not in RISK_LABEL_TIERS or int(l["high_risk_next_period"]) not in (0, 1):
            bound_issues.append(f"label {l['label_id']} invalid target value")

    single_pct = round(100.0 * sum(1 for d in deps if _to_bool(d["is_single_source"])) / len(deps), 1)
    record(5, "Numeric bounds, shares & categorical constraints", not bound_issues,
           f"All bounds & enums valid (single-source edges: {single_pct}%, all 5 scenarios present)"
           if not bound_issues else f"{len(bound_issues)} issues: {bound_issues[0]}")

    # 6. Correct supplier tier transitions
    tier_issues: list[str] = []
    for d in deps:
        tr = d["edge_tier_transition"]
        u_tier = int(sup_map[d["upstream_supplier_id"]]["tier"])
        c_tier = int(cmp_map[d["component_id"]]["component_tier"])
        if tr not in EDGE_TIER_TRANSITIONS:
            tier_issues.append(f"{d['dependency_id']} bad transition {tr}")
        elif tr == "T3_TO_T2":
            v_tier = int(sup_map[d["downstream_supplier_id"]]["tier"])
            if not (u_tier == 3 and v_tier == 2 and c_tier == 3):
                tier_issues.append(f"{d['dependency_id']} T3_TO_T2 mismatch")
        elif tr == "T2_TO_T1":
            v_tier = int(sup_map[d["downstream_supplier_id"]]["tier"])
            if not (u_tier == 2 and v_tier == 1 and c_tier == 2):
                tier_issues.append(f"{d['dependency_id']} T2_TO_T1 mismatch")
        elif tr == "T1_TO_MFG":
            if not (u_tier == 1 and d["downstream_entity_type"] == "MANUFACTURER" and c_tier == 1):
                tier_issues.append(f"{d['dependency_id']} T1_TO_MFG mismatch")
    record(6, "Correct supplier tier transitions", not tier_issues,
           "All edges strictly obey T3->T2->T1->MFG & component tier" if not tier_issues else tier_issues[0])

    # 7. NetworkX MultiDiGraph edge-count preservation (with pure-Python exact fallback if nx absent)
    all_nodes = set(sup_map.keys()) | mfg_ids | prd_ids
    multi_edges: dict[tuple[str, str, str], dict[str, str]] = {}
    adj: dict[str, list[str]] = defaultdict(list)
    in_deg: dict[str, int] = {n: 0 for n in all_nodes}
    out_deg: dict[str, int] = {n: 0 for n in all_nodes}
    self_loops = 0

    for d in deps:
        u = d["upstream_supplier_id"]
        v = d["downstream_supplier_id"] if d["downstream_entity_type"] == "SUPPLIER" else d["downstream_manufacturer_id"]
        multi_edges[(u, v, d["dependency_id"])] = d
        adj[u].append(v)
        out_deg[u] += 1
        in_deg[v] += 1
        if u == v:
            self_loops += 1

    for b in boms:
        u, v = b["manufacturer_id"], b["product_id"]
        multi_edges[(u, v, b["bom_id"])] = b
        adj[u].append(v)
        out_deg[u] += 1
        in_deg[v] += 1
        if u == v:
            self_loops += 1

    expected_edge_total = len(deps) + len(boms)
    nx_note = "pure-Python MultiDiGraph check (networkx not installed)"
    nx_dag_ok: bool | None = None
    try:
        import networkx as nx  # type: ignore[import-not-found]
        G = nx.MultiDiGraph()
        for n in all_nodes:
            G.add_node(n)
        for (u, v, k), attrs in multi_edges.items():
            G.add_edge(u, v, key=k, **attrs)
        edge_ok = G.number_of_edges() == expected_edge_total
        nx_dag_ok = bool(nx.is_directed_acyclic_graph(G))
        nx_note = f"nx.MultiDiGraph verified ({G.number_of_nodes()} nodes, {G.number_of_edges()} edges)"
    except ImportError:
        edge_ok = len(multi_edges) == expected_edge_total

    # Count parallel edge pairs to confirm MultiDiGraph actually preserves them
    pair_counts: dict[tuple[str, str], int] = defaultdict(int)
    for (u, v, _) in multi_edges:
        pair_counts[(u, v)] += 1
    n_parallel_pairs = sum(1 for c in pair_counts.values() if c > 1)
    record(7, "MultiDiGraph edge-count preservation", edge_ok and self_loops == 0,
           f"{len(multi_edges)} == {expected_edge_total} edges, {n_parallel_pairs} multi-edge pairs preserved, {self_loops} self-loops ({nx_note})")

    # 8. DAG validation (Kahn's topological sort + optional NetworkX cross-check)
    q = deque(n for n, d in in_deg.items() if d == 0)
    in_deg_copy = dict(in_deg)
    visited = 0
    while q:
        u = q.popleft()
        visited += 1
        for v in adj[u]:
            in_deg_copy[v] -= 1
            if in_deg_copy[v] == 0:
                q.append(v)
    is_dag = (visited == len(all_nodes)) and (nx_dag_ok is not False)
    record(8, "DAG validation (acyclic graph)", is_dag,
           f"Visited {visited}/{len(all_nodes)} nodes in topological order (zero cycles)")

    # 9. No unintended isolated nodes
    iso = [n for n in all_nodes if in_deg[n] == 0 and out_deg[n] == 0]
    sup_no_out = [sid for sid in sup_map if out_deg[sid] == 0]
    mfg_no_in = [mid for mid in mfg_ids if in_deg[mid] < 2]
    mfg_no_out = [mid for mid in mfg_ids if out_deg[mid] == 0]
    prd_no_in = [pid for pid in prd_ids if in_deg[pid] == 0]
    node_ok = not (iso or sup_no_out or mfg_no_in or mfg_no_out or prd_no_in)
    record(9, "No unintended isolated nodes", node_ok,
           "All suppliers have >=1 out-edge, all MFGs have >=2 in / >=1 out, all products have >=1 in"
           if node_ok else f"iso={len(iso)}, sup_no_out={len(sup_no_out)}, mfg_in<2={len(mfg_no_in)}, mfg_no_out={len(mfg_no_out)}, prd_no_in={len(prd_no_in)}")

    # 10. Temporal feature-target alignment
    temp_issues: list[str] = []
    for l in lbls:
        fi = int(l["feature_period_index"])
        ti = int(l["target_period_index"])
        if ti != fi + 1:
            temp_issues.append(f"{l['label_id']} target != feature+1")
        if int(QUARTER_BY_ID[l["feature_period_id"]]["period_index"]) != fi:
            temp_issues.append(f"{l['label_id']} feature_period_id mismatch")
        if int(QUARTER_BY_ID[l["target_period_id"]]["period_index"]) != ti:
            temp_issues.append(f"{l['label_id']} target_period_id mismatch")
        if fi >= INFERENCE_PERIOD:
            temp_issues.append(f"{l['label_id']} inference period {INFERENCE_PERIOD} must be unlabeled")
    record(10, "Temporal feature-target alignment", not temp_issues,
           "All 1,320 labels align target_period_index == feature_period_index + 1; 2026-Q4 unlabeled"
           if not temp_issues else temp_issues[0])

    # 11. Correct train / validation / test / inference splits
    split_counts = {"train": 0, "val": 0, "test": 0, "other": 0}
    for l in lbls:
        fi = int(l["feature_period_index"])
        if fi in TRAIN_FEATURE_PERIODS:
            split_counts["train"] += 1
        elif fi in VAL_FEATURE_PERIODS:
            split_counts["val"] += 1
        elif fi in TEST_FEATURE_PERIODS:
            split_counts["test"] += 1
        else:
            split_counts["other"] += 1
    inf_rows = sum(1 for h in hist if int(h["period_index"]) == INFERENCE_PERIOD)
    split_ok = (
        split_counts == {"train": 840, "val": 240, "test": 240, "other": 0}
        and inf_rows == 120
    )
    record(11, "Train / Val / Test / Inference splits", split_ok,
           f"train={split_counts['train']}, val={split_counts['val']}, test={split_counts['test']}, inference={inf_rows}")

    # 12. Risk-label class balance & anti-triviality single-feature ROC-AUC check
    by_split: dict[str, list[int]] = {"train": [], "val": [], "test": []}
    for l in lbls:
        fi = int(l["feature_period_index"])
        y = int(l["high_risk_next_period"])
        if fi in TRAIN_FEATURE_PERIODS:
            by_split["train"].append(y)
        elif fi in VAL_FEATURE_PERIODS:
            by_split["val"].append(y)
        elif fi in TEST_FEATURE_PERIODS:
            by_split["test"].append(y)

    rates = {k: (sum(v) / len(v) if v else 0.0) for k, v in by_split.items()}
    bal_ok = all(0.18 <= r <= 0.35 for r in rates.values())

    hist_lookup = {(h["supplier_id"], int(h["period_index"])): h for h in hist}
    max_auc = 0.0
    max_auc_feat = ""
    y_all = [int(l["high_risk_next_period"]) for l in lbls]
    for feat in ML_NUMERIC_FEATURES:
        vals: list[float] = []
        for l in lbls:
            sid = l["supplier_id"]
            fi = int(l["feature_period_index"])
            hrow = hist_lookup[(sid, fi)]
            if feat in hrow:
                vals.append(float(hrow[feat]))
            elif feat in sup_map[sid]:
                raw = sup_map[sid][feat]
                vals.append(1.0 if _to_bool(raw) else 0.0 if raw in ("True", "False", "true", "false") else float(raw))
            else:
                vals.append(float(loc_map[sup_map[sid]["primary_location_id"]][feat]))
        auc = _roc_auc_binary(vals, y_all)
        if auc > max_auc:
            max_auc = auc
            max_auc_feat = feat

    anti_triv_ok = max_auc <= 0.85
    record(12, "Class balance & anti-triviality AUC", bal_ok and anti_triv_ok,
           f"pos_rates train={rates['train']:.1%}, val={rates['val']:.1%}, test={rates['test']:.1%}; max single-feature AUC={max_auc:.3f} ({max_auc_feat})")

    # 13. No future information / forbidden columns in model features
    feature_set = set(ML_NUMERIC_FEATURES) | set(ML_CATEGORICAL_FEATURES)
    leak_overlap = feature_set & (FORBIDDEN_LEAKAGE_FIELDS | METADATA_EXCLUDED_FIELDS)
    future_named = {f for f in feature_set if f.startswith("future_") or "target_" in f or "latent" in f}
    leak_ok = not leak_overlap and not future_named
    record(13, "No future/leakage fields in model features", leak_ok,
           f"{len(feature_set)} clean features verified; 0 forbidden/metadata overlaps"
           if leak_ok else f"overlap={leak_overlap}, future_named={future_named}")

    # 14. Reproducibility check using identical random seed
    if repro_compare_dir is not None and repro_compare_dir.exists():
        h1 = _hash_directory_csvs(data_dir)
        h2 = _hash_directory_csvs(repro_compare_dir)
        matched = sum(1 for k in h1 if h1[k] == h2.get(k))
        repro_ok = (matched == len(h1))
        record(14, "Reproducibility (SHA-256 identical seed)", repro_ok,
               f"{matched}/{len(h1)} CSV files byte-identical across runs")
    else:
        record(14, "Reproducibility (SHA-256 identical seed)", False,
               "Reproducibility comparison directory not provided")

    return results
