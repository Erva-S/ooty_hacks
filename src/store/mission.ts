import { create } from 'zustand';
import {
  buildDemoBundle,
  cellAt,
  datasets as demoDatasets,
  defaultDemoBundle,
  demoGisGrid,
  demoPipelineReport,
} from '../fixtures/demo';
import { api, demoMode } from '../services/api';
import type {
  Dataset,
  Environment,
  Evaluation,
  GisGridMetadata,
  GridCell,
  MlStatusResponse,
  PipelineReportResponse,
  PredictionResult,
  ScenarioId,
  SimulationFrame,
  SimulationRunRequest,
  StressScenarioSummary,
  ViewMode,
} from '../types';

export interface LayerState {
  satellite: boolean;
  elevation: boolean;
  vegetation: boolean;
  moisture: boolean;
  grid: boolean;
  risk: boolean;
  units: boolean;
  onlineTiles: boolean;
}

export interface SelectedCoord {
  row: number;
  col: number;
}

interface MissionStore {
  frame: number;
  playing: boolean;
  speed: number;
  scenario: ScenarioId;
  viewMode: ViewMode;
  pickIgnitionMode: boolean;
  selectedCell: SelectedCoord | null;
  selectedCellDetail: GridCell | null;
  layers: LayerState;

  apiStatus: 'demo' | 'loading' | 'live' | 'error';
  apiError: string | null;
  simRunning: boolean;
  mlStatus: MlStatusResponse | null;
  stressScenarios: StressScenarioSummary[];

  environment: Environment;
  gisGrid: GisGridMetadata;
  datasets: Dataset[];
  pipelineReport: PipelineReportResponse;
  baselineFrames: SimulationFrame[];
  optimizedFrames: SimulationFrame[];
  prediction: PredictionResult;
  evaluation: Evaluation;

  setFrame: (n: number) => void;
  togglePlay: () => void;
  setPlaying: (playing: boolean) => void;
  setSpeed: (speed: number) => void;
  setScenario: (scenario: ScenarioId) => void;
  setViewMode: (mode: ViewMode) => void;
  setPickIgnitionMode: (active: boolean) => void;
  selectCell: (coord: SelectedCoord | null) => void;
  toggleLayer: (id: keyof LayerState) => void;
  loadMissionData: () => Promise<void>;
  runSimulation: (params: SimulationRunRequest) => Promise<void>;
}

export const useMission = create<MissionStore>((set, get) => ({
  frame: 0,
  playing: false,
  speed: 1,
  scenario: 'optimized',
  viewMode: '2d',
  pickIgnitionMode: false,
  selectedCell: { row: 31, col: 36 },
  selectedCellDetail: cellAt(31, 36, defaultDemoBundle.optimizedFrames[0], defaultDemoBundle.environment),
  layers: {
    satellite: true,
    elevation: true,
    vegetation: false,
    moisture: false,
    grid: true,
    risk: true,
    units: true,
    onlineTiles: false,
  },

  apiStatus: demoMode ? 'demo' : 'loading',
  apiError: null,
  simRunning: false,
  mlStatus: null,
  stressScenarios: [],

  environment: defaultDemoBundle.environment,
  gisGrid: demoGisGrid,
  datasets: demoDatasets,
  pipelineReport: demoPipelineReport,
  baselineFrames: defaultDemoBundle.baselineFrames,
  optimizedFrames: defaultDemoBundle.optimizedFrames,
  prediction: defaultDemoBundle.prediction,
  evaluation: defaultDemoBundle.evaluation,

  setFrame: (frame) => {
    const state = get();
    const activeList = state.scenario === 'baseline' ? state.baselineFrames : state.optimizedFrames;
    const bounded = Math.max(0, Math.min(activeList.length - 1, frame));
    const sel = state.selectedCell;
    const detail = sel
      ? cellAt(sel.row, sel.col, activeList[bounded], state.environment, state.gisGrid)
      : null;
    set({ frame: bounded, selectedCellDetail: detail });
  },

  togglePlay: () => set((s) => ({ playing: !s.playing })),
  setPlaying: (playing) => set({ playing }),
  setSpeed: (speed) => set({ speed }),

  setScenario: (scenario) => {
    const state = get();
    const activeList = scenario === 'baseline' ? state.baselineFrames : state.optimizedFrames;
    const idx = Math.min(state.frame, activeList.length - 1);
    const detail = state.selectedCell
      ? cellAt(
          state.selectedCell.row,
          state.selectedCell.col,
          activeList[idx],
          state.environment,
          state.gisGrid,
        )
      : null;
    set({ scenario, frame: idx, selectedCellDetail: detail });
  },

  setViewMode: (viewMode) => set({ viewMode }),
  setPickIgnitionMode: (pickIgnitionMode) => set({ pickIgnitionMode }),

  selectCell: (coord) => {
    const state = get();
    if (!coord) {
      set({ selectedCell: null, selectedCellDetail: null });
      return;
    }
    const activeList = state.scenario === 'baseline' ? state.baselineFrames : state.optimizedFrames;
    const currentFrame = activeList[Math.min(state.frame, activeList.length - 1)];
    const localDetail = cellAt(
      coord.row,
      coord.col,
      currentFrame,
      state.environment,
      state.gisGrid,
    );
    set({ selectedCell: coord, selectedCellDetail: localDetail });

    if (!demoMode && state.apiStatus === 'live') {
      api
        .gisCell(coord.row, coord.col, state.scenario, state.frame)
        .then((remoteCell) => {
          const cur = get().selectedCell;
          if (cur && cur.row === coord.row && cur.col === coord.col) {
            set({ selectedCellDetail: remoteCell });
          }
        })
        .catch(() => {
          // Keep locally computed cell detail if single-cell poll fails transiently
        });
    }
  },

  toggleLayer: (id) =>
    set((s) => ({ layers: { ...s.layers, [id]: !s.layers[id] } })),

  loadMissionData: async () => {
    if (demoMode) {
      set({ apiStatus: 'demo', apiError: null });
      return;
    }
    set({ apiStatus: 'loading', apiError: null });
    try {
      const [
        environment,
        gisGrid,
        datasets,
        pipelineReport,
        baselineFrames,
        optimizedFrames,
        prediction,
        evaluation,
        mlStatus,
        stressRes,
      ] = await Promise.all([
        api.environment(),
        api.gisGrid(),
        api.datasets(),
        api.pipelineReport(),
        api.frames('baseline'),
        api.frames('optimized'),
        api.prediction('latest'),
        api.evaluation('latest'),
        api.mlStatus().catch(() => null),
        api.stressScenarios().catch(() => ({ scenarios: [] })),
      ]);
      const sel = get().selectedCell;
      const activeList = get().scenario === 'baseline' ? baselineFrames : optimizedFrames;
      const frameIdx = Math.min(get().frame, activeList.length - 1);
      set({
        apiStatus: 'live',
        apiError: null,
        environment,
        gisGrid,
        datasets,
        pipelineReport,
        baselineFrames,
        optimizedFrames,
        prediction,
        evaluation,
        mlStatus,
        stressScenarios: stressRes.scenarios ?? [],
        frame: frameIdx,
        selectedCellDetail: sel
          ? cellAt(sel.row, sel.col, activeList[frameIdx], environment, gisGrid)
          : null,
      });
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Unable to reach FastAPI backend';
      set({ apiStatus: 'error', apiError: message });
    }
  },

  runSimulation: async (params) => {
    set({ simRunning: true, playing: false, apiError: null });
    if (demoMode) {
      const bundle = buildDemoBundle(params);
      set({
        simRunning: false,
        frame: 0,
        pickIgnitionMode: false,
        environment: bundle.environment,
        baselineFrames: bundle.baselineFrames,
        optimizedFrames: bundle.optimizedFrames,
        prediction: bundle.prediction,
        evaluation: bundle.evaluation,
        selectedCell: { row: params.ignitionRow, col: params.ignitionCol },
        selectedCellDetail: cellAt(
          params.ignitionRow,
          params.ignitionCol,
          bundle.optimizedFrames[0],
          bundle.environment,
        ),
      });
      return;
    }
    try {
      const res = await api.runSimulation(params);
      const [baselineFrames, optimizedFrames] =
        res.baselineFrames && res.optimizedFrames
          ? [res.baselineFrames, res.optimizedFrames]
          : await Promise.all([api.frames('baseline'), api.frames('optimized')]);
      const activeList = get().scenario === 'baseline' ? baselineFrames : optimizedFrames;
      set({
        simRunning: false,
        apiStatus: 'live',
        apiError: null,
        frame: 0,
        pickIgnitionMode: false,
        environment: res.environment,
        baselineFrames,
        optimizedFrames,
        prediction: res.prediction,
        evaluation: res.evaluation,
        selectedCell: { row: params.ignitionRow, col: params.ignitionCol },
        selectedCellDetail: cellAt(
          params.ignitionRow,
          params.ignitionCol,
          activeList[0],
          res.environment,
          get().gisGrid,
        ),
      });
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Simulation request failed';
      set({ simRunning: false, apiStatus: 'error', apiError: message });
    }
  },
}));
