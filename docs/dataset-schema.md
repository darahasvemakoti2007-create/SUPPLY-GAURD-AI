# SUPPLYGUARD AI — Synthetic Dataset Schema & Generation Plan

> **Status:** Design Specification (Pre-Generation)
> **Notice:** No datasets have been generated, no dependencies have been installed, and no ML models have been trained yet.
> **Data Origin Policy:** All entities, metrics, relationships, and disruption events described in this document are **100% synthetic** and designed for the initial working demo, network analysis, cascading failure simulation, and reproducible ML experimentation. **They do not represent real companies, real facilities, or real-world proprietary statistics.** Every generated file, SQLite table, and API payload MUST explicitly carry synthetic provenance metadata (`data_origin = "synthetic"`, `is_synthetic = true`).

---

## 1. Purpose & Alignment with Architecture

This schema defines the synthetic data foundation stored under `backend/data/synthetic/` and ingested into the local SQLite database for SUPPLYGUARD AI (as outlined in [architecture.md](architecture.md) and [README.md](../README.md)). It is designed to support:

1. **Multi-tier supply-chain modeling** (Tier 3 → Tier 2 → Tier 1 → Manufacturers → Final Products).
2. **Directed graph construction in NetworkX** (`nx.MultiDiGraph`, with explicit projection to `nx.DiGraph` when required) for bottleneck detection, centrality, path analysis, and single-point-of-failure discovery.
3. **Cascading failure simulation** across the five core disruption scenario types.
4. **Leakage-free ML supplier risk classification** using scikit-learn over temporal supplier snapshots.
5. **Alternative supplier recommendation** factoring compatibility, capacity, cost, location, and delivery time.

### Fictional Demo Domain

The synthetic dataset models a fictional **Precision Electronics & Industrial Systems** ecosystem (e.g., industrial robotics controllers, smart grid inverters, autonomous sensor pods, and diagnostic hardware). All organization names use synthetic placeholders (e.g., `SYN-S001`, `ApexCore Synthetic Components Ltd. [SYN]`) to ensure zero confusion with real-world firms.

---

## 2. Multi-Tier Supply Chain & Entity Overview

### Entity Inventory & Expected Record Counts

| # | Table / File Name | Description | Expected Rows | Storage Path (Planned) |
| --- | --- | --- | ---: | --- |
| 1 | `locations` | Geographic hubs, regions, and macro risk baselines | 25 | `backend/data/synthetic/locations.csv` |
| 2 | `suppliers` | Multi-tier suppliers (Tier 3: 45, Tier 2: 45, Tier 1: 30) | 120 | `backend/data/synthetic/suppliers.csv` |
| 3 | `manufacturers` | Final assembly & production facilities | 12 | `backend/data/synthetic/manufacturers.csv` |
| 4 | `components` | Raw materials, sub-assemblies, and integrated modules | 60 | `backend/data/synthetic/components.csv` |
| 5 | `products` | Final finished products sold downstream | 10 | `backend/data/synthetic/products.csv` |
| 6 | `supply_dependencies` | Directed edges: supplier → supplier and supplier → manufacturer | ~320 | `backend/data/synthetic/supply_dependencies.csv` |
| 7 | `product_bom` | Directed links connecting Tier 1 components & manufacturers to products | ~55 | `backend/data/synthetic/product_bom.csv` |
| 8 | `alternative_suppliers` | Pre-qualified & candidate backup suppliers per `(primary_supplier, component)` | ~180 | `backend/data/synthetic/alternative_suppliers.csv` |
| 9 | `risk_indicators_history` | Quarterly supplier KPI/risk panel (`120 suppliers × 12 quarters`) | 1,440 | `backend/data/synthetic/risk_indicators_history.csv` |
| 10 | `disruption_events` | Historical synthetic disruption events (plus scenario metadata) | ~90 | `backend/data/synthetic/disruption_events.csv` |
| 11 | `supplier_risk_labels` | Supervised ML targets aligned to future quarter `t + 1` (`120 × 11`) | 1,320 | `backend/data/synthetic/supplier_risk_labels.csv` |

> **Total baseline dataset footprint:** ~3,632 structured rows across 11 normalized tables (small enough for fast local SQLite loading, deterministic seeding, and interactive hackathon demos while large enough for meaningful graph structure and ML train/validation/test splits).

### High-Level Multi-Tier Flow

```mermaid
flowchart LR
    T3["Tier 3 Suppliers (45)<br/>Raw Materials & Base Parts"] --> T2["Tier 2 Suppliers (45)<br/>Sub-Assemblies & Components"]
    T2 --> T1["Tier 1 Suppliers (30)<br/>Integrated Modules"]
    T1 --> M["Manufacturers (12)<br/>Final Assembly Plants"]
    M --> P["Final Products (10)<br/>Finished Systems"]
    L["Locations (25)"] -.-> T3
    L -.-> T2
    L -.-> T1
    L -.-> M
    D["Disruption Events (~90)"] -.-> T3
    D -.-> T2
    D -.-> T1
    D -.-> M
```

### Entity-Relationship Diagram

```mermaid
erDiagram
    LOCATIONS ||--o{ SUPPLIERS : "hosts"
    LOCATIONS ||--o{ MANUFACTURERS : "hosts"
    LOCATIONS ||--o{ DISRUPTION_EVENTS : "regional impact"

    SUPPLIERS ||--o{ SUPPLY_DEPENDENCIES : "upstream_supplier"
    SUPPLIERS ||--o{ SUPPLY_DEPENDENCIES : "downstream_supplier (optional)"
    MANUFACTURERS ||--o{ SUPPLY_DEPENDENCIES : "downstream_manufacturer (optional)"
    COMPONENTS ||--o{ SUPPLY_DEPENDENCIES : "component_supplied"

    COMPONENTS ||--o{ PRODUCT_BOM : "required_by"
    MANUFACTURERS ||--o{ PRODUCT_BOM : "assembles"
    PRODUCTS ||--o{ PRODUCT_BOM : "composed_of"

    SUPPLIERS ||--o{ ALTERNATIVE_SUPPLIERS : "primary_supplier"
    SUPPLIERS ||--o{ ALTERNATIVE_SUPPLIERS : "candidate_supplier"
    COMPONENTS ||--o{ ALTERNATIVE_SUPPLIERS : "for_component"

    SUPPLIERS ||--o{ RISK_INDICATORS_HISTORY : "measured_in"
    SUPPLIERS ||--o{ SUPPLIER_RISK_LABELS : "target_for"
    SUPPLIERS ||--o{ DISRUPTION_EVENTS : "affected_supplier (optional)"
    COMPONENTS ||--o{ DISRUPTION_EVENTS : "affected_component (optional)"
```

---

## 3. Detailed Table Schemas

All primary keys use deterministic string prefixes (`LOC-`, `SUP-`, `MFG-`, `CMP-`, `PRD-`, `DEP-`, `BOM-`, `ALT-`, `RIH-`, `DIS-`, `LBL-`) for readability in API responses, graph inspections, and UI views.

Every table includes the synthetic provenance fields:
- `data_origin` (`TEXT`, constant `"synthetic"`, `NOT NULL`)
- `is_synthetic` (`BOOLEAN`, constant `true`, `NOT NULL`)

*(Listed explicitly in every table definition below for completeness.)*

### 3.1 `locations` (Geographic Locations)

Stores macro geographic, logistics, natural-hazard, and geopolitical exposure baselines shared by suppliers and manufacturers.

| Field Name | Type | Nullable | Constraints / Allowed Values | Description |
| --- | --- | --- | --- | --- |
| `location_id` | `TEXT` | No | PK, format `LOC-001`..`LOC-025` | Unique geographic hub identifier |
| `hub_name` | `TEXT` | No | Synthetic label | Fictional hub label (e.g., `East Asia Port Hub A [SYN]`) |
| `region_code` | `TEXT` | No | `EAST_ASIA`, `SOUTH_ASIA`, `SE_ASIA`, `EUROPE`, `NORTH_AMERICA`, `LATAM`, `MENA` | Macro geographic region |
| `country_code` | `TEXT` | No | ISO-style synthetic archetype code | Country code used for regional correlation modeling |
| `latitude` | `FLOAT` | No | `-90.0` to `90.0` | Representative hub latitude (approximate region anchor) |
| `longitude` | `FLOAT` | No | `-180.0` to `180.0` | Representative hub longitude (approximate region anchor) |
| `geopolitical_risk_index` | `FLOAT` | No | `0.0` to `100.0` | Baseline regional geopolitical exposure (higher = riskier) |
| `natural_disaster_risk_index` | `FLOAT` | No | `0.0` to `100.0` | Baseline regional seismic/storm/flood exposure |
| `port_congestion_baseline` | `FLOAT` | No | `0.0` to `100.0` | Baseline logistics bottleneck index |
| `infrastructure_quality_score` | `FLOAT` | No | `0.0` to `100.0` | Transport/power reliability score (higher = better) |
| `trade_corridor_group` | `TEXT` | No | `PACIFIC`, `MALACCA`, `SUEZ`, `TRANSATLANTIC`, `INTRA_EU`, `AMERICAS` | Primary maritime/overland corridor |
| `data_origin` | `TEXT` | No | Constant `"synthetic"` | Provenance tag |
| `is_synthetic` | `BOOLEAN` | No | Constant `true` | Synthetic flag |

### 3.2 `suppliers` (Tier 1, Tier 2, Tier 3 Suppliers)

Static/structural profile of each synthetic supplier node. Time-varying risk indicators are stored separately in `risk_indicators_history` to prevent leakage.

| Field Name | Type | Nullable | Constraints / Allowed Values | Description |
| --- | --- | --- | --- | --- |
| `supplier_id` | `TEXT` | No | PK, format `SUP-001`..`SUP-120` | Unique supplier identifier |
| `supplier_name` | `TEXT` | No | Fictional name ending in `[SYN]` | Synthetic display name |
| `tier` | `INTEGER` | No | `1`, `2`, or `3` | Supply-chain tier (`3` = furthest upstream) |
| `primary_location_id` | `TEXT` | No | FK → `locations.location_id` | Primary operating location |
| `specialty_category` | `TEXT` | No | `RAW_MATERIAL`, `SEMICONDUCTOR`, `ELECTRONICS`, `MECHANICAL`, `ENERGY_MODULE`, `ASSEMBLY` | Core manufacturing/supply domain |
| `company_size_band` | `TEXT` | No | `SMALL`, `MEDIUM`, `LARGE` | Relative operational scale |
| `years_operating` | `INTEGER` | No | `2` to `45` | Synthetic tenure in years |
| `max_monthly_capacity_units` | `INTEGER` | No | `> 0` | Baseline maximum monthly output capacity |
| `annual_revenue_band_usd_m` | `FLOAT` | No | `> 0` | Synthetic revenue scale (USD millions, demo only) |
| `certifications_count` | `INTEGER` | No | `0` to `5` | Count of synthetic quality/compliance certifications |
| `is_critical_tier` | `BOOLEAN` | No | `true`/`false` | Structural flag for scarce specialty suppliers |
| `data_origin` | `TEXT` | No | Constant `"synthetic"` | Provenance tag |
| `is_synthetic` | `BOOLEAN` | No | Constant `true` | Synthetic flag |

### 3.3 `manufacturers` (Final Assembly Facilities)

Final assembly plants receiving Tier 1 inputs and producing final products.

| Field Name | Type | Nullable | Constraints / Allowed Values | Description |
| --- | --- | --- | --- | --- |
| `manufacturer_id` | `TEXT` | No | PK, format `MFG-001`..`MFG-012` | Unique manufacturer facility identifier |
| `manufacturer_name` | `TEXT` | No | Fictional name ending in `[SYN]` | Synthetic display name |
| `location_id` | `TEXT` | No | FK → `locations.location_id` | Facility location |
| `facility_type` | `TEXT` | No | `FINAL_ASSEMBLY`, `INTEGRATION_HUB`, `REGIONAL_PLANT` | Facility role |
| `max_monthly_output_units` | `INTEGER` | No | `> 0` | Plant monthly production capacity |
| `baseline_utilization_pct` | `FLOAT` | No | `40.0` to `96.0` | Baseline capacity utilization (%) |
| `safety_stock_days` | `FLOAT` | No | `5.0` to `60.0` | Average inbound buffer stock (days) |
| `data_origin` | `TEXT` | No | Constant `"synthetic"` | Provenance tag |
| `is_synthetic` | `BOOLEAN` | No | Constant `true` | Synthetic flag |

### 3.4 `components` (Parts, Raw Materials & Sub-Assemblies)

Catalog of materials and parts flowing through the multi-tier network.

| Field Name | Type | Nullable | Constraints / Allowed Values | Description |
| --- | --- | --- | --- | --- |
| `component_id` | `TEXT` | No | PK, format `CMP-001`..`CMP-060` | Unique component identifier |
| `component_name` | `TEXT` | No | Synthetic technical name | E.g., `Silicon Substrate Wafer Grade-A [SYN]` |
| `component_tier` | `INTEGER` | No | `1`, `2`, or `3` | Tier at which component is typically produced |
| `category` | `TEXT` | No | `RAW_MATERIAL`, `SEMICONDUCTOR`, `ELECTRONICS`, `MECHANICAL`, `ENERGY_MODULE`, `ASSEMBLY` | Component family |
| `unit_cost_usd` | `FLOAT` | No | `> 0` | Synthetic reference unit cost |
| `criticality_level` | `TEXT` | No | `LOW`, `MEDIUM`, `HIGH`, `CRITICAL` | Impact of component shortage on final assembly |
| `substitutability_score` | `FLOAT` | No | `0.0` to `1.0` | Ease of substituting with another vendor (`0` = locked-in) |
| `standard_lead_time_days` | `INTEGER` | No | `5` to `120` | Typical manufacturing + transit lead time |
| `requires_specialized_tooling` | `BOOLEAN` | No | `true`/`false` | True if requalification is slow/expensive |
| `data_origin` | `TEXT` | No | Constant `"synthetic"` | Provenance tag |
| `is_synthetic` | `BOOLEAN` | No | Constant `true` | Synthetic flag |

### 3.5 `products` (Final Finished Products)

End-products delivered to downstream markets; used to quantify business impact during cascading failure simulations.

| Field Name | Type | Nullable | Constraints / Allowed Values | Description |
| --- | --- | --- | --- | --- |
| `product_id` | `TEXT` | No | PK, format `PRD-001`..`PRD-010` | Unique product identifier |
| `product_name` | `TEXT` | No | Synthetic name | Fictional finished product label |
| `product_line` | `TEXT` | No | `ROBOTICS`, `ENERGY_GRID`, `DIAGNOSTICS`, `AUTONOMOUS_SENSING`, `INDUSTRIAL_CONTROL` | Product family |
| `unit_price_usd` | `FLOAT` | No | `> 0` | Synthetic average selling price (demo only) |
| `monthly_demand_units` | `INTEGER` | No | `> 0` | Baseline monthly demand |
| `revenue_criticality_weight` | `FLOAT` | No | `0.1` to `1.0` | Relative priority weight for impact scoring |
| `data_origin` | `TEXT` | No | Constant `"synthetic"` | Provenance tag |
| `is_synthetic` | `BOOLEAN` | No | Constant `true` | Synthetic flag |

### 3.6 `supply_dependencies` (Directed Supply-Chain Edges)

Core edge table linking upstream suppliers to downstream suppliers or manufacturers. Each row represents one directed flow of a single component.

| Field Name | Type | Nullable | Constraints / Allowed Values | Description |
| --- | --- | --- | --- | --- |
| `dependency_id` | `TEXT` | No | PK, format `DEP-0001`..`DEP-0320` | Unique edge identifier |
| `upstream_supplier_id` | `TEXT` | No | FK → `suppliers.supplier_id` | Source node (supplier providing component) |
| `downstream_entity_type` | `TEXT` | No | `SUPPLIER`, `MANUFACTURER` | Target node type |
| `downstream_supplier_id` | `TEXT` | Yes | FK → `suppliers.supplier_id` | Populated iff `downstream_entity_type = "SUPPLIER"` |
| `downstream_manufacturer_id` | `TEXT` | Yes | FK → `manufacturers.manufacturer_id` | Populated iff `downstream_entity_type = "MANUFACTURER"` |
| `component_id` | `TEXT` | No | FK → `components.component_id` | Component flowing along this edge |
| `edge_tier_transition` | `TEXT` | No | `T3_TO_T2`, `T2_TO_T1`, `T1_TO_MFG` | Tier transition (strictly acyclic hierarchy) |
| `volume_share_pct` | `FLOAT` | No | `0.0` to `100.0` | Share of downstream demand for this component supplied by this edge |
| `contracted_lead_time_days` | `INTEGER` | No | `3` to `140` | Contracted delivery time for this link |
| `transport_mode` | `TEXT` | No | `SEA`, `AIR`, `RAIL`, `TRUCK`, `MULTIMODAL` | Primary logistics mode |
| `corridor_group` | `TEXT` | No | Controlled vocab matching `locations.trade_corridor_group` | Corridor exposed to transport disruptions (not a SQL FK) |
| `is_single_source` | `BOOLEAN` | No | `true`/`false` | True iff this is the sole active supplier for `(downstream_entity, component_id)` (`volume_share_pct == 100.0`) |
| `annual_spend_usd_k` | `FLOAT` | No | `> 0` | Synthetic annual contract value (USD thousands) |
| `data_origin` | `TEXT` | No | Constant `"synthetic"` | Provenance tag |
| `is_synthetic` | `BOOLEAN` | No | Constant `true` | Synthetic flag |

**Integrity constraints:**
- Exactly one of `downstream_supplier_id` or `downstream_manufacturer_id` MUST be non-null, matching `downstream_entity_type`.
- Composite uniqueness: `(upstream_supplier_id, downstream_supplier_id, component_id)` (when `SUPPLIER`) and `(upstream_supplier_id, downstream_manufacturer_id, component_id)` (when `MANUFACTURER`) MUST be unique.
- Tier consistency: `T3_TO_T2` requires `upstream.tier == 3`, `downstream.tier == 2`, and `component.component_tier == 3`; `T2_TO_T1` requires `upstream.tier == 2`, `downstream.tier == 1`, and `component.component_tier == 2`; `T1_TO_MFG` requires `upstream.tier == 1` and `component.component_tier == 1`.

### 3.7 `product_bom` (Manufacturer & Component → Product Bill of Materials)

Connects Tier 1 components and assembling manufacturers to final products so graph traversals can report which final products are threatened by any Tier 3/2/1 disruption.

| Field Name | Type | Nullable | Constraints / Allowed Values | Description |
| --- | --- | --- | --- | --- |
| `bom_id` | `TEXT` | No | PK, format `BOM-001`..`BOM-055` | Unique BOM link identifier |
| `manufacturer_id` | `TEXT` | No | FK → `manufacturers.manufacturer_id` | Assembling plant |
| `component_id` | `TEXT` | No | FK → `components.component_id` (`component_tier == 1`) | Tier 1 component required for assembly |
| `product_id` | `TEXT` | No | FK → `products.product_id` | Finished product produced |
| `units_per_product` | `INTEGER` | No | `1` to `20` | Quantity of component per finished unit |
| `is_mandatory` | `BOOLEAN` | No | `true`/`false` | True if absence halts final product assembly |
| `data_origin` | `TEXT` | No | Constant `"synthetic"` | Provenance tag |
| `is_synthetic` | `BOOLEAN` | No | Constant `true` | Synthetic flag |

**Integrity constraints:**
- Composite uniqueness: `(manufacturer_id, component_id, product_id)` MUST be unique.
- Connected path rule: For every row in `product_bom`, there MUST exist at least one incoming row in `supply_dependencies` with `downstream_manufacturer_id == product_bom.manufacturer_id` and `component_id == product_bom.component_id` (prevents orphaned BOM lines and broken Tier 1 → Manufacturer → Product paths).

### 3.8 `alternative_suppliers` (Backup Supplier Recommendation Attributes)

Captures candidate alternative/backup suppliers for a given `(primary_supplier_id, component_id)` pair so recommendation ranking can balance compatibility, capacity, cost, location, and delivery time.

| Field Name | Type | Nullable | Constraints / Allowed Values | Description |
| --- | --- | --- | --- | --- |
| `alt_id` | `TEXT` | No | PK, format `ALT-0001`..`ALT-0180` | Unique alternative mapping identifier |
| `primary_supplier_id` | `TEXT` | No | FK → `suppliers.supplier_id` | Incumbent supplier being backed up |
| `candidate_supplier_id` | `TEXT` | No | FK → `suppliers.supplier_id` (`!= primary_supplier_id`, same `tier`) | Proposed alternative supplier |
| `component_id` | `TEXT` | No | FK → `components.component_id` | Target component to substitute |
| `technical_compatibility_score` | `FLOAT` | No | `0.0` to `1.0` | Spec/tooling match score (`1.0` = drop-in compatible) |
| `qualification_status` | `TEXT` | No | `PRE_QUALIFIED`, `IN_REVIEW`, `UNQUALIFIED` | Current onboarding readiness |
| `switching_lead_time_days` | `INTEGER` | No | `7` to `180` | Time required to ramp up production/requalify |
| `switching_cost_usd_k` | `FLOAT` | No | `>= 0.0` | One-time onboarding/tooling/contract transition cost |
| `spare_capacity_pct` | `FLOAT` | No | `0.0` to `100.0` | Available unused capacity share |
| `max_available_monthly_units` | `INTEGER` | No | `>= 0`, `<= round(candidate.max_monthly_capacity_units * spare_capacity_pct / 100)` | Monthly volume candidate can absorb post-ramp |
| `unit_cost_delta_pct` | `FLOAT` | No | `-25.0` to `+60.0` | Price difference vs. primary supplier (`+12.0` = 12% more expensive) |
| `candidate_location_id` | `TEXT` | No | FK → `locations.location_id` | Must match `suppliers[candidate_supplier_id].primary_location_id` |
| `same_region_as_primary` | `BOOLEAN` | No | `true`/`false` | Flags correlated geographic/geopolitical disruption risk |
| `distance_from_primary_km` | `FLOAT` | No | `>= 0.0` | Approximate hub-to-hub distance |
| `estimated_lead_time_days` | `INTEGER` | No | `3` to `150` | Standard delivery time from candidate |
| `expedited_lead_time_days` | `INTEGER` | No | `2` to `90` | Air/expedited delivery time (`<= estimated_lead_time_days`) |
| `historical_reliability_pct` | `FLOAT` | No | `50.0` to `99.9` | Candidate on-time delivery baseline (%) |
| `data_origin` | `TEXT` | No | Constant `"synthetic"` | Provenance tag |
| `is_synthetic` | `BOOLEAN` | No | Constant `true` | Synthetic flag |

**Integrity constraints:**
- Composite uniqueness: `(primary_supplier_id, candidate_supplier_id, component_id)` MUST be unique.
- Incumbent existence: `(primary_supplier_id, component_id)` MUST exist in at least one row of `supply_dependencies`.
- Location consistency: `candidate_location_id` MUST equal `suppliers[candidate_supplier_id].primary_location_id`, and `same_region_as_primary` MUST match whether primary and candidate share `locations.region_code`.

### 3.9 `risk_indicators_history` (Quarterly Supplier Risk Indicators)

Time-series panel covering **12 quarterly periods** (`2024-Q1` through `2026-Q4`) for all 120 suppliers (`1,440` rows). Holds all eight required risk indicator families measured strictly **as of the end of period `t`**.

| Field Name | Type | Nullable | Constraints / Allowed Values | Risk Dimension |
| --- | --- | --- | --- | --- |
| `record_id` | `TEXT` | No | PK, format `RIH-0001`..`RIH-1440` | Unique snapshot identifier |
| `supplier_id` | `TEXT` | No | FK → `suppliers.supplier_id` | Entity key |
| `period_id` | `TEXT` | No | `2024-Q1` .. `2026-Q4` (ordered `period_index` `1`..`12`) | Observation quarter |
| `period_index` | `INTEGER` | No | `1` to `12` | Monotonic integer index for temporal splitting |
| `financial_stability_score` | `FLOAT` | No | `0.0` to `100.0` (higher = healthier) | Financial stability |
| `debt_to_equity_ratio` | `FLOAT` | No | `0.05` to `4.50` | Financial stability |
| `geopolitical_exposure_score` | `FLOAT` | No | `0.0` to `100.0` (higher = riskier); location baseline + quarterly shock/drift | Geographic & geopolitical exposure |
| `geographic_risk_score` | `FLOAT` | No | `0.0` to `100.0` (higher = riskier); location hazard baseline + seasonal/event variance | Geographic & natural-hazard exposure |
| `on_time_delivery_rate_pct` | `FLOAT` | No | `45.0` to `99.8` | Delivery reliability |
| `order_fill_rate_pct` | `FLOAT` | No | `50.0` to `100.0` | Delivery reliability |
| `defect_rate_ppm` | `FLOAT` | No | `50.0` to `15000.0` | Quality performance |
| `quality_audit_score` | `FLOAT` | No | `40.0` to `100.0` | Quality performance |
| `capacity_utilization_pct` | `FLOAT` | No | `35.0` to `99.5` | Capacity utilization |
| `lead_time_mean_days` | `FLOAT` | No | `3.0` to `150.0` | Lead-time baseline |
| `lead_time_std_days` | `FLOAT` | No | `0.2` to `45.0` | Lead-time variability |
| `lead_time_cv` | `FLOAT` | No | `>= 0.0` (`lead_time_std_days / lead_time_mean_days`) | Lead-time variability (normalized) |
| `upstream_single_source_ratio` | `FLOAT` | No | `0.0` to `1.0` (share of *incoming* `(component_id)` edges that are single-sourced; `0.0` for Tier 3) | Single-source dependency (supplier's own exposure) |
| `outgoing_single_source_share` | `FLOAT` | No | `0.0` to `1.0` (share of *outgoing* edges where downstream buyer has no backup) | Single-source criticality (downstream blast radius) |
| `dependent_downstream_count` | `INTEGER` | No | `>= 1` (static across `period_index 1..12` in v1) | Graph out-degree (downstream reachability pressure) |
| `inventory_coverage_days` | `FLOAT` | No | `2.0` to `90.0` | Inventory coverage |
| `prior_disruption_count_2q` | `INTEGER` | No | `0` to `6` (distinct events overlapping `t-1` or `t`) | Recent disruption history |
| `data_origin` | `TEXT` | No | Constant `"synthetic"` | Provenance tag |
| `is_synthetic` | `BOOLEAN` | No | Constant `true` | Synthetic flag |

### 3.10 `disruption_events` (Historical Synthetic Disruptions & Scenario Types)

Records synthetic disruption events across the 12 quarters and defines the 5 core scenario archetypes used by the cascading failure simulator.

| Field Name | Type | Nullable | Constraints / Allowed Values | Description |
| --- | --- | --- | --- | --- |
| `event_id` | `TEXT` | No | PK, format `DIS-0001`..`DIS-0090` | Unique event identifier |
| `scenario_type` | `TEXT` | No | `supplier_shutdown`, `transportation_disruption`, `natural_disaster`, `geopolitical_disruption`, `component_shortage` | Core disruption archetype |
| `period_id` | `TEXT` | No | `2024-Q1` .. `2026-Q4` | Start quarter of the disruption |
| `period_index` | `INTEGER` | No | `1` to `12` | Monotonic quarter index matching `start_date` |
| `start_date` | `DATE` | No | ISO-8601 `YYYY-MM-DD` | Synthetic event start date |
| `end_date` | `DATE` | No | ISO-8601 `YYYY-MM-DD` (`start_date + duration_days`) | Synthetic event end date (used for multi-quarter overlap checks) |
| `duration_days` | `INTEGER` | No | `3` to `180` | Active disruption duration |
| `severity_level` | `INTEGER` | No | `1` (Minor) to `5` (Catastrophic) | Discrete severity rating |
| `capacity_loss_pct` | `FLOAT` | No | `5.0` to `100.0` | Effective output/throughput loss at source |
| `lead_time_delay_days` | `INTEGER` | No | `0` to `90` | Added transit or recovery delay |
| `scope_type` | `TEXT` | No | `NODE`, `LOCATION`, `CORRIDOR`, `COMPONENT` | Primary blast-radius selector |
| `affected_supplier_id` | `TEXT` | Yes | FK → `suppliers.supplier_id` | Populated iff `scope_type = "NODE"` |
| `affected_location_id` | `TEXT` | Yes | FK → `locations.location_id` | Populated iff `scope_type = "LOCATION"` |
| `affected_corridor_group` | `TEXT` | Yes | Controlled vocab matching `locations.trade_corridor_group` | Populated iff `scope_type = "CORRIDOR"` (not a SQL FK) |
| `affected_component_id` | `TEXT` | Yes | FK → `components.component_id` | Populated iff `scope_type = "COMPONENT"` |
| `recovery_shape` | `TEXT` | No | `STEP`, `LINEAR`, `EXPONENTIAL` | Recovery curve for simulation engine |
| `description` | `TEXT` | No | Synthetic narrative ending with `[SYN]` | Human-readable scenario summary |
| `data_origin` | `TEXT` | No | Constant `"synthetic"` | Provenance tag |
| `is_synthetic` | `BOOLEAN` | No | Constant `true` | Synthetic flag |

**Integrity & resolution rules:**
- **Scope exclusivity:** Exactly one of `affected_supplier_id`, `affected_location_id`, `affected_corridor_group`, or `affected_component_id` MUST be non-null, matching `scope_type`.
- **Multi-quarter overlap semantics:** An event counts as active for supplier `i` in quarter `q` if `[start_date, end_date]` overlaps quarter `q`'s calendar bounds `[q_start, q_end]` AND supplier `i` falls within the resolved blast radius (`NODE` → exact `supplier_id`; `LOCATION` → all suppliers with `primary_location_id == affected_location_id`; `CORRIDOR` → all upstream suppliers on edges with `corridor_group == affected_corridor_group`; `COMPONENT` → all upstream suppliers supplying `affected_component_id`).

### 3.11 `supplier_risk_labels` (ML Prediction Target Table)

Stores supervised classification labels generated strictly from **future period `t + 1`** outcomes, paired with feature period `t`. Quarter `2026-Q4` (`period_index = 12`) has no label row because `t + 1` is unobserved—it is reserved for forward inference demonstrations.

| Field Name | Type | Nullable | Constraints / Allowed Values | Description |
| --- | --- | --- | --- | --- |
| `label_id` | `TEXT` | No | PK, format `LBL-0001`..`LBL-1320` | Unique label identifier |
| `supplier_id` | `TEXT` | No | FK → `suppliers.supplier_id` | Entity key |
| `feature_period_id` | `TEXT` | No | `2024-Q1` .. `2026-Q3` | Quarter of input features (`t`) |
| `feature_period_index` | `INTEGER` | No | `1` to `11` | Ordered feature period |
| `target_period_id` | `TEXT` | No | `2024-Q2` .. `2026-Q4` | Quarter of observed outcome (`t + 1`) |
| `target_period_index` | `INTEGER` | No | `2` to `12` | Ordered target period (`feature_period_index + 1`) |
| `future_disruption_occurred` | `BOOLEAN` | No | `true`/`false` | Did a severity ≥ 2 disruption hit this supplier in `t + 1`? (**Audit only — NOT a feature**) |
| `future_otd_drop_severe` | `BOOLEAN` | No | `true`/`false` | Did OTD drop below `82%` in `t + 1`? (**Audit only — NOT a feature**) |
| `future_lead_time_spike` | `BOOLEAN` | No | `true`/`false` | Did `lead_time_cv` exceed `0.28` in `t + 1`? (**Audit only — NOT a feature**) |
| `high_risk_next_period` | `INTEGER` | No | `0` or `1` | **Primary binary ML target (`y`)** |
| `risk_label_tier` | `TEXT` | No | `LOW`, `MEDIUM`, `HIGH` | Optional 3-class target (**never use alongside `high_risk_next_period` as a feature**) |
| `generation_latent_prob` | `FLOAT` | No | `0.0` to `1.0` | Internal synthetic sampling probability (**audit/diagnostics only — FORBIDDEN as ML feature**) |
| `data_origin` | `TEXT` | No | Constant `"synthetic"` | Provenance tag |
| `is_synthetic` | `BOOLEAN` | No | Constant `true` | Synthetic flag |

---

## 4. NetworkX Directed Graph Mapping

The backend network analysis and cascading failure simulation modules (`backend/simulations/`) MUST use **`nx.MultiDiGraph()`** as the canonical, lossless directed supply-chain graph—because a plain `nx.DiGraph` allows only one edge per `(u, v)` pair and would **silently overwrite** relationships whenever a supplier provides multiple components to the same buyer or a manufacturer consumes multiple Tier 1 components for the same final product.

### Node Mapping

| Source Table | Node ID | `node_type` Attribute | Key Node Attributes |
| --- | --- | --- | --- |
| `suppliers` | `supplier_id` (`SUP-xxx`) | `"supplier"` | `tier` (1/2/3), `location_id`, `region_code`, `specialty_category`, `max_monthly_capacity_units`, `latest_risk_indicators` |
| `manufacturers` | `manufacturer_id` (`MFG-xxx`) | `"manufacturer"` | `tier` (0 / `"MFG"`), `location_id`, `region_code`, `facility_type`, `max_monthly_output_units`, `safety_stock_days` |
| `products` | `product_id` (`PRD-xxx`) | `"product"` | `product_line`, `unit_price_usd`, `monthly_demand_units`, `revenue_criticality_weight` |

### Edge Mapping in `nx.MultiDiGraph` (Direction: Upstream → Downstream)

| Source Table | Edge `(u, v, key)` | `edge_type` Attribute | Key Edge Attributes |
| --- | --- | --- | --- |
| `supply_dependencies` (`SUPPLIER`) | `(upstream_supplier_id, downstream_supplier_id, dependency_id)` | `"supplies_supplier"` | `dependency_id`, `component_id`, `edge_tier_transition`, `volume_share_pct`, `contracted_lead_time_days`, `transport_mode`, `corridor_group`, `is_single_source`, `annual_spend_usd_k` |
| `supply_dependencies` (`MANUFACTURER`) | `(upstream_supplier_id, downstream_manufacturer_id, dependency_id)` | `"supplies_manufacturer"` | Same attributes as above |
| `product_bom` | `(manufacturer_id, product_id, bom_id)` | `"produces_product"` | `bom_id`, `component_id`, `units_per_product`, `is_mandatory` |

### Projection Rule When a Simple `nx.DiGraph` Is Needed

When a specific graph algorithm (e.g., certain centrality or flow implementations) requires a simple `nx.DiGraph`, project from the canonical `nx.MultiDiGraph` explicitly—**never** by calling `add_edge` repeatedly:
- Combine parallel `(u, v)` edges into a single aggregated edge storing:
  - `components`: list of `component_id` values
  - `edge_keys`: list of `dependency_id` (or `bom_id`) values
  - `total_annual_spend_usd_k`: sum of parallel edge spend
  - `max_contracted_lead_time_days`: max parallel lead time
  - `any_single_source`: logical OR across parallel edges
- Keep the canonical `nx.MultiDiGraph` for all cascading failure simulations, component-scoped shortages, and BOM path tracing.

### Structural Properties Guaranteed for NetworkX

- **Strictly Acyclic (DAG):** Edges only flow downward (`Tier 3 → Tier 2 → Tier 1 → Manufacturer → Product`). Cycle check (`nx.is_directed_acyclic_graph(G)`) is a mandatory validation rule.
- **No Isolated Nodes:** Every supplier has at least one outgoing edge; every manufacturer has at least two incoming Tier 1 edges and at least one outgoing product edge; every product has at least one incoming manufacturer edge.
- **Single-Point-of-Failure (SPOF) Signal:** Approximately **25–30%** of `supply_dependencies` edges are intentionally generated with `is_single_source = true` (`volume_share_pct == 100.0`, sole active supplier for `(downstream_entity, component_id)`), giving centrality, cut-node, and cascading failure analyses clear, realistic vulnerabilities to surface.
- **Multi-Path Redundancy:** Remaining edges share demand across 2–3 suppliers (e.g., 60%/40% or 50%/30%/20%) so mitigation and dual-sourcing comparisons are meaningful.

---

## 5. Disruption Scenario Archetypes

All five required scenario types are represented both in historical `disruption_events` and as parameterized simulation triggers:

| `scenario_type` | Primary `scope_type` | Typical Severity | Capacity Loss | Lead-Time Impact | Typical Duration | Propagation Behavior |
| --- | --- | --- | --- | --- | --- | --- |
| `supplier_shutdown` | `NODE` | 3–5 | 70%–100% | +21 to +90 days | 14–120 days | Halts outgoing edges of target supplier; downstream inventory buffers absorb briefly before cascading |
| `transportation_disruption` | `CORRIDOR` | 2–4 | 20%–65% | +10 to +45 days | 7–60 days | Delays all `supply_dependencies` edges using the affected `corridor_group` (especially `SEA`/`MULTIMODAL`) |
| `natural_disaster` | `LOCATION` | 3–5 | 50%–100% | +14 to +75 days | 10–90 days | Simultaneously degrades all suppliers and manufacturers anchored at the affected `location_id` |
| `geopolitical_disruption` | `LOCATION` / `CORRIDOR` | 2–5 | 25%–80% | +14 to +90 days | 30–180 days | Elevates `geopolitical_exposure_score`, adds customs/tariff delays, and restricts regional routing |
| `component_shortage` | `COMPONENT` | 2–4 | 30%–75% | +15 to +60 days | 21–120 days | Throttles supply capacity across all suppliers producing the affected `component_id` |

---

## 6. ML Risk Prediction Target & Leakage Prevention

### 6.1 Definition of a High-Risk Supplier

A supplier `i` is labeled **high risk for the next period** (`high_risk_next_period = 1` at feature period `t`) if **at least one** severe operational failure signal is realized in the **next quarter (`t + 1`)**:

1. **Direct disruption hit:** Overlapped by an active synthetic disruption event with `severity_level >= 2` in period `t + 1`, **OR**
2. **Severe delivery breakdown:** Next-period `on_time_delivery_rate_pct < 82.0%`, **OR**
3. **Acute lead-time instability:** Next-period `lead_time_cv > 0.28`.

*(The optional 3-class `risk_label_tier` assigns `HIGH` if `high_risk_next_period = 1` with `severity_level >= 3` or `>= 2` triggered criteria; `MEDIUM` if `high_risk_next_period = 1` with exactly `1` minor criterion (`severity_level == 2` only, or single KPI breach) or `high_risk_next_period = 0` with borderline `on_time_delivery_rate_pct` in `[82.0, 88.0)`; otherwise `LOW`.)*

### 6.2 How Synthetic Risk Labels Are Generated (No Arbitrary or Trivial Labels)

Instead of randomly assigning labels or hard-coding a deterministic `if/else` rule on period `t` features (which would let a trivial tree hit 100% fake accuracy), the generator uses a **two-stage stochastic hazard process**:

1. **Compute a latent hazard probability `p(i, t → t+1)`** using a logistic function over standardized **lagged period `t` indicators** plus exogenous regional/corridor risk and an unobserved supplier random effect:

$$p_{i, t \to t+1} = \sigma\Big(\beta_0 + \beta_1 \text{fin}_{i,t} + \beta_2 \text{geo}_{i,t} + \beta_3 \text{otd}_{i,t} + \beta_4 \text{qual}_{i,t} + \beta_5 \text{util}_{i,t} + \beta_6 \text{ltcv}_{i,t} + \beta_7 \text{single}_{i,t} + \beta_8 \text{inv}_{i,t} + \beta_9 \text{hist}_{i,t} + \gamma_i + \varepsilon_{i,t+1}\Big)$$

   Where:
   - $\gamma_i \sim \mathcal{N}(0, 0.35)$ is an unobserved supplier-specific frailty term.
   - $\varepsilon_{i,t+1} \sim \mathcal{N}(0, 0.55)$ is an unexpected next-period shock (simulating unpredictable real-world variance).
   - $\beta_0$ (intercept) is calibrated to yield an approximate **22%–30% positive class rate** (`high_risk_next_period = 1`).
   - All coefficients $\beta_1 \dots \beta_9$ carry **balanced, non-dominant magnitudes** so risk emerges from combinations of financial stress, utilization, lead-time variance, single-source exposure, inventory coverage, and regional/geopolitical exposure—not a single feature.
2. **Realize `t + 1` outcomes consistently while avoiding AR(1) triviality:**
   - When a disruption event or severe shock is sampled from `p(i, t → t+1)`, the next-period KPIs (`on_time_delivery_rate_pct`, `lead_time_cv`, `capacity_utilization_pct`, `inventory_coverage_days`) in `risk_indicators_history` for `t + 1` and the corresponding `disruption_events` row are updated coherently so **table histories and labels agree without leaking `t + 1` into `t`**.
   - **Anti-triviality constraint:** AR(1) persistence alone MUST NOT lock already-weak suppliers permanently past the `82%` OTD or `0.28` CV threshold; shock/recovery variance is tuned so no single feature at period `t` exceeds `ROC-AUC = 0.85` alone against `high_risk_next_period`.

### 6.3 Model Feature Matrix vs. Excluded & Target Fields

| Category | Fields | Role in scikit-learn Pipeline |
| --- | --- | --- |
| **Numeric Risk Features (`X`)** *(from `risk_indicators_history` at `t` + static `suppliers`/`locations`)* | `financial_stability_score`, `debt_to_equity_ratio`, `geopolitical_exposure_score`, `geographic_risk_score`, `on_time_delivery_rate_pct`, `order_fill_rate_pct`, `defect_rate_ppm`, `quality_audit_score`, `capacity_utilization_pct`, `lead_time_mean_days`, `lead_time_std_days`, `lead_time_cv`, `upstream_single_source_ratio`, `outgoing_single_source_share`, `dependent_downstream_count`, `inventory_coverage_days`, `prior_disruption_count_2q`, `years_operating`, `certifications_count`, `max_monthly_capacity_units`, `is_critical_tier`, `natural_disaster_risk_index`, `port_congestion_baseline`, `infrastructure_quality_score` | Continuous / ordinal / boolean features (impute if ever missing, scale via `StandardScaler` inside a `Pipeline` for linear/SVM models; unscaled OK for tree models) |
| **Categorical Features (`X`)** *(static `suppliers`/`locations`)* | `tier`, `specialty_category`, `company_size_band`, `region_code`, `trade_corridor_group` | Encode via `OneHotEncoder(handle_unknown="ignore")` inside `ColumnTransformer` |
| **Primary Target (`y`)** | `supplier_risk_labels.high_risk_next_period` (`0` / `1`) | Binary classification target |
| **Optional Secondary Target** | `supplier_risk_labels.risk_label_tier` (`LOW`/`MEDIUM`/`HIGH`) | Multi-class classification experiment (never used as feature for `high_risk_next_period`) |
| **FORBIDDEN (Data Leakage)** | `future_disruption_occurred`, `future_otd_drop_severe`, `future_lead_time_spike`, `generation_latent_prob`, any `risk_indicators_history` row from `period_index > t`, any `disruption_events` row from `period_index > t`, any downstream simulation output | **Must be strictly excluded from `X`** |
| **Identifiers & Metadata (Excluded from `X`)** | `supplier_id`, `supplier_name`, `record_id`, `label_id`, `period_id`, `feature_period_id`, `target_period_id`, `primary_location_id`, `data_origin`, `is_synthetic` | Used only for joins, grouping, tracking, and UI provenance labels |

### 6.4 Recommended Temporal Train / Validation / Test Split

To mirror real-world forecasting and prevent temporal leakage:

- **Train set:** `feature_period_index` `1..7` (`2024-Q1` → `2025-Q3`, target quarters `2024-Q2` → `2025-Q4`) — **840 rows**
- **Validation set:** `feature_period_index` `8..9` (`2025-Q4` → `2026-Q1`, target quarters `2026-Q1` → `2026-Q2`) — **240 rows**
- **Test set:** `feature_period_index` `10..11` (`2026-Q2` → `2026-Q3`, target quarters `2026-Q3` → `2026-Q4`) — **240 rows**
- **Forward Inference Snapshot (Unlabeled):** `period_index = 12` (`2026-Q4`) — **120 rows** (scores displayed in the live demo dashboard)

> **Temporal causality note (boundary quarter):** `feature_period_index` sets are strictly disjoint. At the boundary between Train and Validation, `2025-Q4` (`period_index = 8`) is the **target** of the final training pair (`7 → 8`) and the **feature** of the first validation pair (`8 → 9`). This is **causally valid** for walk-forward forecasting (model trained after `2025-Q4` closes, then predicting `2026-Q1` forward), and likewise for Test (after `2026-Q2` closes). If stricter zero-touch evaluation is desired during hyperparameter tuning, drop boundary pair `7 → 8` (1-quarter embargo) during tuning and refit on all `1..9` before scoring Test.
>
> **Preprocessing rule:** Fit all scalers, encoders, and imputation transformers strictly on the **Train** split inside a scikit-learn `Pipeline`. Report precision, recall, F1, ROC-AUC, and PR-AUC strictly from actual evaluation runs—never fabricate accuracy targets.

---

## 7. Data Generation Plan

When approved to generate data (next phase, under `backend/data/synthetic/`), a single deterministic Python generator script will run with a fixed random seed (e.g., `SEED = 42`):

### Step-by-Step Generation Order

1. **`locations` (25 rows):** Seed macro regions with distinct geopolitical/natural-disaster/port-congestion archetypes (e.g., high-tech/high-congestion hubs, low-cost/higher-hazard hubs, higher-cost/low-risk hubs).
2. **`components` (60 rows):** Generate 24 Tier 3 raw/base materials, 22 Tier 2 sub-assemblies, and 14 Tier 1 integrated modules with realistic cost and lead-time distributions increasing in complexity toward Tier 1.
3. **`suppliers` (120 rows):** Sample 45 Tier 3, 45 Tier 2, and 30 Tier 1 suppliers; assign locations with moderate regional clustering (to make regional natural disasters and geopolitical shocks realistically correlated).
4. **`manufacturers` (12 rows) & `products` (10 rows):** Distribute plants across major consumer regions and define finished product demand/value weights.
5. **`supply_dependencies` (~320 edges):**
   - Connect `Tier 3 → Tier 2`, `Tier 2 → Tier 1`, and `Tier 1 → Manufacturer` strictly matching component tiers and ensuring every node is connected.
   - Deliberately enforce ~25–30% single-source dependencies (`volume_share_pct = 100%`) and remaining dual/multi-source splits summing to `100%` per `(downstream_entity, component_id)`.
6. **`product_bom` (~55 rows):** Map each manufacturer and its incoming Tier 1 components to 2–3 final products.
7. **`alternative_suppliers` (~180 rows):** For every single-source or critical dependency, select 1–2 candidate suppliers from the same tier & specialty; sample compatibility, spare capacity, cost delta, distance, `same_region_as_primary`, and lead-time attributes with realistic trade-offs (e.g., low-cost same-region backup vs. higher-cost diversified-region backup).
8. **`risk_indicators_history` (1,440 rows) & `disruption_events` (~90 rows):**
   - Simulate quarters `1..12` sequentially using an AR(1) mean-reverting process around each supplier's baseline profile so supplier KPIs evolve smoothly over time.
   - Apply correlation rules (e.g., higher `capacity_utilization_pct` slightly raises `lead_time_std_days` and `defect_rate_ppm`; weaker `financial_stability_score` correlates with lower `inventory_coverage_days`).
   - Draw next-period shocks and `disruption_events` from the stochastic hazard model in Section 6.2; propagate event effects into the `t + 1` indicator row so historical KPIs match historical events.
9. **`supplier_risk_labels` (1,320 rows):** Derive target labels for `feature_period_index` `1..11` strictly from observed `t + 1` outcomes.

### Key Synthetic Distribution Guidelines

- `financial_stability_score`: Truncated normal `N(68, 16)` clipped to `[15, 98]`
- `on_time_delivery_rate_pct`: Beta/shifted distribution centered ~`91%`, left-skewed tail down to `45%` during disruptions
- `capacity_utilization_pct`: Truncated normal `N(78, 11)` clipped to `[35, 99.5]`
- `inventory_coverage_days`: Log-normal centered ~`24` days clipped to `[2, 90]`
- `defect_rate_ppm`: Log-normal centered ~`650` ppm clipped to `[50, 15000]`
- `lead_time_cv`: Derived directly from `lead_time_std_days / lead_time_mean_days`
- Positive target class balance (`high_risk_next_period = 1`): Tuned to **22%–30%** overall across `supplier_risk_labels`

---

## 8. Data Validation Checks (Pre-ML & Pre-API Gate)

Before loading generated CSVs into SQLite or running ML/simulations, the validation script must pass all checks below:

1. **Provenance Check:** 100% of rows across all 11 tables have `data_origin == "synthetic"` and `is_synthetic == True`.
2. **Schema & Null Check:** Exact column names, data types, non-null primary keys, and zero unexpected `NaN`/`inf` values.
3. **Referential Integrity:** Every foreign key (`location_id`, `supplier_id`, `manufacturer_id`, `component_id`, `product_id`) resolves to an existing parent key.
4. **Exclusive Downstream / Scope Edge Rules & Uniqueness:**
   - In `supply_dependencies`, every row populates exactly one of `downstream_supplier_id` or `downstream_manufacturer_id`; composite edge keys are unique; tier transitions match supplier & component tiers.
   - In `disruption_events`, every row populates exactly one of the 4 `affected_*` columns matching `scope_type`, and `end_date == start_date + duration_days`.
   - In `product_bom`, every `(manufacturer_id, component_id)` MUST have an incoming Tier 1 edge in `supply_dependencies` (no broken dependency paths).
   - In `alternative_suppliers`, `(primary_supplier_id, component_id)` exists in `supply_dependencies`, `candidate_location_id == suppliers[candidate_supplier_id].primary_location_id`, `same_region_as_primary` matches region codes, and `max_available_monthly_units <= round(candidate.max_monthly_capacity_units * spare_capacity_pct / 100)`.
5. **NetworkX MultiDiGraph DAG & Lossless Edge Check:** `nx.is_directed_acyclic_graph(G)` returns `True` with zero self-loops, zero isolated nodes, and `G.number_of_edges() == len(supply_dependencies) + len(product_bom)` (confirming zero silently overwritten parallel edges).
6. **Demand Share Conservation:** For every `(downstream_entity_id, component_id)` in `supply_dependencies`, `volume_share_pct` sums to `100.0` (tolerance `±0.5`), and `is_single_source == True` iff count of active suppliers for that pair is `1`.
7. **Domain Bounds Check:** All percentages within `[0, 100]`, scores within documented bounds, dates valid ISO-8601, and `expedited_lead_time_days <= estimated_lead_time_days` in `alternative_suppliers`.
8. **Temporal Alignment Check:** In `supplier_risk_labels`, `target_period_index == feature_period_index + 1` for every row, and `2026-Q4` (`period_index = 12`) has zero label rows.
9. **Class Balance & Anti-Triviality Check:** Positive rate of `high_risk_next_period` falls within `[0.18, 0.35]` in Train, Validation, and Test splits (no degenerate single-class split; actual counts reported per split). Single-feature ROC-AUC check verifies **no individual feature at period `t` alone exceeds `0.85`** against `high_risk_next_period`.
10. **Leakage Audit:** Automated feature-list assertion verifies zero forbidden columns (`future_*`, `generation_latent_prob`, `period_index > t`, IDs, metadata) enter the ML feature matrix `X`.
11. **Reproducibility Check:** Running the generator twice with the same seed produces byte-identical CSVs/checksums.

---

## 9. Summary of Artifacts & Next Steps

- **Created now:** `docs/dataset-schema.md` (this specification only).
- **Not modified / not executed:** No datasets generated, no ML models trained, no dependencies installed, and no frontend or backend code altered.
- **Recommended next step:** Team review of this schema alongside [api-contract.md](api-contract.md), then implement the deterministic generator + validation script under `backend/data/synthetic/` and load the validated tables into SQLite.
