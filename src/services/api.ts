import {
  cellAt,
  defaultDemoBundle,
  datasets as demoDatasets,
  demoGisGrid,
  demoPipelineReport,
  runDemoCustom,
} from '../fixtures/demo';
import type {
  BlackoutCalibrationResponse,
  BlackoutCellResponse,
  BlackoutCheckpointResponse,
  BlackoutScenarioId,
  BlackoutScenariosResponse,
  BlackoutStatusResponse,
  CompareBenchmarkResponse,
  Dataset,
  Environment,
  Evaluation,
  GisGridMetadata,
  GridCell,
  HealthResponse,
  MlStatusResponse,
  PipelineReportResponse,
  PredictionResult,
  Resource,
  RunSimulationResponse,
  ScenarioId,
  SimulationFrame,
  SimulationRunRequest,
  StressScenarioSummary,
} from '../types';

const configuredBase = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim();

function resolveApiOrigin(overrideBase?: string): string | null {
  if (overrideBase !== undefined) {
    const trimmed = overrideBase.trim();
    if (!trimmed) return null;
    if (trimmed === '/' || trimmed === 'same-origin') return '';
    return trimmed.replace(/\/$/, '');
  }
  if (import.meta.env.VITEST) {
    return null;
  }
  if (configuredBase) {
    if (configuredBase === '/' || configuredBase === 'same-origin') return '';
    return configuredBase.replace(/\/$/, '');
  }
  if (typeof window !== 'undefined' && import.meta.env.PROD) {
    return '';
  }
  return null;
}

export const demoMode = resolveApiOrigin() === null;

export function getApiBaseUrl(overrideBase?: string): string | undefined {
  const origin = resolveApiOrigin(overrideBase);
  return origin === null ? undefined : origin;
}

/** Normalize backend 0..1 probabilities/scores or 0..100 indices onto a unified 0..100 scale. */
export function normalizeRiskScore(v: number): number {
  if (!Number.isFinite(v)) return 0;
  return v <= 1 ? Math.round(v * 100) : Math.round(v);
}

function normalizeFrames(frames: SimulationFrame[]): SimulationFrame[] {
  return frames.map((f) => ({
    ...f,
    riskGrid: f.riskGrid.map(normalizeRiskScore),
  }));
}

function normalizePrediction(pred: PredictionResult): PredictionResult {
  return {
    ...pred,
    riskGrid: pred.riskGrid.map(normalizeRiskScore),
    maxRisk: normalizeRiskScore(pred.maxRisk),
    meanRisk: pred.meanRisk <= 1 ? Number((pred.meanRisk * 100).toFixed(1)) : pred.meanRisk,
    vulnerableZones: pred.vulnerableZones.map((z) => ({
      ...z,
      risk: normalizeRiskScore(z.risk),
    })),
  };
}

async function request<T>(
  path: string,
  fallback: () => T,
  init?: RequestInit,
  overrideBase?: string,
): Promise<T> {
  const origin = resolveApiOrigin(overrideBase);
  if (origin === null) {
    return fallback();
  }
  const res = await fetch(`${origin}${path}`, {
    ...init,
    headers: {
      Accept: 'application/json',
      ...(init?.body ? { 'Content-Type': 'application/json' } : {}),
      ...(init?.headers ?? {}),
    },
  });
  if (!res.ok) {
    throw new Error(`API ${path}: ${res.status} ${res.statusText}`);
  }
  return res.json() as Promise<T>;
}

export function resolveRasterUrl(url: string, overrideBase?: string): string {
  const origin = resolveApiOrigin(overrideBase);
  if (!origin || url.startsWith('http://') || url.startsWith('https://')) {
    return url;
  }
  if (url.startsWith('/api/')) {
    return `${origin}${url}`;
  }
  return url;
}

function demoBlackoutMatrix(fillSeed: number): number[][] {
  return Array.from({ length: 64 }, (_, r) =>
    Array.from({ length: 64 }, (__, c) => {
      const dist = Math.hypot(r - 31, c - 31);
      return Number(Math.max(0, Math.exp(-(dist * dist) / (36 + fillSeed * 8))).toFixed(4));
    }),
  );
}

export function createApiClient(overrideBase?: string) {
  return {
    health: () =>
      request<HealthResponse>(
        '/api/v1/health',
        () => ({
          status: 'ok',
          version: 'demo-fixture',
          gridSize: 64,
          cellResolutionM: 100,
          intervalMinutes: 10,
          offlineCapable: true,
        }),
        undefined,
        overrideBase,
      ),
    mlStatus: () =>
      request<MlStatusResponse>(
        '/api/ml/status',
        () => ({
          revision: 0,
          trained_model_ready: false,
          fallback_active: true,
          prediction_source: 'offline_fixture',
          model_id: 'offline-demo-fixture',
          model_version: '1.0.0',
          confidence_summary: null,
        }),
        undefined,
        overrideBase,
      ),
    environment: () =>
      request<Environment>(
        '/api/v1/environment',
        () => defaultDemoBundle.environment,
        undefined,
        overrideBase,
      ),
    datasets: () =>
      request<Dataset[]>('/api/v1/datasets', () => demoDatasets, undefined, overrideBase),
    pipelineReport: () =>
      request<PipelineReportResponse>(
        '/api/v1/pipeline/report',
        () => demoPipelineReport,
        undefined,
        overrideBase,
      ),
    resources: (scenario: ScenarioId = 'optimized', frame = 0) =>
      request<Resource[]>(
        `/api/v1/resources?scenario=${scenario}&frame=${frame}`,
        () => {
          const list =
            scenario === 'baseline'
              ? defaultDemoBundle.baselineFrames
              : defaultDemoBundle.optimizedFrames;
          return list[Math.max(0, Math.min(list.length - 1, frame))].resources;
        },
        undefined,
        overrideBase,
      ),
    frames: async (scenario: ScenarioId = 'optimized') => {
      const list = await request<SimulationFrame[]>(
        `/api/v1/simulations/${scenario}/frames`,
        () =>
          scenario === 'baseline'
            ? defaultDemoBundle.baselineFrames
            : defaultDemoBundle.optimizedFrames,
        undefined,
        overrideBase,
      );
      return normalizeFrames(list);
    },
    prediction: async (scenario: string = 'latest') => {
      const pred = await request<PredictionResult>(
        `/api/v1/predictions/${scenario}`,
        () => defaultDemoBundle.prediction,
        undefined,
        overrideBase,
      );
      return normalizePrediction(pred);
    },
    evaluation: (scenario: string = 'latest') =>
      request<Evaluation>(
        `/api/v1/evaluations/${scenario}`,
        () => defaultDemoBundle.evaluation,
        undefined,
        overrideBase,
      ),
    gisGrid: () =>
      request<GisGridMetadata>(
        '/api/v1/gis/grid',
        () => demoGisGrid,
        undefined,
        overrideBase,
      ),
    gisCell: async (row: number, col: number, scenario: ScenarioId = 'optimized', frame = 0) => {
      const cell = await request<GridCell>(
        `/api/v1/gis/cell/${row}/${col}?scenario=${scenario}&frame=${frame}`,
        () => {
          const list =
            scenario === 'baseline'
              ? defaultDemoBundle.baselineFrames
              : defaultDemoBundle.optimizedFrames;
          return cellAt(
            row,
            col,
            list[Math.max(0, Math.min(list.length - 1, frame))],
            defaultDemoBundle.environment,
          );
        },
        undefined,
        overrideBase,
      );
      return { ...cell, risk: normalizeRiskScore(cell.risk) };
    },
    runSimulation: async (payload: SimulationRunRequest) => {
      const res = await request<RunSimulationResponse>(
        '/api/v1/simulations/run',
        () => runDemoCustom(payload),
        {
          method: 'POST',
          body: JSON.stringify(payload),
        },
        overrideBase,
      );
      return {
        ...res,
        prediction: normalizePrediction(res.prediction),
        baselineFrames: res.baselineFrames ? normalizeFrames(res.baselineFrames) : undefined,
        optimizedFrames: res.optimizedFrames ? normalizeFrames(res.optimizedFrames) : undefined,
      };
    },
    stressScenarios: () =>
      request<{ scenarios: StressScenarioSummary[] }>(
        '/api/stress/scenarios',
        () => ({
          scenarios: [
            {
              scenario_id: 'steady-baseline',
              name: 'Steady Ridge Spread',
              category: 'nominal',
              temperature_c: 31.4,
              relative_humidity_pct: 24,
              wind_speed_m_s: 5,
              wind_from_degrees: 315,
            },
            {
              scenario_id: 'wind-reversal-surge',
              name: 'Wind Reversal & Drying Surge',
              category: 'wind_reversal',
              temperature_c: 36,
              relative_humidity_pct: 18,
              wind_speed_m_s: 9,
              wind_from_degrees: 225,
            },
          ],
        }),
        undefined,
        overrideBase,
      ),
    compareBenchmark: () =>
      request<CompareBenchmarkResponse>(
        '/api/compare',
        () => ({
          provenance: 'offline_demo_fixture',
          aggregates: [
            {
              scenario: 'steady',
              strategy: 'A',
              uncontained: 1,
              metrics: {
                burned_area_ha: { mean: defaultDemoBundle.evaluation.baselineBurnedHa, std: 0, n: 1 },
                resource_consumption: { mean: 0, std: 0, n: 1 },
              },
            },
            {
              scenario: 'steady',
              strategy: 'D',
              uncontained: 0,
              metrics: {
                burned_area_ha: { mean: defaultDemoBundle.evaluation.optimizedBurnedHa, std: 0, n: 1 },
                resource_consumption: { mean: defaultDemoBundle.evaluation.resourceUsePct, std: 0, n: 1 },
              },
            },
          ],
        }),
        {
          method: 'POST',
          body: JSON.stringify({
            seeds: [1, 2],
            scenarios: ['steady', 'wind_reversal'],
            horizon_steps: 18,
          }),
        },
        overrideBase,
      ),
    blackoutStatus: () =>
      request<BlackoutStatusResponse>(
        '/api/blackout/status',
        () => ({
          bonus_mission: 'THE BLACKOUT — Resilient Wildfire Intelligence Under Partial Observability',
          validation_scheme: 'leave_one_checkpoint_out_cv on CAL01',
          causality_enforced: 'available_step <= cutoff_step strictly asserted at every checkpoint',
          source_reliability: { DRONE_A: 0.67, DRONE_B: 0.64, GROUND_A: 0.65, SAT_A: 0.6 },
          cal01_loco_roc_auc: { burning_now: 0.896, affected_now: 0.978, new_affected_3: 0.862, new_affected_6: 0.866 },
          cal01_loco_pr_auc: { burning_now: 0.361, affected_now: 0.953, new_affected_3: 0.175, new_affected_6: 0.295 },
          cal01_loco_brier: { burning_now: 0.053, affected_now: 0.055, new_affected_3: 0.038, new_affected_6: 0.065 },
        }),
        undefined,
        overrideBase,
      ),
    blackoutCalibration: () =>
      request<BlackoutCalibrationResponse>(
        '/api/blackout/calibration',
        () => ({
          scenario_id: 'CAL01',
          validation_scheme: 'leave_one_checkpoint_out_cv',
          source_reliability_calibrated_on_cal01: { DRONE_A: 0.67, DRONE_B: 0.64, GROUND_A: 0.65, SAT_A: 0.6 },
          pooled_loco_cv_metrics: {
            burning_now: { n: 20480, prevalence: 0.07, precision: 0.545, recall: 0.114, f1: 0.189, roc_auc: 0.896, pr_auc: 0.361, brier_score: 0.053 },
            affected_now: { n: 20480, prevalence: 0.338, precision: 0.875, recall: 0.914, f1: 0.894, roc_auc: 0.978, pr_auc: 0.953, brier_score: 0.055 },
            new_affected_3: { n: 20480, prevalence: 0.044, precision: 0.6, recall: 0.01, f1: 0.02, roc_auc: 0.862, pr_auc: 0.175, brier_score: 0.038 },
            new_affected_6: { n: 20480, prevalence: 0.083, precision: 0.408, recall: 0.043, f1: 0.078, roc_auc: 0.866, pr_auc: 0.295, brier_score: 0.065 },
          },
          per_checkpoint: [],
        }),
        undefined,
        overrideBase,
      ),
    blackoutScenarios: () =>
      request<BlackoutScenariosResponse>(
        '/api/blackout/scenarios',
        () => ({
          causality_rule: 'available_step <= cutoff_step',
          resources: [],
          scenarios: [
            { scenario_id: 'CAL01', split: 'calibration', initial_step: 0, last_truth_step: 72, initial_ignition_cell: 'C2015', checkpoints: [18, 30, 42, 54, 66] },
            { scenario_id: 'BLIND01', split: 'blind_eval', initial_step: 0, last_truth_step: 72, initial_ignition_cell: 'C2015', checkpoints: [18, 30, 42, 54, 66] },
            { scenario_id: 'BLIND02', split: 'blind_wind_shift', initial_step: 0, last_truth_step: 72, initial_ignition_cell: 'C2015', checkpoints: [18, 30, 42, 54, 66] },
          ],
        }),
        undefined,
        overrideBase,
      ),
    blackoutCheckpoint: (scenarioId: BlackoutScenarioId, cutoffStep: number) =>
      request<BlackoutCheckpointResponse>(
        `/api/blackout/checkpoint/${scenarioId}/${cutoffStep}`,
        () => ({
          scenario_id: scenarioId,
          cutoff_step: cutoffStep,
          cutoff_minute: cutoffStep * 10,
          causal_thermal_packets: 7289,
          observed_cells_count: 2579,
          sensor_conflicts_detected: 52,
          wind_estimate: { wind_speed_m_s: 9.5, wind_from_deg: 158.3, packet_count: 437, mean_age_steps: 17.1 },
          source_reliability: { DRONE_A: 0.67, DRONE_B: 0.64, GROUND_A: 0.65, SAT_A: 0.6 },
          p_burning_now: demoBlackoutMatrix(1),
          p_affected_now: demoBlackoutMatrix(2),
          p_new_30m: demoBlackoutMatrix(0.7),
          p_new_60m: demoBlackoutMatrix(1.3),
          uncertainty: demoBlackoutMatrix(0.5),
          dispatch_plan: [
            { unit_id: 'U1', start_cell: 'C1800', target_cell: 'C2015', target_row: 31, target_col: 31, eta_min: 12.4, capacity_cells: 12, cooldown_min: 20, p_burning_now: 0.68, p_new_30m: 0.42, uncertainty: 0.87, priority_score: 0.69 },
          ],
        }),
        undefined,
        overrideBase,
      ),
    blackoutCell: (scenarioId: BlackoutScenarioId, cutoffStep: number, row: number, col: number) =>
      request<BlackoutCellResponse>(
        `/api/blackout/cell/${scenarioId}/${cutoffStep}/${row}/${col}`,
        () => ({
          scenario_id: scenarioId,
          cutoff_step: cutoffStep,
          cell_id: `C${String(row * 64 + col).padStart(4, '0')}`,
          row,
          col,
          elevation_m: 842.5,
          fuel: 0.72,
          moisture: 0.24,
          burnable: true,
          p_burning_now: 0.41,
          p_affected_now: 0.86,
          p_new_30m: 0.34,
          p_new_60m: 0.52,
          uncertainty: 0.96,
          conflict_detected: false,
          causal_packets: [],
        }),
        undefined,
        overrideBase,
      ),
  };
}

export const api = createApiClient();
