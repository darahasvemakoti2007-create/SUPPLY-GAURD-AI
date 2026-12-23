/**
 * Domain TypeScript interfaces matching live FastAPI responses verbatim.
 * Verified against:
 *  - backend/app/services/graph_service.py
 *  - backend/app/services/geographic_service.py
 */

export interface NetworkEntityCounts {
  supplier: number
  manufacturer: number
  product: number
}

export interface NetworkTierDistribution {
  tier_1: number
  tier_2: number
  tier_3: number
}

export interface NetworkEdgeTypeCounts {
  supplies_supplier?: number
  supplies_manufacturer?: number
  produces_product?: number
  [key: string]: number | undefined
}

export interface NetworkSummary {
  node_count: number
  edge_count: number
  entity_counts: NetworkEntityCounts
  tier_distribution: NetworkTierDistribution
  edge_type_counts: NetworkEdgeTypeCounts
  parallel_edge_pairs: number
  single_source_edge_count: number
  single_source_edge_pct: number
  is_dag: boolean
  self_loop_count: number
  isolated_node_count: number
  isolated_nodes: string[]
  weakly_connected_components: number
  graph_type: string
  data_origin: string
  is_synthetic: boolean
}

export interface GeographicSummary {
  total_locations: number
  active_locations: number
  unused_location_ids: string[]
  valid_coordinate_locations: number
  invalid_coordinate_locations: number
  total_suppliers: number
  high_risk_location_suppliers: number
  total_manufacturers: number
  total_regions: number
  top_region_by_supplier_count: string | null
  top_region_share_pct: number
  regional_concentration_hhi: number
  dependency_count_by_corridor: Record<string, number>
  methodology_note: string
  data_origin: string
  is_synthetic: boolean
}

export interface SupplierCriticality {
  supplier_id: string
  supplier_name: string | null
  tier: number | null
  location_id: string | null
  region_code: string | null
  criticality_score: number
  criticality_score_100: number
  downstream_reachability: number
  downstream_reachability_norm: number
  betweenness_centrality: number
  betweenness_centrality_norm: number
  single_source_exposure: number
  dependent_manufacturers: number
  dependent_products: number
  data_origin: string
  is_synthetic: boolean
}

export interface SinglePointOfFailure {
  supplier_id: string
  supplier_name: string | null
  tier: number | null
  component_id: string
  component_name: string | null
  component_criticality: string | null
  dependency_ids: string[]
  direct_buyers: string[]
  annual_spend_usd_k: number
  pre_qualified_alternatives: number
  in_review_alternatives: number
  unqualified_alternatives: number
  downstream_products_at_risk: string[]
  downstream_product_count: number
  data_origin: string
  is_synthetic: boolean
}

export interface GraphNode {
  id: string
  name: string
  entity_type: 'supplier' | 'manufacturer' | 'product'
  tier: number | null
  location_id: string | null
  region_code: string | null
  country_code: string | null
  specialty_category?: string
  company_size_band?: string
  max_monthly_capacity_units?: number
  annual_revenue_band_usd_m?: number
  certifications_count?: number
  is_critical_tier?: boolean
  geopolitical_risk_index?: number | null
  natural_disaster_risk_index?: number | null
  facility_type?: string
  max_monthly_output_units?: number
  baseline_utilization_pct?: number
  safety_stock_days?: number
  product_line?: string
  unit_price_usd?: number
  monthly_demand_units?: number
  revenue_criticality_weight?: number
  data_origin: string
  is_synthetic: boolean
}

export interface GraphEdge {
  id: string
  key: string
  source: string
  target: string
  edge_id: string
  dependency_id: string | null
  bom_id: string | null
  component_id: string
  component_name: string | null
  component_criticality: string | null
  edge_tier_transition?: string
  volume_share_pct: number | null
  annual_spend_usd_k: number | null
  contracted_lead_time_days: number | null
  transport_mode?: string
  corridor_group?: string
  is_single_source: boolean | null
  units_per_product?: number
  is_mandatory?: boolean
  relationship_type: 'supplies_supplier' | 'supplies_manufacturer' | 'produces_product' | string
  data_origin: string
  is_synthetic: boolean
}

export interface NetworkGraphData {
  nodes: GraphNode[]
  edges: GraphEdge[]
  metadata: {
    node_count: number
    edge_count: number
    graph_type: string
    data_origin: string
    is_synthetic: boolean
  }
}

export interface SupplierDependencyEdge {
  edge_id: string
  source_id?: string
  source_name?: string | null
  source_entity_type?: string
  source_tier?: number | null
  target_id?: string
  target_name?: string | null
  target_entity_type?: string
  target_tier?: number | null
  component_id: string
  component_name: string | null
  volume_share_pct: number | null
  annual_spend_usd_k: number | null
  contracted_lead_time_days: number | null
  transport_mode?: string
  corridor_group?: string
  is_single_source: boolean | null
  relationship_type: string
}

export interface SupplierDependencies {
  supplier_id: string
  supplier_name: string | null
  tier: number | null
  upstream_count: number
  downstream_count: number
  upstream: SupplierDependencyEdge[]
  downstream: SupplierDependencyEdge[]
  data_origin: string
  is_synthetic: boolean
}

export interface DownstreamImpact {
  supplier_id: string
  supplier_name: string | null
  tier: number | null
  total_downstream_nodes: number
  affected_supplier_count: number
  affected_manufacturer_count: number
  affected_product_count: number
  affected_suppliers: Array<{ supplier_id: string; name: string | null; tier: number | null; hop_distance: number }>
  affected_manufacturers: Array<{ manufacturer_id: string; name: string | null; hop_distance: number }>
  affected_products: Array<{ product_id: string; name: string | null; product_line?: string; hop_distance: number }>
  data_origin: string
  is_synthetic: boolean
}

export interface RiskIndicatorExplanation {
  feature: string
  actual_value: number
  training_mean: number
  z_score: number
  global_importance: number
  relative_signal: 'ELEVATED' | 'FAVORABLE' | 'NEAR_BASELINE' | string
  note: string
}

export interface SupplierRiskPrediction {
  supplier_id: string
  feature_period: string
  prediction_period: string
  risk_probability: number
  risk_category: 'LOW' | 'MEDIUM' | 'HIGH' | string
  top_contributing_indicators: RiskIndicatorExplanation[]
  selected_model: string
  model_version: string
  data_origin: string
  is_synthetic: boolean
  provenance_warning: string
}

export interface SupplierRiskExplanation {
  supplier_id: string
  feature_period: string
  prediction_period: string
  top_contributing_indicators: RiskIndicatorExplanation[]
  method: string
  model_version: string
  data_origin: string
  is_synthetic: boolean
  provenance_warning: string
}

export interface ModelMetricsSplit {
  n_samples: number
  positive_count: number
  negative_count: number
  positive_rate: number
  threshold: number
  roc_auc: number
  pr_auc: number
  precision: number
  recall: number
  f1_score: number
  confusion_matrix: { tn: number; fp: number; fn: number; tp: number }
}

export interface ModelFeatureImportance {
  feature: string
  importance_mean: number
  importance_std: number
}

export interface ModelMetadata {
  model_version: string
  selected_model: string
  selection_reason: string
  trained_at_utc: string
  random_state: number
  target_column: string
  feature_count: number
  numeric_features: string[]
  categorical_features: string[]
  forbidden_leakage_fields: string[]
  splits: {
    train_feature_periods: number[]
    train_rows: number
    val_feature_periods: number[]
    val_rows: number
    test_feature_periods: number[]
    test_rows: number
    inference_period: number
  }
  train_metrics: Record<string, ModelMetricsSplit>
  validation_metrics: Record<string, ModelMetricsSplit>
  test_metrics_selected_model: ModelMetricsSplit
  feature_importances: ModelFeatureImportance[]
  data_origin: string
  is_synthetic: boolean
  provenance_warning: string
}

export interface SimulationRequestPayload {
  supplier_id: string
  scenario_type: 'supplier_shutdown' | 'supplier_disruption'
  severity: number
  feature_period?: string | null
}

export interface SimulationAffectedComponent {
  component_id: string
  component_name: string | null
  is_single_source: boolean
  affected_edge_count: number
  annual_spend_usd_k: number
  raw_loss_pct: number
  effective_loss_pct: number
  best_alternative: {
    status: string
    candidate_count: number
    best_candidate_id: string | null
    switching_lead_time_days?: number
    mitigation_factor: number
  }
}

export interface SimulationAffectedSupplier {
  supplier_id: string
  name: string | null
  tier: number | null
  location_id: string | null
  hop_distance: number
  impact_score_pct: number
  impact_level: string
}

export interface SimulationAffectedManufacturer {
  manufacturer_id: string
  name: string | null
  location_id: string | null
  facility_type?: string
  hop_distance: number
  impact_score_pct: number
  impact_level: string
}

export interface SimulationAffectedProduct {
  product_id: string
  name: string | null
  product_line?: string
  monthly_demand_units?: number
  revenue_criticality_weight?: number
  hop_distance: number
  impact_score_pct: number
  impact_level: string
}

export interface SimulationResult {
  simulation_id: string
  scenario_type: string
  severity: number
  feature_period: string | null
  failed_supplier: {
    supplier_id: string
    supplier_name: string | null
    tier: number | null
    location_id: string | null
    region_code: string | null
    specialty_category?: string
    period_context: {
      period_id: string
      inventory_coverage_days: number
      capacity_utilization_pct: number
      on_time_delivery_rate_pct: number
    } | null
  }
  affected_components: SimulationAffectedComponent[]
  affected_nodes_by_entity_type: {
    suppliers: SimulationAffectedSupplier[]
    manufacturers: SimulationAffectedManufacturer[]
    products: SimulationAffectedProduct[]
  }
  affected_suppliers: SimulationAffectedSupplier[]
  affected_manufacturers: SimulationAffectedManufacturer[]
  affected_products: SimulationAffectedProduct[]
  total_affected_entities: number
  entity_impact_counts: {
    suppliers: number
    manufacturers: number
    products: number
  }
  criticality_impact_summary: {
    overall_severity_band: string
    peak_downstream_impact_pct: number
    avg_downstream_impact_pct: number
    critical_nodes_count: number
    high_impact_nodes_count: number
    unmitigated_single_source_components: number
    direct_annual_spend_at_risk_usd_k: number
  }
  assumptions_and_limitations: string[]
  data_origin: string
  is_synthetic: boolean
  is_simulated: boolean
}

export interface RecommendationCandidate {
  rank: number
  alt_id: string
  candidate_supplier_id: string
  candidate_supplier_name: string | null
  candidate_tier: number | null
  component_id: string
  component_name: string | null
  qualification_status: 'PRE_QUALIFIED' | 'IN_REVIEW' | 'UNQUALIFIED' | string
  is_production_ready: boolean
  suitability_score_100: number
  score_breakdown: {
    qualification: number
    compatibility: number
    capacity: number
    switching_lead_time: number
    cost: number
    geographic_risk_and_diversification: number
    supplier_risk_context: number
  }
  attributes: {
    technical_compatibility_score: number
    spare_capacity_pct: number
    max_available_monthly_units: number
    switching_lead_time_days: number
    switching_cost_usd_k: number
    unit_cost_delta_pct: number
    estimated_lead_time_days: number
    expedited_lead_time_days: number
    historical_reliability_pct: number
    candidate_location_id: string
    candidate_region_code: string | null
    same_region_as_primary: boolean
    distance_from_primary_km: number
    latest_financial_stability_score: number | null
    latest_on_time_delivery_rate_pct: number | null
  }
  why_recommended: string[]
  trade_offs: string[]
  missing_data_warnings: string[]
}

export interface RecommendationsResponse {
  primary_supplier: {
    supplier_id: string
    supplier_name: string
    tier: number
    location_id: string
    supplied_component_ids: string[]
  }
  requested_component_id: string | null
  top_k: number
  total_candidates_found: number
  pre_qualified_count?: number
  recommendations: RecommendationCandidate[]
  message?: string
  scoring_weights: Record<string, number>
  risk_context_period: string | null
  qualification_disclaimer?: string
  data_origin: string
  is_synthetic: boolean
}

export interface SupplierLocationItem {
  supplier_id: string
  supplier_name: string
  tier: number
  specialty_category: string
  location_id: string
  hub_name: string
  region_code: string
  country_code: string
  trade_corridor_group: string
  latitude: number | null
  longitude: number | null
  coordinates_valid: boolean
  coordinate_error: string | null
  geopolitical_risk_index: number
  natural_disaster_risk_index: number
  port_congestion_baseline: number
  infrastructure_quality_score: number
  composite_location_risk_index: number
  location_risk_level: 'LOW' | 'MEDIUM' | 'HIGH' | string
  latest_geopolitical_exposure_score: number | null
  latest_geographic_risk_score: number | null
  risk_context_period: string | null
  data_origin: string
  is_synthetic: boolean
}

export interface SupplierLocationsResponse {
  count: number
  invalid_coordinate_count: number
  filters: {
    region: string | null
    tier: number | null
    min_risk_index: number | null
    risk_level: string | null
  }
  risk_context_period: string | null
  suppliers: SupplierLocationItem[]
  data_origin: string
  is_synthetic: boolean
}

export interface RegionConcentrationItem {
  region_code: string
  location_count: number
  supplier_count: number
  supplier_share_pct: number
  tier_distribution: { tier_1: number; tier_2: number; tier_3: number }
  manufacturer_count: number
  outgoing_dependency_count: number
  single_source_edge_count: number
  annual_spend_usd_k: number
  avg_geopolitical_risk_index: number
  avg_natural_disaster_risk_index: number
  avg_port_congestion_baseline: number
  avg_infrastructure_quality_score: number
  composite_region_risk_index: number
  region_risk_level: 'LOW' | 'MEDIUM' | 'HIGH' | string
  data_origin: string
  is_synthetic: boolean
}

export interface RegionConcentrationResponse {
  total_regions: number
  total_suppliers: number
  regions: RegionConcentrationItem[]
  data_origin: string
  is_synthetic: boolean
}

export interface LocationDetailsResponse {
  location_id: string
  hub_name: string
  region_code: string
  country_code: string
  trade_corridor_group: string
  latitude: number | null
  longitude: number | null
  coordinates_valid: boolean
  coordinate_error: string | null
  geopolitical_risk_index: number
  natural_disaster_risk_index: number
  port_congestion_baseline: number
  infrastructure_quality_score: number
  composite_location_risk_index: number
  location_risk_level: 'LOW' | 'MEDIUM' | 'HIGH' | string
  supplier_count: number
  manufacturer_count: number
  suppliers: Array<{
    supplier_id: string
    supplier_name: string
    tier: number
    specialty_category: string
    company_size_band: string
    is_critical_tier: boolean
    latest_on_time_delivery_rate_pct: number | null
    latest_financial_stability_score: number | null
    risk_context_period: string | null
  }>
  manufacturers: Array<{
    manufacturer_id: string
    manufacturer_name: string
    facility_type: string
    max_monthly_output_units: number
    safety_stock_days: number
  }>
  data_origin: string
  is_synthetic: boolean
}

export interface AssistantMessage {
  role: 'user' | 'assistant'
  content: string
  sources?: string[]
  is_simulated_context?: boolean
  model?: string
}

export interface AssistantChatRequest {
  message: string
  conversation_history?: Array<{ role: 'user' | 'assistant'; content: string }>
  supplier_id?: string | null
}

export interface AssistantChatResponse {
  answer: string
  supplier_id: string | null
  intents: string[]
  data_sources_used: string[]
  model: string
  provider: string
  is_simulated_context: boolean
  disclaimer: string
  data_origin: string
  is_synthetic: boolean
}

export interface AssistantStatusResponse {
  configured: boolean
  provider: string
  model: string
  timeout_seconds: number
  message: string
  data_origin: string
  is_synthetic: boolean
}

export interface SupplierDirectoryItem {
  supplier_id: string
  supplier_name: string
  tier: number | null
  specialty_category: string | null
  company_size_band: string | null
  location_id: string | null
  hub_name: string | null
  region_code: string | null
  country_code: string | null
  criticality_score_100: number
  single_source_exposure: number
  spof_count: number
  dependent_manufacturers: number
  dependent_products: number
  risk_probability: number | null
  risk_category: string | null
  feature_period: string | null
  on_time_delivery_rate_pct: number | null
  financial_stability_score: number | null
  alternative_count: number
  pre_qualified_alternatives: number
  data_origin: string
  is_synthetic: boolean
}

export interface SupplierDirectoryResponse {
  total: number
  limit: number
  offset: number
  sort_by: string
  sort_order: 'asc' | 'desc'
  feature_period: string
  latest_period: string | null
  items: SupplierDirectoryItem[]
  data_origin: string
  is_synthetic: boolean
}

export interface SupplierDirectoryFilters {
  tiers: number[]
  regions: string[]
  risk_levels: string[]
  latest_period: string | null
  total_suppliers: number
  data_origin: string
  is_synthetic: boolean
}

export interface SupplierHistoryPoint {
  period_id: string | null
  period_index: number | null
  on_time_delivery_rate_pct: number | null
  order_fill_rate_pct: number | null
  defect_rate_ppm: number | null
  quality_audit_score: number | null
  capacity_utilization_pct: number | null
  lead_time_mean_days: number | null
  financial_stability_score: number | null
  geopolitical_exposure_score: number | null
  geographic_risk_score: number | null
  inventory_coverage_days: number | null
  prior_disruption_count_2q: number | null
}

export interface SimulationHistorySummary {
  id: string
  supplier_id: string
  scenario_type: string
  severity: number
  feature_period: string | null
  total_affected_entities: number
  overall_severity_band: string
  peak_downstream_impact_pct: number
  direct_annual_spend_at_risk_usd_k: number
  is_simulated: boolean
  data_origin: string
  created_at: string
}

export interface SupplierProfile360 {
  supplier: {
    supplier_id: string
    supplier_name: string
    tier: number | null
    specialty_category: string | null
    company_size_band: string | null
    max_monthly_capacity_units: number | null
    annual_revenue_band_usd_m: number | null
    certifications_count: number | null
    is_critical_tier: boolean | null
    location: {
      location_id: string | null
      hub_name: string | null
      region_code: string | null
      country_code: string | null
      trade_corridor_group: string | null
      latitude: number | null
      longitude: number | null
      geopolitical_risk_index: number | null
      natural_disaster_risk_index: number | null
    }
  }
  criticality: SupplierCriticality | null
  risk_prediction: SupplierRiskPrediction | null
  risk_explanation: SupplierRiskExplanation | null
  connected_components: Array<{
    component_id: string
    component_name: string | null
    is_single_source: boolean
  }>
  single_points_of_failure: SinglePointOfFailure[]
  dependencies: SupplierDependencies
  downstream_impact: DownstreamImpact
  alternatives: RecommendationsResponse
  history: SupplierHistoryPoint[]
  simulation_history: SimulationHistorySummary[]
  simulation_history_total: number
  data_origin: string
  is_synthetic: boolean
}
