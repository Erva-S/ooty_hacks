import { defaultDemoBundle, demoGisGrid } from '../fixtures/demo';
import type {
  CausalObservationsResponse,
  DatasetPreviewResponse,
  DatasetValidationResponse,
  IncidentReportRecord,
  IntelligencePredictionsResponse,
  IntelligenceUncertaintyResponse,
  LocalTerrainGrid,
  PlatformDataset,
  PlatformResourceItem,
  PlatformScenario,
  RegisteredModelRecord,
  SavedComparisonRecord,
  SimulationStateResponse,
  SystemSettingsState,
} from '../types/platform';
import { apiGet, apiPatch, apiPost, apiPut, httpClient, resolveHttpBaseUrl } from './http';

function fallbackScenarios(): PlatformScenario[] {
  return [
    {
      scenario_id: 'BLIND01',
      name: 'BLIND01 — Partial Observability Blind Evaluation',
      source_type: 'blackout',
      split: 'blind',
      initial_step: 0,
      last_truth_step: 72,
      initial_ignition_cell: 'C2015',
      checkpoints: [18, 30, 42, 54, 66],
      metadata: { causality_rule: 'available_step <= cutoff_step', resolution_m: 100 },
    },
    {
      scenario_id: 'BLIND02',
      name: 'BLIND02 — Wind Shift Blind Evaluation',
      source_type: 'blackout',
      split: 'blind',
      initial_step: 0,
      last_truth_step: 72,
      initial_ignition_cell: 'C2015',
      checkpoints: [18, 30, 42, 54, 66],
      metadata: { causality_rule: 'available_step <= cutoff_step', resolution_m: 100 },
    },
    {
      scenario_id: 'CAL01',
      name: 'CAL01 — Labelled Development Calibration Scenario',
      source_type: 'blackout',
      split: 'calibration',
      initial_step: 0,
      last_truth_step: 72,
      initial_ignition_cell: 'C2015',
      checkpoints: [18, 30, 42, 54, 66],
      metadata: { causality_rule: 'available_step <= cutoff_step', resolution_m: 100 },
    },
    {
      scenario_id: 'steady',
      name: 'Sector 07 Steady Ridge Propagation',
      source_type: 'simulation',
      split: 'synthetic',
      initial_step: 0,
      last_truth_step: 18,
      initial_ignition_cell: 'C2020',
      checkpoints: [],
      metadata: { strategy: 'baseline_vs_optimized' },
    },
  ];
}

function radialProbGrid(scale: number): number[] {
  return Array.from({ length: 4096 }, (_, idx) => {
    const r = Math.floor(idx / 64);
    const c = idx % 64;
    const d = Math.hypot(r - 31, c - 31);
    return Number(Math.max(0, Math.min(1, Math.exp(-(d * d) / (30 + scale * 18)))).toFixed(4));
  });
}

export const platformApi = {
  scenarios: () =>
    apiGet<{ scenarios: PlatformScenario[] }>('/api/scenarios', () => ({ scenarios: fallbackScenarios() })).then(
      (r) => r.scenarios,
    ),

  scenario: (id: string) =>
    apiGet<PlatformScenario>(
      `/api/scenarios/${id}`,
      () => fallbackScenarios().find((s) => s.scenario_id === id) ?? fallbackScenarios()[0],
    ),

  datasets: () =>
    apiGet<{ datasets: PlatformDataset[] }>('/api/datasets', () => ({
      datasets: [
        {
          id: 'terrain',
          name: 'Terrain Elevation & Fuel Grid',
          filename: 'terrain.csv',
          category: 'CORE_REFERENCE',
          source_path: 'backend/data/raw/official/extracted/core_reference/terrain.csv',
          row_count: 4186,
          columns: ['cell_id', 'x_m', 'y_m', 'elevation', 'elevation_unit', 'fuel_density', 'fuel_moisture', 'land_cover'],
          status: 'VALIDATED',
          version: '1.0.0',
          sha256: null,
          missing_values: 60,
          duplicates_removed: 90,
        },
        {
          id: 'thermal_packets',
          name: 'Thermal Observation Packets',
          filename: 'thermal_packets.csv',
          category: 'BLACKOUT',
          source_path: 'backend/data/raw/official/extracted/thermal_packets.csv',
          row_count: 60533,
          columns: ['scenario_id', 'packet_id', 'source_id', 'cell_id', 'event_step', 'available_step', 'thermal_value', 'thermal_unit', 'quality_hint'],
          status: 'VALIDATED',
          version: '1.0.0',
          sha256: null,
          missing_values: 0,
          duplicates_removed: 1354,
        },
      ],
    })).then((r) => r.datasets),

  uploadDataset: async (file: File) => {
    const base = resolveHttpBaseUrl();
    if (base === null) {
      throw new Error('CSV upload persistence requires FastAPI backend connection.');
    }
    const form = new FormData();
    form.append('file', file);
    const res = await httpClient.post<DatasetValidationResponse & { dataset_id: string; filename: string }>(
      `${base}/api/datasets/upload`,
      form,
    );
    return res.data;
  },

  datasetPreview: (id: string, scenarioId = 'CAL01', cutoffStep = 30) =>
    apiGet<DatasetPreviewResponse>(
      `/api/datasets/${id}/preview`,
      () => ({
        dataset_id: id,
        total_rows: 10,
        causality_filtered: true,
        columns: ['cell_id', 'row', 'col', 'elevation_m'],
        dtypes: { cell_id: 'object', row: 'int64', col: 'int64', elevation_m: 'float64' },
        rows: [{ cell_id: 'C2015', row: 31, col: 31, elevation_m: 842.5 }],
      }),
      { scenario_id: scenarioId, cutoff_step: cutoffStep, limit: 25 },
    ),

  datasetValidation: (id: string) =>
    apiGet<DatasetValidationResponse>(`/api/datasets/${id}/validation`, () => ({
      dataset_id: id,
      valid: true,
      rows: 4096,
      columns: ['cell_id', 'elevation_m'],
      dtypes: { cell_id: 'str', elevation_m: 'float64' },
      missing_values_total: 0,
      missing_by_column: {},
      duplicate_rows: 0,
      anomalies_handled: ['Offline fixture verification passed'],
      pipeline_stages: ['raw_ingestion', 'schema_validation', 'deduplication_and_unit_normalization'],
    })),

  terrain: (source: 'blackout' | 'synthetic' = 'blackout') =>
    apiGet<LocalTerrainGrid>(
      '/api/terrain',
      () => ({
        source: 'offline_fixture',
        coordinate_system: 'local_cartesian_metres',
        rows: 64,
        cols: 64,
        cell_resolution_m: 100,
        elevation_m: demoGisGrid.elevation,
        slope_deg: demoGisGrid.slope,
        fuel: demoGisGrid.vegetation,
        moisture: demoGisGrid.moisture.map((m) => m / 100),
        burnable: demoGisGrid.vegetation.map((v) => v > 0),
      }),
      { source },
    ),

  observations: (scenarioId: string, cutoffStep: number, conflictsOnly = false) =>
    apiGet<CausalObservationsResponse>(
      '/api/observations',
      () => ({
        scenario_id: scenarioId,
        cutoff_step: cutoffStep,
        causality_rule: 'available_step <= cutoff_step',
        thermal_packet_count: 7289,
        weather_packet_count: 437,
        observed_cells_count: 2579,
        coverage_pct: 62.96,
        conflict_cells_count: 52,
        conflict_cell_indices: [2015, 2079, 2016],
        observed_grid: radialProbGrid(1).map((v) => (v > 0.2 ? v : null)),
        thermal_packets: [
          {
            packet_id: `${scenarioId}-DEMO-01`,
            source_id: 'DRONE_A',
            source_file: 'thermal_packets.csv',
            processing_stage: 'offline_demo_fixture',
            cell_id: 'C2015',
            event_step: Math.max(0, cutoffStep - 2),
            available_step: cutoffStep,
            thermal_value: 0.78,
            quality_hint: 0.91,
            reliability: 0.67,
            conflict: false,
            validation_status: 'ACCEPTED',
          },
        ],
        weather_packets: [],
        source_counts: { DRONE_A: 1820, DRONE_B: 1790, GROUND_A: 1810, SAT_A: 1869 },
        source_reliability: { DRONE_A: 0.67, DRONE_B: 0.64, GROUND_A: 0.65, SAT_A: 0.6 },
      }),
      { scenario_id: scenarioId, cutoff_step: cutoffStep, conflicts_only: conflictsOnly, limit: 150 },
    ),

  observationsByCell: (scenarioId: string, cutoffStep: number, cellId: string) =>
    apiGet<CausalObservationsResponse>(
      '/api/observations',
      () => ({
        scenario_id: scenarioId,
        cutoff_step: cutoffStep,
        causality_rule: 'available_step <= cutoff_step',
        thermal_packet_count: 1,
        weather_packet_count: 0,
        observed_cells_count: 1,
        coverage_pct: 0.02,
        conflict_cells_count: 0,
        conflict_cell_indices: [],
        observed_grid: radialProbGrid(1).map((v) => (v > 0.2 ? v : null)),
        thermal_packets: [
          {
            packet_id: `${scenarioId}-${cellId}-DEMO`,
            source_id: 'DRONE_A',
            source_file: 'thermal_packets.csv',
            processing_stage: 'offline_demo_fixture',
            cell_id: cellId,
            event_step: Math.max(0, cutoffStep - 1),
            available_step: cutoffStep,
            thermal_value: 0.62,
            quality_hint: 0.88,
            reliability: 0.67,
            conflict: false,
            validation_status: 'ACCEPTED',
          },
        ],
        weather_packets: [],
        source_counts: { DRONE_A: 1 },
        source_reliability: { DRONE_A: 0.67, DRONE_B: 0.64, GROUND_A: 0.65, SAT_A: 0.6 },
      }),
      { scenario_id: scenarioId, cutoff_step: cutoffStep, cell_id: cellId, limit: 100 },
    ),

  simulationTimeline: (scenarioId: string) =>
    apiGet<{ scenario_id: string; source_type: string; timeline: Array<Record<string, unknown>> }>(
      `/api/simulation/${scenarioId}/timeline`,
      () => ({
        scenario_id: scenarioId,
        source_type: 'blackout',
        timeline: [18, 30, 42, 54, 66].map((cp) => ({
          step: cp,
          elapsed_minutes: cp * 10,
          causal_thermal_packets: cp * 230,
          observed_cells_count: 1800 + cp * 20,
          sensor_conflicts_detected: cp + 15,
          expected_burning_cells: cp * 5.2,
          expected_affected_cells: cp * 28,
        })),
      }),
    ),

  simulationState: (scenarioId: string, step: number) =>
    apiGet<SimulationStateResponse>(
      `/api/simulation/${scenarioId}/state`,
      () => ({
        scenario_id: scenarioId,
        source_type: 'blackout',
        step,
        elapsed_minutes: step * 10,
        integrity: 'Offline fixture state',
        observed_grid: radialProbGrid(1).map((v) => (v > 0.25 ? v : null)),
        conflict_cell_indices: [2015, 2079],
        p_burning_now: radialProbGrid(0.8),
        p_affected_now: radialProbGrid(1.8),
        p_new_30m: radialProbGrid(0.6),
        p_new_60m: radialProbGrid(1.1),
        uncertainty: radialProbGrid(1.0).map((v) => Number((4 * v * (1 - v)).toFixed(4))),
        wind_estimate: { wind_speed_m_s: 9.5, wind_from_deg: 158, packet_count: 437, mean_age_steps: 17.1 },
      }),
      { step },
    ),

  intelligencePredictions: (scenarioId: string, cutoffStep: number, horizonMinutes: number, row?: number, col?: number) =>
    apiGet<IntelligencePredictionsResponse>(
      '/api/intelligence/predictions',
      () => ({
        scenario_id: scenarioId,
        cutoff_step: cutoffStep,
        horizon_minutes: horizonMinutes,
        target_key: horizonMinutes >= 60 ? 'p_new_60m' : 'p_new_30m',
        model_version: 'blackout-causal-logreg-1.0.0',
        risk_grid: radialProbGrid(horizonMinutes / 30),
        risk_classes: radialProbGrid(1).map((v) => (v > 0.75 ? 'critical' : v > 0.5 ? 'high' : v > 0.25 ? 'moderate' : 'low')),
        class_counts: { low: 3680, moderate: 210, high: 120, critical: 46, unknown: 40 },
        global_feature_factors: [
          { feature: 'phys_new_3', weight: 1.42, relative_importance_pct: 28.4, direction: 'increases_risk' },
          { feature: 'therm_recent_max', weight: 1.15, relative_importance_pct: 22.9, direction: 'increases_risk' },
        ],
        cell_explanation:
          row !== undefined && col !== undefined
            ? {
                row,
                col,
                probability: 0.42,
                raw_logit: -0.32,
                calibrated_logit: -0.32,
                bias: -1.1,
                top_risk_driver: 'phys_new_3',
                method: 'exact_additive_log_odds_attribution',
                observed_thermal: 0.54,
                conflict_detected: false,
                limitations: 'Offline fixture explanation',
                contributions: [{ feature: 'phys_new_3', value: 0.35, z_score: 1.4, log_odds_contribution: 0.62 }],
              }
            : null,
      }),
      { scenario_id: scenarioId, cutoff_step: cutoffStep, horizon_minutes: horizonMinutes, row, col },
    ),

  intelligenceUncertainty: (scenarioId: string, cutoffStep: number) =>
    apiGet<IntelligenceUncertaintyResponse>(
      '/api/intelligence/uncertainty',
      () => {
        const vals = radialProbGrid(1);
        const missing = vals.map((v) => v < 0.2);
        return {
          scenario_id: scenarioId,
          cutoff_step: cutoffStep,
          uncertainty_grid: vals.map((v, idx) => (missing[idx] ? 0.84 : Number((4 * v * (1 - v)).toFixed(4)))),
          missing_observation_mask: missing,
          missing_cells_count: missing.filter(Boolean).length,
          conflict_cell_indices: [2015, 2079],
          mean_uncertainty: 0.42,
          source_reliability: { DRONE_A: 0.67, DRONE_B: 0.64, GROUND_A: 0.65, SAT_A: 0.6 },
          causality_rule: 'available_step <= cutoff_step',
        };
      },
      { scenario_id: scenarioId, cutoff_step: cutoffStep },
    ),

  resources: (scenarioId = 'BLIND01', cutoffStep = 30) =>
    apiGet<{ scenario_id: string; cutoff_step: number; resources: PlatformResourceItem[] }>(
      '/api/resources',
      () => ({
        scenario_id: scenarioId,
        cutoff_step: cutoffStep,
        resources: [
          {
            unit_id: 'U1',
            unit_type: 'Ground Hotshot Crew',
            start_cell: 'C0000',
            speed_m_per_min: 90,
            capacity_cells: 8,
            cooldown_min: 30,
            status: 'ASSIGNED',
            assigned_scenario: scenarioId,
            cutoff_step: cutoffStep,
            target_cell: 'C2015',
            eta_min: 14.5,
            priority_score: 0.68,
            review_status: 'PENDING_REVIEW',
            review_notes: 'Offline fixture resource',
          },
        ],
      }),
      { scenario_id: scenarioId, cutoff_step: cutoffStep },
    ),

  resourceHistory: (scenarioId = 'BLIND01') =>
    apiGet<{ scenario_id: string; timeline: Array<Record<string, unknown>>; review_logs: Array<Record<string, unknown>> }>(
      '/api/resources/history',
      () => ({ scenario_id: scenarioId, timeline: [], review_logs: [] }),
      { scenario_id: scenarioId },
    ),

  reviewResource: (payload: { unit_id: string; review_status: string; review_notes: string }) =>
    apiPost('/api/resources/review', payload, () => ({ ...payload, advisory: 'Offline fixture mode' })),

  analytics: () =>
    apiGet<{
      cal01_evaluation: Record<string, unknown>;
      cal01_step30_calibration_bins: Array<{ bin: string; count: number; mean_predicted: number; observed_rate: number }>;
      source_reliability: Record<string, number>;
      registered_models: RegisteredModelRecord[];
      scientific_integrity: Array<{ metric: string; status: string; source: string }>;
    }>('/api/analytics', () => ({
      cal01_evaluation: {},
      cal01_step30_calibration_bins: [],
      source_reliability: { DRONE_A: 0.67, DRONE_B: 0.64, GROUND_A: 0.65, SAT_A: 0.6 },
      registered_models: [],
      scientific_integrity: [
        { metric: 'Offline Demo Evaluation', status: 'Demonstration-only', source: 'defaultDemoBundle' },
      ],
    })),

  comparisons: () =>
    apiGet<{ comparisons: SavedComparisonRecord[] }>('/api/comparisons', () => ({ comparisons: [] })).then(
      (r) => r.comparisons,
    ),

  createComparison: (payload: {
    name: string;
    scenario_id: string;
    baseline_strategy: 'A' | 'B' | 'C' | 'D';
    alternative_strategy: 'A' | 'B' | 'C' | 'D';
    steps: number;
    notes: string;
  }) =>
    apiPost<SavedComparisonRecord>('/api/comparisons', payload, () => ({
      id: 'offline-cmp',
      name: payload.name,
      baseline_strategy: payload.baseline_strategy,
      alternative_strategy: payload.alternative_strategy,
      scenario_id: payload.scenario_id,
      steps: payload.steps,
      notes: payload.notes,
      created_at: new Date().toISOString(),
      metrics: {
        baseline: { burned_area_ha: defaultDemoBundle.evaluation.baselineBurnedHa, containment_step: null, resource_consumption: 0, timeline: [] },
        alternative: { burned_area_ha: defaultDemoBundle.evaluation.optimizedBurnedHa, containment_step: 10, resource_consumption: 65, timeline: [] },
        area_saved_ha: defaultDemoBundle.evaluation.areaSavedHa,
        baseline_grid: defaultDemoBundle.evaluation.baselineFinalStateGrid,
        alternative_grid: defaultDemoBundle.evaluation.optimizedFinalStateGrid,
        difference_grid: defaultDemoBundle.evaluation.baselineFinalStateGrid.map(
          (v, idx) => v - (defaultDemoBundle.evaluation.optimizedFinalStateGrid[idx] ?? 0),
        ),
        integrity_label: 'Offline fixture comparison',
      },
    })),

  updateComparison: (id: string, payload: { name?: string; notes?: string }) =>
    apiPatch(`/api/comparisons/${id}`, payload, () => ({ id, ...payload })),

  models: () =>
    apiGet<{ models: RegisteredModelRecord[] }>('/api/models', () => ({ models: [] })).then((r) => r.models),

  reports: () =>
    apiGet<{ reports: IncidentReportRecord[] }>('/api/reports', () => ({ reports: [] })).then((r) => r.reports),

  createReport: (payload: {
    report_type: string;
    title?: string;
    scenario_id: string;
    cutoff_step: number;
    notes: string;
  }) =>
    apiPost<IncidentReportRecord>('/api/reports', payload, () => ({
      id: `rpt-offline-${Date.now()}`,
      report_type: payload.report_type,
      title: payload.title || `${payload.report_type} (${payload.scenario_id})`,
      scenario_id: payload.scenario_id,
      integrity_status: 'Demonstration-only offline report',
      notes: payload.notes,
      created_at: new Date().toISOString(),
      content: { expected_totals: { expected_burning_cells: 185, expected_affected_cells: 610 }, dispatch_plan: [] },
    })),

  settings: () =>
    apiGet<SystemSettingsState>('/api/settings', () => ({
      theme: 'dark',
      reduced_motion: false,
      default_scenario: 'BLIND01',
      playback_speed: 1.0,
      show_grid_lines: true,
      offline_mode: true,
      data_directory: 'backend/data/raw/official/extracted',
      app_version: '0.3.0',
    })),

  saveSettings: (payload: Partial<SystemSettingsState>) =>
    apiPut<SystemSettingsState>('/api/settings', payload, () => ({
      theme: payload.theme ?? 'dark',
      reduced_motion: payload.reduced_motion ?? false,
      default_scenario: payload.default_scenario ?? 'BLIND01',
      playback_speed: payload.playback_speed ?? 1.0,
      show_grid_lines: payload.show_grid_lines ?? true,
      offline_mode: payload.offline_mode ?? true,
      data_directory: payload.data_directory ?? 'backend/data/raw/official/extracted',
      app_version: '0.3.0',
    })),
};
