import '@testing-library/jest-dom/vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import AnalyticsView from '../src/components/AnalyticsView';
import App from '../src/App';
import Dashboard from '../src/components/Dashboard';
import ObservatoryView from '../src/components/ObservatoryView';
import { createApiClient, resolveRasterUrl } from '../src/services/api';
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
    fillRect: vi.fn(),
  })) as unknown as typeof HTMLCanvasElement.prototype.getContext;
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  useMission.setState({
    frame: 0,
    playing: false,
    scenario: 'optimized',
    viewMode: '2d',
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
});

describe('Comparison dashboard & data observatory', () => {
  it('renders baseline vs optimized KPIs and 64x64 burn footprints', () => {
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
});

