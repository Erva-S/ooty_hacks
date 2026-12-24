export type RiskBand = 'low' | 'moderate' | 'high' | 'critical' | 'unknown';

export interface PlatformScenario {
  scenario_id: string;
  name: string;
  source_type: 'blackout' | 'stress' | 'simulation';
  split: string;
  initial_step: number;
  last_truth_step: number;
  initial_ignition_cell: string;
  checkpoints: number[];
  metadata: Record<string, unknown>;
}

export interface PlatformDataset {
  id: string;
  name: string;
  filename: string;
  category: string;
  source_path: string;
  row_count: number;
  columns: string[];
  status: string;
  version: string;
  sha256: string | null;
  missing_values: number;
  duplicates_removed: number;
}

export interface DatasetPreviewResponse {
  dataset_id: string;
  total_rows: number;
  causality_filtered: boolean;
  columns: string[];
  dtypes: Record<string, string>;
  rows: Record<string, unknown>[];
}

export interface DatasetValidationResponse {
  dataset_id: string;
  valid: boolean;
  rows: number;
  columns: string[];
  dtypes: Record<string, string>;
  missing_values_total: number;
  missing_by_column: Record<string, number>;
  duplicate_rows: number;
  anomalies_handled: string[];
  pipeline_stages: string[];
}

export interface LocalTerrainGrid {
  source: string;
  coordinate_system: string;
  rows: number;
  cols: number;
  cell_resolution_m: number;
  elevation_m: number[];
  slope_deg: number[];
  fuel: number[];
  moisture: number[];
  burnable: boolean[];
}

export interface CausalPacketRecord {
  packet_id: string;
  source_id: string;
  source_file?: string;
  processing_stage?: string;
  cell_id: string;
  event_step: number;
  available_step: number;
  thermal_value: number;
  quality_hint: number;
  reliability: number;
  conflict: boolean;
  validation_status: string;
}

export interface WeatherPacketRecord {
  packet_id: string;
  station_id: string;
  event_step: number;
  available_step: number;
  wind_speed_m_s: number;
  wind_from_deg: number;
  temp_c: number | null;
  humidity_pct: number | null;
}

export interface CausalObservationsResponse {
  scenario_id: string;
  cutoff_step: number;
  causality_rule: string;
  thermal_packet_count: number;
  weather_packet_count: number;
  observed_cells_count: number;
  coverage_pct: number;
  conflict_cells_count: number;
  conflict_cell_indices: number[];
  observed_grid: Array<number | null>;
  thermal_packets: CausalPacketRecord[];
  weather_packets: WeatherPacketRecord[];
  source_counts: Record<string, number>;
  source_reliability: Record<string, number>;
}

export interface SimulationStateResponse {
  scenario_id: string;
  source_type: 'blackout' | 'simulation';
  terrain_source?: string;
  step: number;
  elapsed_minutes: number;
  integrity: string;
  observed_grid?: Array<number | null>;
  conflict_cell_indices?: number[];
  p_burning_now?: number[];
  p_affected_now?: number[];
  p_new_30m?: number[];
  p_new_60m?: number[];
  uncertainty?: number[];
  uncertainty_breakdown?: Record<string, number>;
  state_grid?: number[];
  risk_grid?: number[];
  cal01_truth_burning?: number[] | null;
  cal01_truth_affected?: number[] | null;
  reality_gap_summary?: { mae: number; rmse: number; truth_affected_cells: number; est_affected_cells: number } | null;
  dispatch_plan?: Array<Record<string, unknown>>;
  agents?: Array<Record<string, unknown>>;
  burned_hectares?: number;
  active_burning_cells?: number;
  contained_cells?: number;
  wind_speed_m_s?: number;
  wind_from_deg?: number;
  wind_estimate?: {
    wind_speed_m_s: number;
    wind_from_deg: number;
    packet_count: number;
    mean_age_steps: number | null;
  };
}

export interface IntelligencePredictionsResponse {
  scenario_id: string;
  cutoff_step: number;
  horizon_minutes: number;
  target_key: string;
  model_version: string;
  target_base_rate?: number;
  f1_tuned_threshold?: number;
  above_tuned_watch_count?: number;
  risk_grid: number[];
  risk_classes: RiskBand[];
  class_counts: Record<RiskBand, number>;
  global_feature_factors: Array<{
    feature: string;
    weight: number;
    relative_importance_pct: number;
    direction: string;
  }>;
  cell_explanation: {
    row: number;
    col: number;
    probability: number;
    raw_logit: number;
    calibrated_logit: number;
    bias: number;
    top_risk_driver: string | null;
    method: string;
    observed_thermal: number | null;
    conflict_detected: boolean;
    evidence_status?: string;
    limitations: string;
    contributions: Array<{
      feature: string;
      value: number;
      z_score: number;
      log_odds_contribution: number;
    }>;
  } | null;
}

export interface IntelligenceUncertaintyResponse {
  scenario_id: string;
  cutoff_step: number;
  uncertainty_grid: number[];
  missing_observation_mask: boolean[];
  missing_cells_count: number;
  conflict_cell_indices: number[];
  mean_uncertainty: number;
  source_reliability: Record<string, number>;
  causality_rule: string;
  uncertainty_breakdown?: Record<string, number>;
}

export interface PlatformResourceItem {
  unit_id: string;
  unit_type: string;
  start_cell: string;
  current_cell?: string;
  speed_m_per_min: number;
  capacity_cells: number;
  remaining_capacity?: number;
  cooldown_min: number;
  cooldown_remaining_min?: number;
  status: string;
  assigned_scenario: string;
  cutoff_step: number;
  target_cell: string | null;
  eta_min: number | null;
  priority_score: number | null;
  constraint_compliant?: boolean;
  review_status: 'PENDING_REVIEW' | 'APPROVED' | 'REVISION_REQUESTED' | 'REJECTED';
  review_notes: string;
}

export interface SavedComparisonRecord {
  id: string;
  name: string;
  baseline_strategy: string;
  alternative_strategy: string;
  scenario_id: string;
  steps: number;
  notes: string;
  created_at: string;
  metrics: {
    baseline: { burned_area_ha: number; containment_step: number | null; resource_consumption: number; timeline: Array<Record<string, number>> };
    alternative: { burned_area_ha: number; containment_step: number | null; resource_consumption: number; timeline: Array<Record<string, number>> };
    area_saved_ha: number;
    baseline_grid: number[];
    alternative_grid: number[];
    difference_grid: number[];
    integrity_label: string;
  };
}

export interface RegisteredModelRecord {
  id: string;
  version: string;
  task: string;
  algorithm: string;
  provenance: string;
  training_dataset: string;
  evaluation_dataset: string;
  metrics: Record<string, unknown>;
  feature_importance: Record<string, number>;
  limitations: string;
  last_executed_at: string | null;
}

export interface IncidentReportRecord {
  id: string;
  report_type: string;
  title: string;
  scenario_id: string;
  integrity_status: string;
  notes: string;
  created_at: string;
  content: Record<string, unknown>;
}

export interface SystemSettingsState {
  theme: 'dark' | 'light';
  reduced_motion: boolean;
  default_scenario: string;
  playback_speed: number;
  show_grid_lines: boolean;
  offline_mode: boolean;
  data_directory: string;
  app_version?: string;
}
