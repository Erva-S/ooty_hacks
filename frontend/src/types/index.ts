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
}
