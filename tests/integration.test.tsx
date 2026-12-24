import '@testing-library/jest-dom/vitest';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import AnalyticsView from '../src/components/AnalyticsView';
import App from '../src/App';
import BlackoutView from '../src/components/BlackoutView';
import Dashboard from '../src/components/Dashboard';
import ObservatoryView from '../src/components/ObservatoryView';
import AnalyticsPage from '../src/pages/Analytics/AnalyticsPage';
import BlackoutPage from '../src/pages/Blackout/BlackoutPage';
import DashboardPage from '../src/pages/Dashboard/DashboardPage';
import DataLabPage from '../src/pages/DataLab/DataLabPage';
import IntelligencePage from '../src/pages/Intelligence/IntelligencePage';
import ReportsPage from '../src/pages/Reports/ReportsPage';
import ResourcesPage from '../src/pages/Resources/ResourcesPage';
import ScenariosPage from '../src/pages/Scenarios/ScenariosPage';
import SettingsPage from '../src/pages/Settings/SettingsPage';
import SimulationPage from '../src/pages/Simulation/SimulationPage';
import { createApiClient, normalizeRiskScore, resolveRasterUrl } from '../src/services/api';
import { csvSafeCell } from '../src/lib/utils';
import { useMission } from '../src/store/mission';
import { usePlatformStore } from '../src/stores/platformStore';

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

function renderWithQuery(ui: ReactNode, initialEntries: string[] = ['/']) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={initialEntries}>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );
}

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
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    value: vi.fn().mockImplementation((query: string) => ({
      matches: false,
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  });
  HTMLCanvasElement.prototype.getContext = vi.fn(() => ({
    fillStyle: '',
    strokeStyle: '',
    lineWidth: 1,
    font: '',
    fillRect: vi.fn(),
    clearRect: vi.fn(),
    strokeRect: vi.fn(),
    beginPath: vi.fn(),
    arc: vi.fn(),
    moveTo: vi.fn(),
    lineTo: vi.fn(),
    closePath: vi.fn(),
    stroke: vi.fn(),
    fill: vi.fn(),
    fillText: vi.fn(),
    measureText: vi.fn(() => ({ width: 20 })),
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
  usePlatformStore.setState({
    activeScenarioId: 'BLIND01',
    checkpointStep: 30,
    confidenceLens: false,
    commandPaletteOpen: false,
    judgeDemoStep: null,
    theme: 'dark',
    reducedMotion: false,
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

    fireEvent.click(screen.getByText('Fuel moisture'));
    expect(useMission.getState().layers.moisture).toBe(true);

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

  it('renders AppShell mobile menu, global scenario selector, Ctrl+K palette, and Judge Demo bar', async () => {
    renderWithQuery(<App />, ['/dashboard']);

    await waitFor(() => {
      expect(screen.getByLabelText('Open navigation menu')).toBeInTheDocument();
    });

    const menuToggle = screen.getByLabelText('Open navigation menu');
    expect(menuToggle).toHaveAttribute('aria-expanded', 'false');
    fireEvent.click(menuToggle);
    expect(menuToggle).toHaveAttribute('aria-expanded', 'true');

    const scenarioSelect = screen.getByLabelText('Global scenario selector') as HTMLSelectElement;
    fireEvent.change(scenarioSelect, { target: { value: 'CAL01' } });
    expect(usePlatformStore.getState().activeScenarioId).toBe('CAL01');

    fireEvent.change(scenarioSelect, { target: { value: 'steady' } });
    expect(usePlatformStore.getState().activeScenarioId).toBe('steady');
    expect(usePlatformStore.getState().checkpointStep).toBe(12);
    fireEvent.change(scenarioSelect, { target: { value: 'BLIND01' } });
    expect(usePlatformStore.getState().checkpointStep).toBe(30);

    fireEvent.keyDown(window, { key: 'k', ctrlKey: true });
    expect(screen.getByPlaceholderText(/Search pages, scenarios, checkpoints/i)).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText('Close command palette'));

    fireEvent.click(screen.getByRole('button', { name: /^JUDGE DEMO$/i }));
    expect(screen.getByText(/JUDGE DEMO · 1\/7/i)).toBeInTheDocument();
  });
});

describe('FIRELINE AI 11-page platform verification', () => {
  it('renders cinematic LandingPage with muted video hero and navigation menu', async () => {
    renderWithQuery(<App />, ['/']);

    await waitFor(
      () => {
        expect(screen.getByRole('heading', { name: /FIRELINE AI/i })).toBeInTheDocument();
      },
      { timeout: 5000 },
    );
    const video = screen.getByLabelText('Cinematic wildfire landscape') as HTMLVideoElement;
    expect(video).toHaveAttribute('src', '/assets/final.mp4');
    expect(video.muted).toBe(true);
    expect(screen.queryByLabelText(/background video/i)).not.toBeInTheDocument();

    fireEvent.click(screen.getByText('Smart Models'));
    expect(screen.getByText('STAGE 03')).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText('Open menu'));
    expect(screen.getByText('01 · MISSION OVERVIEW')).toBeInTheDocument();
    expect(screen.getByText('04 · BLACKOUT MISSION')).toBeInTheDocument();
    expect(screen.getByText('08 · DATA & MODEL LAB')).toBeInTheDocument();
  });

  it('renders DashboardPage, SimulationPage (+Temporal Lens), and IntelligencePage (+Why This Prediction)', async () => {
    renderWithQuery(<DashboardPage />);
    await waitFor(() => {
      expect(screen.getByText(/Operational Situational Intelligence/i)).toBeInTheDocument();
    });
    cleanup();

    renderWithQuery(<SimulationPage />);
    await waitFor(() => {
      expect(screen.getAllByText(/Temporal Intelligence Lens/i).length).toBeGreaterThan(0);
    });
    cleanup();

    renderWithQuery(<IntelligencePage />);
    await waitFor(() => {
      expect(screen.getByText(/Why This Prediction\?/i)).toBeInTheDocument();
      expect(screen.getByText('UNKNOWN DATA')).toBeInTheDocument();
    });
  });

  it('renders BlackoutPage with Three-Panel workspace, Confidence Lens, and Reality Gap', async () => {
    renderWithQuery(<BlackoutPage />);
    await waitFor(() => {
      expect(screen.getByText(/Panel A · Observed Reality/i)).toBeInTheDocument();
      expect(screen.getByText(/Panel B · Estimated Reality/i)).toBeInTheDocument();
      expect(screen.getByText(/Panel C · Uncertainty & Gap/i)).toBeInTheDocument();
    });

    const lensBtn = screen.getByRole('button', { name: /Confidence Lens: OFF/i });
    fireEvent.click(lensBtn);
    expect(usePlatformStore.getState().confidenceLens).toBe(true);

    expect(screen.getByText(/Evaluation Ground Truth Protected/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'CAL01' }));
    await waitFor(() => {
      expect(screen.getByText(/CAL01 Truth Ready/i)).toBeInTheDocument();
    });
  });

  it('renders ResourcesPage, ScenariosPage (+Difference Lens), AnalyticsPage, DataLabPage, ReportsPage, and SettingsPage', async () => {
    renderWithQuery(<ResourcesPage />);
    await waitFor(() => {
      expect(screen.getByText(/Human Review Workflow/i)).toBeInTheDocument();
    });
    cleanup();

    renderWithQuery(<ScenariosPage />);
    await waitFor(() => {
      expect(screen.getByText(/Synchronized Strategy & Difference Lens/i)).toBeInTheDocument();
    });
    cleanup();

    renderWithQuery(<AnalyticsPage />);
    await waitFor(() => {
      expect(screen.getByText(/Scientific Integrity & Provenance Ledger/i)).toBeInTheDocument();
    });
    cleanup();

    renderWithQuery(<DataLabPage />);
    await waitFor(() => {
      expect(screen.getByText(/Data Provenance Explorer/i)).toBeInTheDocument();
      expect(screen.getByText('terrain.csv')).toBeInTheDocument();
    });
    cleanup();

    renderWithQuery(<ReportsPage />);
    await waitFor(() => {
      expect(screen.getByText(/Decision-Support Reporting & Export Center/i)).toBeInTheDocument();
    });
    cleanup();

    renderWithQuery(<SettingsPage />);
    await waitFor(() => {
      expect(screen.getByText(/Workspace Preferences & Offline Runtime/i)).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole('button', { name: /^light$/i }));
    expect(usePlatformStore.getState().theme).toBe('light');
  });

  it('retains compatibility with AnalyticsView, ObservatoryView, and BlackoutView modules', async () => {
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
              metrics: { burned_area_ha: { mean: 162, std: 4.2, n: 2 }, resource_consumption: { mean: 0, std: 0, n: 2 } },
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
    cleanup();

    render(
      <MemoryRouter>
        <ObservatoryView />
      </MemoryRouter>,
    );
    expect(screen.getByText('Digital Elevation & Slope Model')).toBeInTheDocument();
    cleanup();

    render(
      <MemoryRouter>
        <BlackoutView />
      </MemoryRouter>,
    );
    expect(screen.getByText(/Resilient intelligence under partial observability/i)).toBeInTheDocument();
  });

  it('escapes formula injection prefixes in CSV exports and keeps offline uncertainty honest', () => {
    expect(csvSafeCell('=CMD("calc")')).toBe('"\'=CMD(""calc"")"');
    expect(csvSafeCell('=1+1')).toBe("'=1+1");
    expect(csvSafeCell('+SUM(A1:A2)')).toBe("'+SUM(A1:A2)");
    expect(csvSafeCell('-10+5')).toBe("'-10+5");
    expect(csvSafeCell('@risk')).toBe("'@risk");
    expect(csvSafeCell(-12.5)).toBe('-12.5');
    expect(csvSafeCell('BLIND01 Step 30')).toBe('BLIND01 Step 30');
  });
});
