export type UnitStatus = 'READY' | 'DEPLOYED' | 'COOLDOWN';
export type CellState = 'UNBURNED' | 'BURNING' | 'CONTAINED' | 'BURNED';
export type WindDirection = 'N' | 'NE' | 'E' | 'SE' | 'S' | 'SW' | 'W' | 'NW';
export type ScenarioId = 'baseline' | 'optimized';
export type ViewMode = '2d' | '3d' | 'split';

export interface HealthResponse {
  status: string;
  version: string;
  gridSize: number;
  cellResolutionM: number;
  intervalMinutes: number;
  offlineCapable: boolean;
}

export interface GridCell {
  id: string;
  row: number;
  col: number;
  lat: number;
  lon: number;
  elevationM: number;
  slopeDeg: number;
  risk: number;
  temperatureC: number;
  humidityPct: number;
  moisturePct: number;
  vegetationDensity: number;
  fuel: string;
  state: CellState;
  fireIntensity: number;
}

export interface Environment {
  temperatureC: number;
  humidityPct: number;
  windKph: number;
  windDirection: WindDirection;
  observedAt: string;
  ignitionRow: number;
  ignitionCol: number;
  sectorName: string;
  bounds: [number, number, number, number];
  dynamicWeather?: boolean;
}

export interface SimulationRunRequest {
  temperatureC: number;
  humidityPct: number;
  windKph: number;
  windDirection: WindDirection;
  ignitionRow: number;
  ignitionCol: number;
  steps?: number;
  dynamicWeather?: boolean;
}

export interface Resource {
  id: string;
  name: string;
  type: string;
  status: UnitStatus;
  capacityPct: number;
  distanceKm: number;
  row: number;
  col: number;
  lat: number;
  lon: number;
  cooldownMinutes: number;
  speedCellsPerStep: number;
  assignedTarget?: [number, number] | null;
}

export interface SimulationEvent {
  elapsedMinutes: number;
  type: 'IGNITION' | 'DISPATCH' | 'CONTAINMENT' | 'COOLDOWN' | 'COMPLETE';
  message: string;
  row: number;
  col: number;
  unitId?: string | null;
}

export interface SimulationFrame {
  index: number;
  elapsedMinutes: number;
  burnedHectares: number;
  containedPct: number;
  activeBurningCells: number;
  containedCells: number;
  burnedCells: number;
  stateGrid: number[];
  riskGrid: number[];
  intensityGrid: number[];
  resources: Resource[];
  events: SimulationEvent[];
  cells?: GridCell[];
}

export interface Dataset {
  id: string;
  name: string;
  source: string;
  status: string;
  updatedAt: string;
  category: 'CORE' | 'SUPPLEMENTARY';
  recordsTotal: number;
  missingImputed: number;
  duplicatesRemoved: number;
  resolution: string;
}

export interface GisGridMetadata {
  rows: number;
  cols: number;
  cellResolutionM: number;
  sectorName: string;
  bounds: [number, number, number, number];
  elevation: number[];
  slope: number[];
  moisture: number[];
  vegetation: number[];
  fuelLabels: string[];
  satelliteUrl: string;
  hillshadeUrl: string;
}

export interface PredictionZone {
  row: number;
  col: number;
  id: string;
  risk: number;
  fuel: string;
  elevationM: number;
  reason: string;
}

export interface FeatureImportanceItem {
  feature: string;
  importancePct: number;
}

export interface ModelValidationMetrics {
  modelName: string;
  trainSamples: number;
  validationSamples: number;
  rocAuc: number;
  prAuc: number;
  accuracy: number;
  precision: number;
  recall: number;
  f1Score: number;
  brierScore: number;
  confusionMatrix: { tp: number; fp: number; tn: number; fn: number };
  featureImportances: FeatureImportanceItem[];
}

export interface PredictionResult {
  scenarioId: string;
  generatedAt: string;
  modelName: string;
  gridSize: number;
  riskGrid: number[];
  maxRisk: number;
  meanRisk: number;
  highRiskCellCount: number;
  vulnerableZones: PredictionZone[];
  validation?: ModelValidationMetrics | null;
}

export interface TimelineComparisonPoint {
  elapsedMinutes: number;
  baselineBurnedHa: number;
  optimizedBurnedHa: number;
  baselineContainedPct: number;
  optimizedContainedPct: number;
  baselineActiveCells: number;
  optimizedActiveCells: number;
}

export interface UnitEvaluationMetric {
  id: string;
  name: string;
  type: string;
  travelKm: number;
  capacityUsedPct: number;
  cellsContained: number;
  finalStatus: UnitStatus;
}

export interface Evaluation {
  scenarioId: string;
  baselineBurnedHa: number;
  optimizedBurnedHa: number;
  areaSavedHa: number;
  reductionPct: number;
  containmentMinutes: number;
  baselineContainmentMinutes?: number | null;
  resourceUsePct: number;
  totalTravelKm: number;
  efficiencyHaPerKm?: number;
  timeline: TimelineComparisonPoint[];
  unitMetrics: UnitEvaluationMetric[];
  baselineFinalStateGrid: number[];
  optimizedFinalStateGrid: number[];
}

export interface MlStatusResponse {
  revision: number;
  trained_model_ready: boolean;
  fallback_active: boolean;
  prediction_source: string;
  model_id?: string | null;
  model_version?: string | null;
  confidence_summary?: number | null;
}

export interface StressScenarioSummary {
  scenario_id: string;
  name?: string;
  category?: string;
  horizon_steps?: number;
  temperature_c?: number;
  relative_humidity_pct?: number;
  wind_speed_m_s?: number;
  wind_from_degrees?: number;
  ignitions?: [number, number][];
}

export interface CompareAggregate {
  scenario: string;
  strategy: string;
  uncontained: number;
  metrics: Record<string, { mean: number | null; std: number | null; n: number }>;
}

export interface CompareBenchmarkResponse {
  provenance: string;
  aggregates: CompareAggregate[];
}

export interface PipelineReportResponse {
  preprocessing: {
    gridSize: number;
    cellResolutionM: number;
    sourcesProcessed: number;
    totalMissingImputed: number;
    totalDuplicatesRemoved: number;
    totalUnitConversions: number;
    totalOutliersFlagged: number;
    engineeredFeatures: string[];
  };
  datasets: Dataset[];
  modelValidation: ModelValidationMetrics;
  weatherSchedule: Record<string, unknown>[];
}

export interface RunSimulationResponse {
  environment: Environment;
  evaluation: Evaluation;
  prediction: PredictionResult;
  baselineFrames?: SimulationFrame[];
  optimizedFrames?: SimulationFrame[];
}

export type BlackoutScenarioId = 'CAL01' | 'BLIND01' | 'BLIND02';

export interface BlackoutScenarioSummary {
  scenario_id: BlackoutScenarioId;
  split: string;
  initial_step: number;
  last_truth_step: number;
  initial_ignition_cell: string;
  checkpoints: number[];
}

export interface BlackoutResourceSummary {
  unit_id: string;
  start_cell: string;
  start_row: number;
  start_col: number;
  speed_m_per_min: number;
  capacity_cells: number;
  cooldown_min: number;
}

export interface BlackoutScenariosResponse {
  scenarios: BlackoutScenarioSummary[];
  resources: BlackoutResourceSummary[];
  causality_rule: string;
}

export interface BlackoutDispatchItem {
  unit_id: string;
  start_cell: string;
  target_cell: string | null;
  target_row?: number;
  target_col?: number;
  eta_min: number | null;
  capacity_cells: number;
  cooldown_min: number;
  p_burning_now?: number;
  p_new_30m?: number;
  uncertainty?: number;
  priority_score?: number;
  reason?: string;
}

export interface BlackoutWindEstimate {
  wind_speed_m_s: number;
  wind_from_deg: number;
  packet_count: number;
  mean_age_steps: number | null;
}

export interface BlackoutCheckpointResponse {
  scenario_id: BlackoutScenarioId;
  cutoff_step: number;
  cutoff_minute: number;
  causal_thermal_packets: number;
  observed_cells_count: number;
  sensor_conflicts_detected: number;
  wind_estimate: BlackoutWindEstimate;
  source_reliability: Record<string, number>;
  p_burning_now: number[][];
  p_affected_now: number[][];
  p_new_30m: number[][];
  p_new_60m: number[][];
  uncertainty: number[][];
  dispatch_plan: BlackoutDispatchItem[];
}

export interface BlackoutCausalPacket {
  source_id: string;
  event_step: number;
  available_step: number;
  value: number;
  quality_hint: number;
  reliability: number;
}

export interface BlackoutCellResponse {
  scenario_id: BlackoutScenarioId;
  cutoff_step: number;
  cell_id: string;
  row: number;
  col: number;
  elevation_m: number;
  fuel: number;
  moisture: number;
  burnable: boolean;
  p_burning_now: number;
  p_affected_now: number;
  p_new_30m: number;
  p_new_60m: number;
  uncertainty: number;
  conflict_detected: boolean;
  causal_packets: BlackoutCausalPacket[];
}

export interface BlackoutStatusResponse {
  bonus_mission: string;
  validation_scheme: string;
  causality_enforced: string;
  source_reliability: Record<string, number>;
  cal01_loco_roc_auc?: Record<string, number>;
  cal01_loco_pr_auc?: Record<string, number>;
  cal01_loco_brier?: Record<string, number>;
  cal01_loco_f1?: Record<string, number>;
  blind_forecast_rows_written?: number;
  data_audit_summary?: {
    terrain?: Record<string, number>;
    thermal_packets?: Record<string, unknown>;
    weather_packets?: Record<string, number>;
    [key: string]: unknown;
  };
}

export interface BlackoutTargetMetric {
  n: number;
  prevalence: number;
  precision: number;
  recall: number;
  f1: number;
  roc_auc: number;
  pr_auc: number;
  brier_score: number;
}

export interface BlackoutCalibrationResponse {
  scenario_id: string;
  validation_scheme: string;
  source_reliability_calibrated_on_cal01: Record<string, number>;
  pooled_loco_cv_metrics: Record<string, BlackoutTargetMetric>;
  per_checkpoint: Array<{
    held_out_cutoff_step: number;
    causal_thermal_packets: number;
    observed_cells_count: number;
    sensor_conflicts_detected: number;
    wind_estimate: BlackoutWindEstimate;
    metrics: Record<string, BlackoutTargetMetric>;
  }>;
}
