import '@testing-library/jest-dom/vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import AnalyticsView from '../src/components/AnalyticsView';
import App from '../src/App';
import BlackoutView from '../src/components/BlackoutView';
import Dashboard from '../src/components/Dashboard';
import ObservatoryView from '../src/components/ObservatoryView';
import { createApiClient, normalizeRiskScore, resolveRasterUrl } from '../src/services/api';
import { useMission } from '../src/store/mission';

vi.mock('maplibre-gl', () => ({
  setWorkerUrl: vi.fn(),
  Map: class {
    addControl() {}
    on() {}
    off() {}
    remove() {}
    getSource() {
      return undefined;
    }
    getLayer() {
      return undefined;
    }
    setLayoutProperty() {}
    setPaintProperty() {}
    getCanvas() {
      return { style: { cursor: '' } };
    }
  },
  NavigationControl: class {},
  ScaleControl: class {},
  Marker: class {
    setLngLat() {
      return this;
    }
    addTo() {
      return this;
    }
    remove() {}
  },
}));

beforeAll(() => {
  globalThis.ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
  globalThis.IntersectionObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
    takeRecords() {
      return [];
    }
    root = null;
    rootMargin = '';
    thresholds = [];
  } as unknown as typeof IntersectionObserver;
  HTMLCanvasElement.prototype.getContext = vi.fn(() => ({
    fillStyle: '',
    strokeStyle: '',
    lineWidth: 1,
    font: '',
    fillRect: vi.fn(),
    strokeRect: vi.fn(),
    beginPath: vi.fn(),
    arc: vi.fn(),
    fill: vi.fn(),
    fillText: vi.fn(),
  })) as unknown as typeof HTMLCanvasElement.prototype.getContext;
});

const originalLoadMissionData = useMission.getState().loadMissionData;

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  useMission.setState({
    frame: 0,
    playing: false,
    scenario: 'optimized',
    viewMode: '2d',
    stressScenarios: [],
    loadMissionData: originalLoadMissionData,
  });
});

describe('API client contract', () => {
  it('returns deterministic 64x64 offline fixtures when base URL is unset', async () => {
    const client = createApiClient('');
    const grid = await client.gisGrid();
    expect(grid.rows).toBe(64);
    expect(grid.cols).toBe(64);
    expect(grid.elevation).toHaveLength(4096);

    const frames = await client.frames('optimized');
    expect(frames).toHaveLength(13);
    expect(frames[0].stateGrid).toHaveLength(4096);
    expect(frames[12].containedCells).toBeGreaterThan(0);
  });

  it('surfaces backend failures without falling back to demo fixtures when base URL is configured', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: false,
      status: 503,
      statusText: 'Service Unavailable',
    });
    vi.stubGlobal('fetch', fetchMock);

    const client = createApiClient('http://127.0.0.1:8000');
    await expect(client.environment()).rejects.toThrow('API /api/v1/environment: 503 Service Unavailable');
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('resolves FastAPI raster URLs when base URL is configured', () => {
    expect(resolveRasterUrl('/api/v1/gis/raster/satellite_ortho.png', 'http://127.0.0.1:8000')).toBe(
      'http://127.0.0.1:8000/api/v1/gis/raster/satellite_ortho.png',
    );
    expect(resolveRasterUrl('/assets/satellite_ortho.png', '')).toBe('/assets/satellite_ortho.png');
  });

  it('normalizes 0..1 backend risk values to 0..100 percentages across prediction responses', async () => {
    expect(normalizeRiskScore(0.78)).toBe(78);
    expect(normalizeRiskScore(82)).toBe(82);
    expect(normalizeRiskScore(Number.NaN)).toBe(0);

    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        scenario: 'optimized',
        riskGrid: [0.25, 0.78],
        maxRisk: 0.78,
        meanRisk: 0.515,
        highRiskCells: 1,
        vulnerableZones: [{ cellId: '32-32', row: 32, col: 32, risk: 0.78, vegetation: 'Pine' }],
      }),
    });
    vi.stubGlobal('fetch', fetchMock);

    const client = createApiClient('http://127.0.0.1:8000');
    const pred = await client.prediction('optimized');
    expect(pred.maxRisk).toBe(78);
    expect(pred.meanRisk).toBe(51.5);
    expect(pred.riskGrid).toEqual([25, 78]);
    expect(pred.vulnerableZones[0].risk).toBe(78);
  });
});

describe('Mission command UI & simulation controls integration', () => {
  it('renders 2D GIS map, layers, cell inspection, fleet, and advances simulation frames', () => {
    render(
      <MemoryRouter>
        <Dashboard variant="simulation" />
      </MemoryRouter>,
    );

    expect(screen.getByText(/Simulation lab/i)).toBeInTheDocument();
    expect(screen.getByText('GRID 31-36 · BURNING')).toBeInTheDocument();
    expect(screen.getByText('TANKER-01')).toBeInTheDocument();
    expect(screen.getByText('ENGINE-04')).toBeInTheDocument();
    expect(screen.getByText('FRAME 01 / 13')).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText('Step forward'));
    expect(screen.getByText('FRAME 02 / 13')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'BASELINE' }));
    expect(useMission.getState().scenario).toBe('baseline');

    fireEvent.click(screen.getByText('Online ESRI satellite'));
    expect(useMission.getState().layers.onlineTiles).toBe(true);

    const windShiftToggle = screen.getByLabelText('WIND SHIFT') as HTMLInputElement;
    expect(windShiftToggle.checked).toBe(false);
    fireEvent.click(windShiftToggle);
    expect(windShiftToggle.checked).toBe(true);
  });

  it('updates selected cell telemetry from store interactions', () => {
    useMission.getState().selectCell({ row: 14, col: 22 });
    const detail = useMission.getState().selectedCellDetail;
    expect(detail?.id).toBe('14-22');
    expect(detail?.row).toBe(14);
    expect(detail?.col).toBe(22);
  });

  it('toggles mobile navigation menu, refreshes live status, applies presets, and resets simulation frame', () => {
    const loadSpy = vi.fn().mockResolvedValue(undefined);
    useMission.setState({
      loadMissionData: loadSpy,
      stressScenarios: [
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
    });

    const { container } = render(
      <MemoryRouter initialEntries={['/simulation']}>
        <App />
      </MemoryRouter>,
    );

    const menuToggle = screen.getByLabelText('Open navigation menu');
    expect(menuToggle).toHaveAttribute('aria-expanded', 'false');
    fireEvent.click(menuToggle);
    expect(menuToggle).toHaveAttribute('aria-expanded', 'true');

    const callsBefore = loadSpy.mock.calls.length;
    const statusBtn = container.querySelector('.header-status-btn') as HTMLButtonElement | null;
    expect(statusBtn).not.toBeNull();
    fireEvent.click(statusBtn!);
    expect(loadSpy).toHaveBeenCalledTimes(callsBefore + 1);

    const selects = Array.from(container.querySelectorAll('.sim-params-bar select')) as HTMLSelectElement[];
    const presetSelect = selects.find((el) =>
      Array.from(el.options).some((opt) => opt.value === 'wind-reversal-surge'),
    );
    expect(presetSelect).toBeDefined();
    fireEvent.change(presetSelect!, { target: { value: 'wind-reversal-surge' } });
    expect(screen.getByLabelText('WIND SHIFT')).toBeChecked();

    fireEvent.click(screen.getByLabelText('Step forward'));
    expect(screen.getByText('FRAME 02 / 13')).toBeInTheDocument();

    const resetBtn = screen.getByRole('button', { name: /Reset simulation/i });
    fireEvent.click(resetBtn);
    expect(screen.getByText('FRAME 01 / 13')).toBeInTheDocument();
  });
});

describe('Comparison dashboard & data observatory', () => {
  it('renders baseline vs optimized KPIs and 64x64 burn footprints', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          provenance: 'test_benchmark',
          aggregates: [
            {
              scenario: 'steady',
              strategy: 'A',
              uncontained: 1,
              metrics: {
                burned_area_ha: { mean: 162, std: 4.2, n: 2 },
                resource_consumption: { mean: 0, std: 0, n: 2 },
              },
            },
            {
              scenario: 'steady',
              strategy: 'D',
              uncontained: 0,
              metrics: {
                burned_area_ha: { mean: 48, std: 2.1, n: 2 },
                resource_consumption: { mean: 64, std: 3.0, n: 2 },
              },
            },
          ],
        }),
      }),
    );

    render(
      <MemoryRouter>
        <AnalyticsView />
      </MemoryRouter>,
    );

    expect(screen.getByText(/Impact & performance comparison/i)).toBeInTheDocument();
    expect(screen.getByText('BASELINE BURNED')).toBeInTheDocument();
    expect(screen.getByText('OPTIMISED BURNED')).toBeInTheDocument();
    expect(screen.getByText('AREA SAVED')).toBeInTheDocument();
    expect(screen.getByText('PREDICTIVE RISK MODEL VALIDATION')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /EXPORT REPORT/i })).toBeInTheDocument();
    expect(screen.getByLabelText('Baseline 64x64 burn footprint')).toBeInTheDocument();
    expect(screen.getByLabelText('Optimised 64x64 burn footprint')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /RUN A\/B\/C\/D BENCHMARK/i }));
    await waitFor(() => {
      expect(screen.getByText(/PAIRED MULTI-SEED BENCHMARK/i)).toBeInTheDocument();
      expect(screen.getByText(/D · Optimised Adaptive/i)).toBeInTheDocument();
    });
  });

  it('renders preprocessed core and supplementary datasets in Data Observatory', () => {
    render(
      <MemoryRouter>
        <ObservatoryView />
      </MemoryRouter>,
    );

    expect(screen.getByText('MISSING IMPUTED')).toBeInTheDocument();
    expect(screen.getByText('UNIT CONVERSIONS')).toBeInTheDocument();
    expect(screen.getByText('Digital Elevation & Slope Model')).toBeInTheDocument();
    expect(screen.getByText('Offline Orthorectified Satellite Imagery')).toBeInTheDocument();
    expect(screen.getByText('Historical Wildfire Scar & Ignition Priors')).toBeInTheDocument();

    const rowBtn = screen.getByRole('button', { name: /Digital Elevation & Slope Model/i });
    expect(rowBtn).toHaveAttribute('aria-expanded', 'false');
    fireEvent.click(rowBtn);
    expect(rowBtn).toHaveAttribute('aria-expanded', 'true');
  });
});

describe('Final landing hero & FireScrollStory integration', () => {
  it('renders landing video hero, sound control, and navigation menu', () => {
    render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>,
    );

    expect(screen.getByText(/See the unseen\./i)).toBeInTheDocument();
    const video = screen.getByLabelText('Wildfire moving through a mountainous forest');
    expect(video).toHaveAttribute('src', '/assets/fireguard-home.mp4');

    fireEvent.click(screen.getByLabelText('Unmute background video'));
    expect(screen.getByLabelText('Mute background video')).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText('Open menu'));
    expect(screen.getByText('SIMULATION LAB')).toBeInTheDocument();
    expect(screen.getByText('DATA OBSERVATORY')).toBeInTheDocument();
  });

  it('renders FireScrollStory reference imagery and spread preview on /dashboard', () => {
    render(
      <MemoryRouter>
        <Dashboard variant="dashboard" />
      </MemoryRouter>,
    );

    expect(screen.getByText(/Follow the fire\./i)).toBeInTheDocument();
    expect(screen.getByAltText('Mountain ridge above a forested valley')).toHaveAttribute(
      'src',
      '/assets/mountain-reference.png',
    );
    expect(screen.getByLabelText('Illustrative fire spread visualization')).toBeInTheDocument();
  });

  it('renders THE BLACKOUT mission view, switches checkpoints & probability tabs, and exports JSON', async () => {
    const emptyGrid = Array.from({ length: 64 }, () => Array.from({ length: 64 }, () => 0.15));
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(async (url: string) => {
        if (url.includes('/api/blackout/scenarios')) {
          return {
            ok: true,
            json: async () => ({
              causality_rule: 'available_step <= cutoff_step',
              resources: [],
              scenarios: [
                { scenario_id: 'CAL01', split: 'calibration', initial_step: 0, last_truth_step: 72, initial_ignition_cell: 'C2015', checkpoints: [18, 30, 42, 54, 66] },
                { scenario_id: 'BLIND01', split: 'blind_eval', initial_step: 0, last_truth_step: 72, initial_ignition_cell: 'C2015', checkpoints: [18, 30, 42, 54, 66] },
              ],
            }),
          };
        }
        if (url.includes('/api/blackout/status')) {
          return {
            ok: true,
            json: async () => ({
              bonus_mission: 'THE BLACKOUT',
              validation_scheme: 'loco',
              causality_enforced: 'available_step <= cutoff_step',
              source_reliability: { DRONE_A: 0.67, SAT_A: 0.6 },
            }),
          };
        }
        if (url.includes('/api/blackout/calibration')) {
          return {
            ok: true,
            json: async () => ({
              scenario_id: 'CAL01',
              validation_scheme: 'loco',
              source_reliability_calibrated_on_cal01: { DRONE_A: 0.67 },
              pooled_loco_cv_metrics: {
                burning_now: { n: 20480, prevalence: 0.07, precision: 0, recall: 0, f1: 0, roc_auc: 0.77, pr_auc: 0.18, brier_score: 0.06 },
              },
              per_checkpoint: [],
            }),
          };
        }
        if (url.includes('/api/blackout/cell/')) {
          return {
            ok: true,
            json: async () => ({
              scenario_id: 'BLIND01',
              cutoff_step: 30,
              cell_id: 'C2015',
              row: 31,
              col: 31,
              elevation_m: 840,
              fuel: 0.75,
              moisture: 0.22,
              burnable: true,
              p_burning_now: 0.41,
              p_affected_now: 0.85,
              p_new_30m: 0.34,
              p_new_60m: 0.52,
              uncertainty: 0.96,
              conflict_detected: true,
              causal_packets: [{ source_id: 'DRONE_A', event_step: 28, available_step: 29, value: 0.82, quality_hint: 0.9, reliability: 0.67 }],
            }),
          };
        }
        return {
          ok: true,
          json: async () => ({
            scenario_id: 'BLIND01',
            cutoff_step: 30,
            cutoff_minute: 300,
            causal_thermal_packets: 7289,
            observed_cells_count: 2579,
            sensor_conflicts_detected: 52,
            wind_estimate: { wind_speed_m_s: 9.5, wind_from_deg: 158, packet_count: 437, mean_age_steps: 17.1 },
            source_reliability: { DRONE_A: 0.67, SAT_A: 0.6 },
            p_burning_now: emptyGrid,
            p_affected_now: emptyGrid,
            p_new_30m: emptyGrid,
            p_new_60m: emptyGrid,
            uncertainty: emptyGrid,
            dispatch_plan: [
              { unit_id: 'U1', start_cell: 'C1800', target_cell: 'C2015', target_row: 31, target_col: 31, eta_min: 12.4, capacity_cells: 12, cooldown_min: 20, p_burning_now: 0.68, p_new_30m: 0.42, uncertainty: 0.87, priority_score: 0.69 },
            ],
          }),
        };
      }),
    );

    render(
      <MemoryRouter initialEntries={['/blackout']}>
        <BlackoutView />
      </MemoryRouter>,
    );

    expect(screen.getByText(/Resilient intelligence under partial observability/i)).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText(/U1 · C1800 → C2015/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: 'CAL01' }));
    fireEvent.click(screen.getByRole('button', { name: 'STEP 42 (420M)' }));
    fireEvent.click(screen.getByRole('tab', { name: '+30M NEW SPREAD' }));
    expect(screen.getByRole('tab', { name: '+30M NEW SPREAD' })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByRole('button', { name: /EXPORT CHECKPOINT/i })).toBeInTheDocument();
  });
});

