"""Configuration, constants, controlled vocabularies, and schema definitions.

All generated data is 100% synthetic and does not represent real companies.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

DEFAULT_SEED = 42

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUTPUT_DIR = REPO_ROOT / "backend" / "data" / "synthetic"

DATA_ORIGIN = "synthetic"
IS_SYNTHETIC = True

# Controlled vocabularies
REGION_CODES = (
    "EAST_ASIA",
    "SOUTH_ASIA",
    "SE_ASIA",
    "EUROPE",
    "NORTH_AMERICA",
    "LATAM",
    "MENA",
)

TRADE_CORRIDOR_GROUPS = (
    "PACIFIC",
    "MALACCA",
    "SUEZ",
    "TRANSATLANTIC",
    "INTRA_EU",
    "AMERICAS",
)

SPECIALTY_CATEGORIES = (
    "RAW_MATERIAL",
    "SEMICONDUCTOR",
    "ELECTRONICS",
    "MECHANICAL",
    "ENERGY_MODULE",
    "ASSEMBLY",
)

COMPANY_SIZE_BANDS = ("SMALL", "MEDIUM", "LARGE")
FACILITY_TYPES = ("FINAL_ASSEMBLY", "INTEGRATION_HUB", "REGIONAL_PLANT")
CRITICALITY_LEVELS = ("LOW", "MEDIUM", "HIGH", "CRITICAL")
PRODUCT_LINES = (
    "ROBOTICS",
    "ENERGY_GRID",
    "DIAGNOSTICS",
    "AUTONOMOUS_SENSING",
    "INDUSTRIAL_CONTROL",
)
TRANSPORT_MODES = ("SEA", "AIR", "RAIL", "TRUCK", "MULTIMODAL")
QUALIFICATION_STATUSES = ("PRE_QUALIFIED", "IN_REVIEW", "UNQUALIFIED")
SCENARIO_TYPES = (
    "supplier_shutdown",
    "transportation_disruption",
    "natural_disaster",
    "geopolitical_disruption",
    "component_shortage",
)
SCOPE_TYPES = ("NODE", "LOCATION", "CORRIDOR", "COMPONENT")
RECOVERY_SHAPES = ("STEP", "LINEAR", "EXPONENTIAL")
RISK_LABEL_TIERS = ("LOW", "MEDIUM", "HIGH")
EDGE_TIER_TRANSITIONS = ("T3_TO_T2", "T2_TO_T1", "T1_TO_MFG")
DOWNSTREAM_ENTITY_TYPES = ("SUPPLIER", "MANUFACTURER")

# Expected entity counts
EXPECTED_COUNTS = {
    "locations": 25,
    "suppliers": 120,
    "manufacturers": 12,
    "components": 60,
    "products": 10,
    "risk_indicators_history": 1440,
    "supplier_risk_labels": 1320,
}

# Approximate target counts for variable-count tables
APPROX_RANGES = {
    "supply_dependencies": (280, 360),
    "product_bom": (45, 70),
    "alternative_suppliers": (150, 220),
    "disruption_events": (75, 115),
}

# 12 quarterly periods: 2024-Q1 .. 2026-Q4
QUARTERS: list[dict[str, object]] = [
    {"period_index": 1, "period_id": "2024-Q1", "start": date(2024, 1, 1), "end": date(2024, 3, 31)},
    {"period_index": 2, "period_id": "2024-Q2", "start": date(2024, 4, 1), "end": date(2024, 6, 30)},
    {"period_index": 3, "period_id": "2024-Q3", "start": date(2024, 7, 1), "end": date(2024, 9, 30)},
    {"period_index": 4, "period_id": "2024-Q4", "start": date(2024, 10, 1), "end": date(2024, 12, 31)},
    {"period_index": 5, "period_id": "2025-Q1", "start": date(2025, 1, 1), "end": date(2025, 3, 31)},
    {"period_index": 6, "period_id": "2025-Q2", "start": date(2025, 4, 1), "end": date(2025, 6, 30)},
    {"period_index": 7, "period_id": "2025-Q3", "start": date(2025, 7, 1), "end": date(2025, 9, 30)},
    {"period_index": 8, "period_id": "2025-Q4", "start": date(2025, 10, 1), "end": date(2025, 12, 31)},
    {"period_index": 9, "period_id": "2026-Q1", "start": date(2026, 1, 1), "end": date(2026, 3, 31)},
    {"period_index": 10, "period_id": "2026-Q2", "start": date(2026, 4, 1), "end": date(2026, 6, 30)},
    {"period_index": 11, "period_id": "2026-Q3", "start": date(2026, 7, 1), "end": date(2026, 9, 30)},
    {"period_index": 12, "period_id": "2026-Q4", "start": date(2026, 10, 1), "end": date(2026, 12, 31)},
]

QUARTER_BY_INDEX = {int(q["period_index"]): q for q in QUARTERS}
QUARTER_BY_ID = {str(q["period_id"]): q for q in QUARTERS}

# Temporal ML split definitions (by feature_period_index)
TRAIN_FEATURE_PERIODS = tuple(range(1, 8))   # 2024-Q1 .. 2025-Q3 (840 rows)
VAL_FEATURE_PERIODS = (8, 9)                 # 2025-Q4 .. 2026-Q1 (240 rows)
TEST_FEATURE_PERIODS = (10, 11)              # 2026-Q2 .. 2026-Q3 (240 rows)
INFERENCE_PERIOD = 12                        # 2026-Q4 (120 rows, unlabeled)

# Feature & leakage governance (matches docs/dataset-schema.md Section 6.3)
ML_NUMERIC_FEATURES = (
    "financial_stability_score",
    "debt_to_equity_ratio",
    "geopolitical_exposure_score",
    "geographic_risk_score",
    "on_time_delivery_rate_pct",
    "order_fill_rate_pct",
    "defect_rate_ppm",
    "quality_audit_score",
    "capacity_utilization_pct",
    "lead_time_mean_days",
    "lead_time_std_days",
    "lead_time_cv",
    "upstream_single_source_ratio",
    "outgoing_single_source_share",
    "dependent_downstream_count",
    "inventory_coverage_days",
    "prior_disruption_count_2q",
    "years_operating",
    "certifications_count",
    "max_monthly_capacity_units",
    "is_critical_tier",
    "natural_disaster_risk_index",
    "port_congestion_baseline",
    "infrastructure_quality_score",
)

ML_CATEGORICAL_FEATURES = (
    "tier",
    "specialty_category",
    "company_size_band",
    "region_code",
    "trade_corridor_group",
)

FORBIDDEN_LEAKAGE_FIELDS = frozenset({
    "future_disruption_occurred",
    "future_otd_drop_severe",
    "future_lead_time_spike",
    "generation_latent_prob",
    "high_risk_next_period",
    "risk_label_tier",
})

METADATA_EXCLUDED_FIELDS = frozenset({
    "supplier_id",
    "supplier_name",
    "record_id",
    "label_id",
    "period_id",
    "feature_period_id",
    "target_period_id",
    "primary_location_id",
    "data_origin",
    "is_synthetic",
})

# Exact CSV column order for all 11 tables
TABLE_COLUMNS: dict[str, tuple[str, ...]] = {
    "locations": (
        "location_id",
        "hub_name",
        "region_code",
        "country_code",
        "latitude",
        "longitude",
        "geopolitical_risk_index",
        "natural_disaster_risk_index",
        "port_congestion_baseline",
        "infrastructure_quality_score",
        "trade_corridor_group",
        "data_origin",
        "is_synthetic",
    ),
    "suppliers": (
        "supplier_id",
        "supplier_name",
        "tier",
        "primary_location_id",
        "specialty_category",
        "company_size_band",
        "years_operating",
        "max_monthly_capacity_units",
        "annual_revenue_band_usd_m",
        "certifications_count",
        "is_critical_tier",
        "data_origin",
        "is_synthetic",
    ),
    "manufacturers": (
        "manufacturer_id",
        "manufacturer_name",
        "location_id",
        "facility_type",
        "max_monthly_output_units",
        "baseline_utilization_pct",
        "safety_stock_days",
        "data_origin",
        "is_synthetic",
    ),
    "components": (
        "component_id",
        "component_name",
        "component_tier",
        "category",
        "unit_cost_usd",
        "criticality_level",
        "substitutability_score",
        "standard_lead_time_days",
        "requires_specialized_tooling",
        "data_origin",
        "is_synthetic",
    ),
    "products": (
        "product_id",
        "product_name",
        "product_line",
        "unit_price_usd",
        "monthly_demand_units",
        "revenue_criticality_weight",
        "data_origin",
        "is_synthetic",
    ),
    "supply_dependencies": (
        "dependency_id",
        "upstream_supplier_id",
        "downstream_entity_type",
        "downstream_supplier_id",
        "downstream_manufacturer_id",
        "component_id",
        "edge_tier_transition",
        "volume_share_pct",
        "contracted_lead_time_days",
        "transport_mode",
        "corridor_group",
        "is_single_source",
        "annual_spend_usd_k",
        "data_origin",
        "is_synthetic",
    ),
    "product_bom": (
        "bom_id",
        "manufacturer_id",
        "component_id",
        "product_id",
        "units_per_product",
        "is_mandatory",
        "data_origin",
        "is_synthetic",
    ),
    "alternative_suppliers": (
        "alt_id",
        "primary_supplier_id",
        "candidate_supplier_id",
        "component_id",
        "technical_compatibility_score",
        "qualification_status",
        "switching_lead_time_days",
        "switching_cost_usd_k",
        "spare_capacity_pct",
        "max_available_monthly_units",
        "unit_cost_delta_pct",
        "candidate_location_id",
        "same_region_as_primary",
        "distance_from_primary_km",
        "estimated_lead_time_days",
        "expedited_lead_time_days",
        "historical_reliability_pct",
        "data_origin",
        "is_synthetic",
    ),
    "risk_indicators_history": (
        "record_id",
        "supplier_id",
        "period_id",
        "period_index",
        "financial_stability_score",
        "debt_to_equity_ratio",
        "geopolitical_exposure_score",
        "geographic_risk_score",
        "on_time_delivery_rate_pct",
        "order_fill_rate_pct",
        "defect_rate_ppm",
        "quality_audit_score",
        "capacity_utilization_pct",
        "lead_time_mean_days",
        "lead_time_std_days",
        "lead_time_cv",
        "upstream_single_source_ratio",
        "outgoing_single_source_share",
        "dependent_downstream_count",
        "inventory_coverage_days",
        "prior_disruption_count_2q",
        "data_origin",
        "is_synthetic",
    ),
    "disruption_events": (
        "event_id",
        "scenario_type",
        "period_id",
        "period_index",
        "start_date",
        "end_date",
        "duration_days",
        "severity_level",
        "capacity_loss_pct",
        "lead_time_delay_days",
        "scope_type",
        "affected_supplier_id",
        "affected_location_id",
        "affected_corridor_group",
        "affected_component_id",
        "recovery_shape",
        "description",
        "data_origin",
        "is_synthetic",
    ),
    "supplier_risk_labels": (
        "label_id",
        "supplier_id",
        "feature_period_id",
        "feature_period_index",
        "target_period_id",
        "target_period_index",
        "future_disruption_occurred",
        "future_otd_drop_severe",
        "future_lead_time_spike",
        "high_risk_next_period",
        "risk_label_tier",
        "generation_latent_prob",
        "data_origin",
        "is_synthetic",
    ),
}
