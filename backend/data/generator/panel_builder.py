"""Generates temporal panel data: disruptions, quarterly risk indicators, and ML labels.

Tables produced:
- disruption_events (~90 rows across 5 scenario types)
- risk_indicators_history (1,440 rows = 120 suppliers x 12 quarters)
- supplier_risk_labels (1,320 rows = 120 suppliers x 11 forecast pairs)
"""

from __future__ import annotations

import math
import random
from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from config import (
    DATA_ORIGIN,
    IS_SYNTHETIC,
    QUARTERS,
    QUARTER_BY_INDEX,
    RECOVERY_SHAPES,
    SCENARIO_TYPES,
    TRADE_CORRIDOR_GROUPS,
)


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def _sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def _compute_static_graph_metrics(
    suppliers: list[dict[str, Any]],
    supply_dependencies: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Compute exact incoming/outgoing single-source ratios and downstream out-degree."""
    outgoing_edges: dict[str, list[dict[str, Any]]] = defaultdict(list)
    incoming_edges: dict[str, list[dict[str, Any]]] = defaultdict(list)
    downstream_nodes: dict[str, set[str]] = defaultdict(set)

    for dep in supply_dependencies:
        u = dep["upstream_supplier_id"]
        outgoing_edges[u].append(dep)
        if dep["downstream_entity_type"] == "SUPPLIER":
            v = dep["downstream_supplier_id"]
            incoming_edges[v].append(dep)
            downstream_nodes[u].add(v)
        else:
            v = dep["downstream_manufacturer_id"]
            downstream_nodes[u].add(v)

    metrics: dict[str, dict[str, Any]] = {}
    for s in suppliers:
        sid = s["supplier_id"]
        out_list = outgoing_edges[sid]
        in_list = incoming_edges[sid]

        out_single = (
            sum(1 for e in out_list if e["is_single_source"]) / len(out_list)
            if out_list else 0.0
        )
        # Tier 3 has no incoming edges in supply_dependencies -> 0.0
        if s["tier"] == 3 or not in_list:
            in_single = 0.0
        else:
            in_single = sum(1 for e in in_list if e["is_single_source"]) / len(in_list)

        metrics[sid] = {
            "upstream_single_source_ratio": round(in_single, 4),
            "outgoing_single_source_share": round(out_single, 4),
            "dependent_downstream_count": max(1, len(downstream_nodes[sid])),
        }
    return metrics


def _event_overlaps_quarter(ev: dict[str, Any], q_idx: int) -> bool:
    q = QUARTER_BY_INDEX[q_idx]
    q_start: date = q["start"]  # type: ignore[assignment]
    q_end: date = q["end"]      # type: ignore[assignment]
    ev_start = date.fromisoformat(str(ev["start_date"]))
    ev_end = date.fromisoformat(str(ev["end_date"]))
    return ev_start <= q_end and ev_end >= q_start


def _resolve_affected_suppliers(
    ev: dict[str, Any],
    suppliers: list[dict[str, Any]],
    supply_dependencies: list[dict[str, Any]],
) -> set[str]:
    scope = ev["scope_type"]
    if scope == "NODE":
        return {str(ev["affected_supplier_id"])} if ev["affected_supplier_id"] else set()
    if scope == "LOCATION":
        loc_id = ev["affected_location_id"]
        return {s["supplier_id"] for s in suppliers if s["primary_location_id"] == loc_id}
    if scope == "CORRIDOR":
        cor = ev["affected_corridor_group"]
        return {d["upstream_supplier_id"] for d in supply_dependencies if d["corridor_group"] == cor}
    if scope == "COMPONENT":
        cid = ev["affected_component_id"]
        return {d["upstream_supplier_id"] for d in supply_dependencies if d["component_id"] == cid}
    return set()


def _create_disruption_event(
    rng: random.Random,
    event_num: int,
    q_idx: int,
    scenario_type: str,
    suppliers: list[dict[str, Any]],
    locations: list[dict[str, Any]],
    components: list[dict[str, Any]],
    forced_supplier_id: str | None = None,
) -> dict[str, Any]:
    q = QUARTER_BY_INDEX[q_idx]
    q_start: date = q["start"]  # type: ignore[assignment]
    q_end: date = q["end"]      # type: ignore[assignment]
    span = (q_end - q_start).days
    start_dt = q_start + timedelta(days=rng.randint(0, max(1, span - 5)))

    if scenario_type == "supplier_shutdown":
        scope = "NODE"
        sev = rng.choices([2, 3, 4, 5], weights=[0.20, 0.35, 0.30, 0.15], k=1)[0]
        dur = rng.randint(14, 95)
        cap_loss = round(rng.uniform(55.0, 100.0), 1)
        lt_delay = rng.randint(14, 75)
        rec = rng.choice(["STEP", "LINEAR", "EXPONENTIAL"])
        desc = f"Synthetic supplier facility shutdown affecting operations [SYN]"
    elif scenario_type == "transportation_disruption":
        scope = "NODE" if forced_supplier_id else "CORRIDOR"
        sev = rng.choices([2, 3, 4], weights=[0.35, 0.45, 0.20], k=1)[0]
        dur = rng.randint(7, 50)
        cap_loss = round(rng.uniform(20.0, 62.0), 1)
        lt_delay = rng.randint(10, 42)
        rec = rng.choice(["LINEAR", "EXPONENTIAL"])
        desc = "Synthetic freight corridor congestion and transit delay [SYN]"
    elif scenario_type == "natural_disaster":
        scope = "NODE" if forced_supplier_id else "LOCATION"
        sev = rng.choices([2, 3, 4, 5], weights=[0.18, 0.34, 0.32, 0.16], k=1)[0]
        dur = rng.randint(10, 75)
        cap_loss = round(rng.uniform(45.0, 95.0), 1)
        lt_delay = rng.randint(14, 65)
        rec = rng.choice(["EXPONENTIAL", "LINEAR"])
        desc = "Synthetic severe weather/seismic regional disruption [SYN]"
    elif scenario_type == "geopolitical_disruption":
        scope = "NODE" if forced_supplier_id else rng.choice(["LOCATION", "CORRIDOR"])
        sev = rng.choices([2, 3, 4, 5], weights=[0.25, 0.38, 0.25, 0.12], k=1)[0]
        dur = rng.randint(25, 110)
        cap_loss = round(rng.uniform(25.0, 78.0), 1)
        lt_delay = rng.randint(14, 80)
        rec = rng.choice(["STEP", "LINEAR"])
        desc = "Synthetic export restriction and border/tariff disruption [SYN]"
    else:  # component_shortage
        scope = "NODE" if forced_supplier_id else "COMPONENT"
        sev = rng.choices([2, 3, 4], weights=[0.32, 0.45, 0.23], k=1)[0]
        dur = rng.randint(21, 90)
        cap_loss = round(rng.uniform(30.0, 72.0), 1)
        lt_delay = rng.randint(15, 58)
        rec = rng.choice(RECOVERY_SHAPES)
        desc = "Synthetic upstream component allocation shortage [SYN]"

    end_dt = start_dt + timedelta(days=dur)

    aff_sup = ""
    aff_loc = ""
    aff_cor = ""
    aff_cmp = ""
    if scope == "NODE":
        aff_sup = forced_supplier_id or rng.choice(suppliers)["supplier_id"]
    elif scope == "LOCATION":
        aff_loc = rng.choice(locations)["location_id"]
    elif scope == "CORRIDOR":
        aff_cor = rng.choice(TRADE_CORRIDOR_GROUPS)
    elif scope == "COMPONENT":
        aff_cmp = rng.choice(components)["component_id"]

    return {
        "event_id": f"DIS-{event_num:04d}",
        "scenario_type": scenario_type,
        "period_id": str(q["period_id"]),
        "period_index": q_idx,
        "start_date": start_dt.isoformat(),
        "end_date": end_dt.isoformat(),
        "duration_days": dur,
        "severity_level": sev,
        "capacity_loss_pct": cap_loss,
        "lead_time_delay_days": lt_delay,
        "scope_type": scope,
        "affected_supplier_id": aff_sup,
        "affected_location_id": aff_loc,
        "affected_corridor_group": aff_cor,
        "affected_component_id": aff_cmp,
        "recovery_shape": rec,
        "description": desc,
        "data_origin": DATA_ORIGIN,
        "is_synthetic": IS_SYNTHETIC,
    }


def generate_panel_and_labels(
    rng: random.Random,
    locations: list[dict[str, Any]],
    suppliers: list[dict[str, Any]],
    components: list[dict[str, Any]],
    supply_dependencies: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Generate disruption_events, risk_indicators_history, and supplier_risk_labels."""
    loc_map = {l["location_id"]: l for l in locations}
    static_graph = _compute_static_graph_metrics(suppliers, supply_dependencies)

    # Seed supplier-level baseline profiles and unobserved frailty term gamma_i
    baselines: dict[str, dict[str, float]] = {}
    frailty: dict[str, float] = {}
    for s in suppliers:
        sid = s["supplier_id"]
        loc = loc_map[s["primary_location_id"]]
        base_fin = _clamp(rng.gauss(68.0, 15.0), 24.0, 96.0)
        base_dte = _clamp(2.6 - 0.024 * base_fin + rng.gauss(0.0, 0.35), 0.12, 4.2)
        base_util = _clamp(rng.gauss(76.0, 10.0), 42.0, 94.0)
        base_otd = _clamp(92.0 - 0.12 * max(0.0, base_util - 80.0) + rng.gauss(0.0, 3.2), 78.0, 98.8)
        base_fill = _clamp(base_otd + rng.uniform(1.0, 4.2), 78.0, 99.6)
        base_qual = _clamp(rng.gauss(82.0, 9.5), 52.0, 98.0)
        base_defect = _clamp(math.exp(rng.gauss(6.35, 0.65)), 65.0, 9500.0)
        base_lt_mean = _clamp(rng.gauss(34.0 if s["tier"] == 3 else (42.0 if s["tier"] == 2 else 52.0), 12.0), 8.0, 105.0)
        base_lt_cv = _clamp(rng.gauss(0.13, 0.04), 0.05, 0.24)
        base_inv = _clamp(math.exp(rng.gauss(math.log(24.0), 0.42)), 5.0, 75.0)

        baselines[sid] = {
            "fin": base_fin,
            "dte": base_dte,
            "geo_pol": float(loc["geopolitical_risk_index"]),
            "geo_nat": float(loc["natural_disaster_risk_index"]),
            "otd": base_otd,
            "fill": base_fill,
            "qual": base_qual,
            "defect": base_defect,
            "util": base_util,
            "lt_mean": base_lt_mean,
            "lt_cv": base_lt_cv,
            "inv": base_inv,
        }
        frailty[sid] = rng.gauss(0.0, 0.42)

    # 1. Seed ~90 historical disruption events spanning all 5 scenario types & 12 quarters.
    #    Include macro regional/corridor/component events (~20) + targeted supplier events (~70).
    disruption_events: list[dict[str, Any]] = []
    ev_num = 1

    # Macro events across 12 quarters (mix of CORRIDOR, LOCATION, COMPONENT)
    # Keep macro frequency moderate so a single corridor blast doesn't skew an entire split's class balance.
    macro_types = [
        "transportation_disruption",
        "natural_disaster",
        "geopolitical_disruption",
        "component_shortage",
    ]
    for q_idx in range(1, 13):
        n_macro = 1 if (q_idx % 2 == 1) else 0
        for _ in range(n_macro):
            stype = rng.choice(macro_types)
            disruption_events.append(
                _create_disruption_event(rng, ev_num, q_idx, stype, suppliers, locations, components)
            )
            ev_num += 1

    # Helper: track which events overlap each (supplier_id, q_idx)
    def get_active_events_by_supplier_quarter(events: list[dict[str, Any]]) -> dict[tuple[str, int], list[dict[str, Any]]]:
        active: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
        for ev in events:
            aff_sups = _resolve_affected_suppliers(ev, suppliers, supply_dependencies)
            for q_idx in range(1, 13):
                if _event_overlaps_quarter(ev, q_idx):
                    for sid in aff_sups:
                        active[(sid, q_idx)].append(ev)
        return active

    # Simulate quarters sequentially using AR(1) state + stochastic multi-factor hazard model
    state: dict[str, dict[str, float]] = {sid: dict(b) for sid, b in baselines.items()}
    history_by_key: dict[tuple[str, int], dict[str, Any]] = {}
    latent_probs: dict[tuple[str, int], float] = {}
    rec_num = 1

    # Track active events per quarter dynamically as hazard-driven NODE events are added
    active_map = get_active_events_by_supplier_quarter(disruption_events)

    for q_idx in range(1, 13):
        q = QUARTER_BY_INDEX[q_idx]
        period_id = str(q["period_id"])

        for s in suppliers:
            sid = s["supplier_id"]
            st = state[sid]
            b = baselines[sid]
            sg = static_graph[sid]

            # Count distinct disruption events overlapping t-1 and t
            recent_event_ids: set[str] = set()
            for lookback_q in (q_idx - 1, q_idx):
                if lookback_q >= 1:
                    for ev in active_map.get((sid, lookback_q), []):
                        recent_event_ids.add(ev["event_id"])
            prior_2q = min(6, len(recent_event_ids))

            # Active severity in current quarter q_idx
            cur_events = active_map.get((sid, q_idx), [])
            max_sev = max((int(ev["severity_level"]) for ev in cur_events), default=0)

            if q_idx > 1:
                # Mean-reverting AR(1) evolution (moderate persistence phi ~ 0.45 avoids trivial threshold lock-in)
                phi = 0.45
                st["fin"] = _clamp(b["fin"] + phi * (st["fin"] - b["fin"]) + rng.gauss(0.0, 5.2), 14.0, 98.0)
                st["dte"] = _clamp(b["dte"] + phi * (st["dte"] - b["dte"]) + rng.gauss(0.0, 0.22), 0.08, 4.4)
                st["geo_pol"] = _clamp(b["geo_pol"] + phi * (st["geo_pol"] - b["geo_pol"]) + rng.gauss(0.0, 4.0), 5.0, 98.0)
                st["geo_nat"] = _clamp(b["geo_nat"] + phi * (st["geo_nat"] - b["geo_nat"]) + rng.gauss(0.0, 5.5), 5.0, 98.0)
                st["util"] = _clamp(b["util"] + phi * (st["util"] - b["util"]) + rng.gauss(0.0, 4.8), 35.0, 99.2)
                st["qual"] = _clamp(b["qual"] + phi * (st["qual"] - b["qual"]) + rng.gauss(0.0, 4.5), 42.0, 99.5)
                st["defect"] = _clamp(st["defect"] * math.exp(rng.gauss(0.0, 0.18)), 50.0, 14500.0)
                st["inv"] = _clamp(b["inv"] + phi * (st["inv"] - b["inv"]) + rng.gauss(0.0, 5.0), 2.5, 88.0)
                # OTD and lead-time CV revert strongly enough that period t alone doesn't lock t+1
                st["otd"] = _clamp(b["otd"] + 0.32 * (st["otd"] - b["otd"]) + rng.gauss(0.0, 4.2), 48.0, 99.6)
                st["lt_mean"] = _clamp(b["lt_mean"] + 0.45 * (st["lt_mean"] - b["lt_mean"]) + rng.gauss(0.0, 3.8), 5.0, 140.0)
                st["lt_cv"] = _clamp(b["lt_cv"] + 0.30 * (st["lt_cv"] - b["lt_cv"]) + rng.gauss(0.0, 0.045), 0.04, 0.55)

            # Mild disruption impact on current-quarter KPIs when an active event overlaps q_idx
            if max_sev >= 2:
                st["otd"] = _clamp(st["otd"] - rng.uniform(5.0, 11.0) * (max_sev / 3.0), 46.0, 99.0)
                st["lt_cv"] = _clamp(st["lt_cv"] + rng.uniform(0.04, 0.12) * (max_sev / 3.0), 0.05, 0.65)
                st["inv"] = _clamp(st["inv"] - rng.uniform(2.0, 7.0), 2.0, 88.0)
                st["util"] = _clamp(st["util"] + rng.uniform(2.0, 6.0), 35.0, 99.5)

            fill_rate = _clamp(st["otd"] + rng.uniform(0.5, 4.5), 50.0, 100.0)
            lt_std = _clamp(st["lt_mean"] * st["lt_cv"], 0.25, 44.5)
            lt_cv = round(lt_std / st["lt_mean"], 4)

            history_by_key[(sid, q_idx)] = {
                "record_id": f"RIH-{rec_num:04d}",
                "supplier_id": sid,
                "period_id": period_id,
                "period_index": q_idx,
                "financial_stability_score": round(st["fin"], 2),
                "debt_to_equity_ratio": round(st["dte"], 3),
                "geopolitical_exposure_score": round(st["geo_pol"], 2),
                "geographic_risk_score": round(st["geo_nat"], 2),
                "on_time_delivery_rate_pct": round(st["otd"], 2),
                "order_fill_rate_pct": round(fill_rate, 2),
                "defect_rate_ppm": round(st["defect"], 1),
                "quality_audit_score": round(st["qual"], 2),
                "capacity_utilization_pct": round(st["util"], 2),
                "lead_time_mean_days": round(st["lt_mean"], 2),
                "lead_time_std_days": round(lt_std, 2),
                "lead_time_cv": lt_cv,
                "upstream_single_source_ratio": sg["upstream_single_source_ratio"],
                "outgoing_single_source_share": sg["outgoing_single_source_share"],
                "dependent_downstream_count": sg["dependent_downstream_count"],
                "inventory_coverage_days": round(st["inv"], 2),
                "prior_disruption_count_2q": prior_2q,
                "data_origin": DATA_ORIGIN,
                "is_synthetic": IS_SYNTHETIC,
            }
            rec_num += 1

        # After recording all period t rows, draw next-period (t+1) stochastic hazard events
        if q_idx < 12:
            # Cap targeted NODE disruptions per quarter so total events stays near ~90 (plus macro)
            q_node_candidates: list[tuple[float, str]] = []
            for s in suppliers:
                sid = s["supplier_id"]
                row_t = history_by_key[(sid, q_idx)]
                sg = static_graph[sid]

                # Balanced standardized signals across ALL 8 risk indicator families
                z_fin = (68.0 - row_t["financial_stability_score"]) / 16.0
                z_geo = (row_t["geopolitical_exposure_score"] - 40.0) / 18.0
                z_otd = (90.0 - row_t["on_time_delivery_rate_pct"]) / 7.5
                z_qual = (80.0 - row_t["quality_audit_score"]) / 12.0
                z_util = (row_t["capacity_utilization_pct"] - 76.0) / 11.0
                z_ltcv = (row_t["lead_time_cv"] - 0.14) / 0.07
                z_single = (sg["upstream_single_source_ratio"] - 0.35) / 0.35
                z_inv = (24.0 - row_t["inventory_coverage_days"]) / 12.0
                z_hist = min(2.0, float(row_t["prior_disruption_count_2q"])) * 0.45

                shock = rng.gauss(0.0, 0.72)
                logit = (
                    -1.48
                    + 0.30 * z_fin
                    + 0.28 * z_geo
                    + 0.26 * z_otd
                    + 0.20 * z_qual
                    + 0.28 * z_util
                    + 0.24 * z_ltcv
                    + 0.24 * z_single
                    + 0.26 * z_inv
                    + 0.22 * z_hist
                    + frailty[sid]
                    + shock
                )
                prob = _sigmoid(logit)
                latent_probs[(sid, q_idx)] = round(prob, 5)
                q_node_candidates.append((prob, sid))

            # Sample ~7 targeted NODE disruptions in t+1 weighted by latent risk probability
            q_node_candidates.sort(reverse=True)
            chosen_node_ids: set[str] = set()
            for prob, sid in q_node_candidates:
                if len(chosen_node_ids) >= 8:
                    break
                if rng.random() < prob * 0.28:
                    chosen_node_ids.add(sid)
            # Ensure at least 7 targeted node events per quarter for ~85-95 total historical events
            if len(chosen_node_ids) < 7:
                remaining = [sid for _, sid in q_node_candidates if sid not in chosen_node_ids]
                weights = [max(0.05, latent_probs[(sid, q_idx)]) for sid in remaining]
                while len(chosen_node_ids) < 7 and remaining:
                    pick = rng.choices(remaining, weights=weights, k=1)[0]
                    chosen_node_ids.add(pick)
                    idx_rm = remaining.index(pick)
                    remaining.pop(idx_rm)
                    weights.pop(idx_rm)

            for sid in sorted(chosen_node_ids):
                stype = rng.choices(SCENARIO_TYPES, weights=[0.38, 0.16, 0.14, 0.14, 0.18], k=1)[0]
                ev = _create_disruption_event(
                    rng, ev_num, q_idx + 1, stype, suppliers, locations, components, forced_supplier_id=sid
                )
                disruption_events.append(ev)
                ev_num += 1
                # Update active_map so t+1 reflects this event
                for qq in range(1, 13):
                    if _event_overlaps_quarter(ev, qq):
                        active_map[(sid, qq)].append(ev)

    # Also apply stochastic KPI breakdowns in t+1 sampled from latent_probs[(sid, t)]
    # so high_risk_next_period lands cleanly in ~22-30% while staying multi-factorial
    for q_idx in range(1, 12):
        for s in suppliers:
            sid = s["supplier_id"]
            p = latent_probs[(sid, q_idx)]
            next_row = history_by_key[(sid, q_idx + 1)]
            # Avoid already disrupted suppliers double-triggering
            if rng.random() < p * 0.48:
                mode = rng.choice(["OTD", "LTCV", "BOTH"])
                if mode in ("OTD", "BOTH"):
                    next_row["on_time_delivery_rate_pct"] = round(
                        min(next_row["on_time_delivery_rate_pct"], rng.uniform(63.0, 81.2)), 2
                    )
                    next_row["order_fill_rate_pct"] = round(
                        _clamp(next_row["on_time_delivery_rate_pct"] + rng.uniform(1.0, 4.0), 50.0, 100.0), 2
                    )
                if mode in ("LTCV", "BOTH"):
                    new_cv = max(next_row["lead_time_cv"], rng.uniform(0.285, 0.44))
                    new_std = _clamp(next_row["lead_time_mean_days"] * new_cv, 0.25, 44.5)
                    next_row["lead_time_std_days"] = round(new_std, 2)
                    next_row["lead_time_cv"] = round(new_std / next_row["lead_time_mean_days"], 4)

    # Rebuild history list ordered by (period_index, supplier_id)
    risk_history: list[dict[str, Any]] = []
    rec_num = 1
    for q_idx in range(1, 13):
        for s in suppliers:
            row = history_by_key[(s["supplier_id"], q_idx)]
            row["record_id"] = f"RIH-{rec_num:04d}"
            risk_history.append(row)
            rec_num += 1

    # Recompute exact active_map once for label derivation
    final_active_map = get_active_events_by_supplier_quarter(disruption_events)

    # Build supplier_risk_labels strictly from t+1 outcomes (120 × 11 = 1,320 rows)
    labels: list[dict[str, Any]] = []
    lbl_num = 1
    for q_idx in range(1, 12):
        f_pid = str(QUARTER_BY_INDEX[q_idx]["period_id"])
        t_pid = str(QUARTER_BY_INDEX[q_idx + 1]["period_id"])
        for s in suppliers:
            sid = s["supplier_id"]
            next_row = history_by_key[(sid, q_idx + 1)]
            next_evs = [ev for ev in final_active_map.get((sid, q_idx + 1), []) if int(ev["severity_level"]) >= 2]
            max_next_sev = max((int(ev["severity_level"]) for ev in next_evs), default=0)

            fut_dis = len(next_evs) > 0
            fut_otd = float(next_row["on_time_delivery_rate_pct"]) < 82.0
            fut_lt = float(next_row["lead_time_cv"]) > 0.28

            n_triggers = int(fut_dis) + int(fut_otd) + int(fut_lt)
            high_risk = 1 if n_triggers >= 1 else 0

            if high_risk == 1 and (max_next_sev >= 3 or n_triggers >= 2):
                tier_label = "HIGH"
            elif high_risk == 1 or (82.0 <= float(next_row["on_time_delivery_rate_pct"]) < 88.0):
                tier_label = "MEDIUM"
            else:
                tier_label = "LOW"

            labels.append({
                "label_id": f"LBL-{lbl_num:04d}",
                "supplier_id": sid,
                "feature_period_id": f_pid,
                "feature_period_index": q_idx,
                "target_period_id": t_pid,
                "target_period_index": q_idx + 1,
                "future_disruption_occurred": fut_dis,
                "future_otd_drop_severe": fut_otd,
                "future_lead_time_spike": fut_lt,
                "high_risk_next_period": high_risk,
                "risk_label_tier": tier_label,
                "generation_latent_prob": latent_probs[(sid, q_idx)],
                "data_origin": DATA_ORIGIN,
                "is_synthetic": IS_SYNTHETIC,
            })
            lbl_num += 1

    return disruption_events, risk_history, labels
