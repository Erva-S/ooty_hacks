import {
  cellAt,
  defaultDemoBundle,
  datasets as demoDatasets,
  demoGisGrid,
  demoPipelineReport,
  runDemoCustom,
} from '../fixtures/demo';
import type {
  Dataset,
  Environment,
  Evaluation,
  GisGridMetadata,
  GridCell,
  HealthResponse,
  PipelineReportResponse,
  PredictionResult,
  Resource,
  RunSimulationResponse,
  ScenarioId,
  SimulationFrame,
  SimulationRunRequest,
} from '../types';

const configuredBase = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim();

export const demoMode = !configuredBase;

export function getApiBaseUrl(overrideBase?: string): string | undefined {
  const b = overrideBase !== undefined ? overrideBase.trim() : configuredBase;
  return b ? b.replace(/\/$/, '') : undefined;
}

async function request<T>(
  path: string,
  fallback: () => T,
  init?: RequestInit,
  overrideBase?: string,
): Promise<T> {
  const base = getApiBaseUrl(overrideBase);
  if (!base) {
    return fallback();
  }
  const res = await fetch(`${base}${path}`, {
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
  const base = getApiBaseUrl(overrideBase);
  if (!base || url.startsWith('http://') || url.startsWith('https://')) {
    return url;
  }
  if (url.startsWith('/api/')) {
    return `${base}${url}`;
  }
  return url;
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
    frames: (scenario: ScenarioId = 'optimized') =>
      request<SimulationFrame[]>(
        `/api/v1/simulations/${scenario}/frames`,
        () =>
          scenario === 'baseline'
            ? defaultDemoBundle.baselineFrames
            : defaultDemoBundle.optimizedFrames,
        undefined,
        overrideBase,
      ),
    prediction: (scenario: string = 'latest') =>
      request<PredictionResult>(
        `/api/v1/predictions/${scenario}`,
        () => defaultDemoBundle.prediction,
        undefined,
        overrideBase,
      ),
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
    gisCell: (row: number, col: number, scenario: ScenarioId = 'optimized', frame = 0) =>
      request<GridCell>(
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
      ),
    runSimulation: (payload: SimulationRunRequest) =>
      request<RunSimulationResponse>(
        '/api/v1/simulations/run',
        () => runDemoCustom(payload),
        {
          method: 'POST',
          body: JSON.stringify(payload),
        },
        overrideBase,
      ),
  };
}

export const api = createApiClient();
