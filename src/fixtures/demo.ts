import type {
  CellState,
  Dataset,
  Environment,
  Evaluation,
  GisGridMetadata,
  GridCell,
  ModelValidationMetrics,
  PipelineReportResponse,
  PredictionResult,
  PredictionZone,
  Resource,
  RunSimulationResponse,
  SimulationEvent,
  SimulationFrame,
  SimulationRunRequest,
  TimelineComparisonPoint,
  UnitEvaluationMetric,
  WindDirection,
} from '../types';

export const GRID_SIZE = 64;
export const CELL_SIZE_M = 100;
const CENTER_LAT = 34.98;
const CENTER_LON = -84.17;
const HALF_LAT = 0.02884;
const HALF_LON = 0.03508;
export const SECTOR_BOUNDS: [number, number, number, number] = [
  CENTER_LON - HALF_LON,
  CENTER_LAT - HALF_LAT,
  CENTER_LON + HALF_LON,
  CENTER_LAT + HALF_LAT,
];

const FUEL_NAMES = [
  'Riparian / Meadow',
  'Mixed Woodland',
  'Dense Conifer',
  'Dry Ridge Scrub',
] as const;

const CELL_STATES: CellState[] = ['UNBURNED', 'BURNING', 'CONTAINED', 'BURNED'];
const FUEL_COMBUSTIBILITY = [0.48, 0.88, 1.24, 1.14];

const WIND_PUSH: Record<WindDirection, [number, number]> = {
  N: [1, 0],
  NE: [0.7071, -0.7071],
  E: [0, -1],
  SE: [-0.7071, -0.7071],
  S: [-1, 0],
  SW: [-0.7071, 0.7071],
  W: [0, 1],
  NW: [0.7071, 0.7071],
};

export function cellToLatLon(row: number, col: number): [number, number] {
  const [, south, , north] = SECTOR_BOUNDS;
  const [west, , east] = SECTOR_BOUNDS;
  const lat = north - ((row + 0.5) / GRID_SIZE) * (north - south);
  const lon = west + ((col + 0.5) / GRID_SIZE) * (east - west);
  return [Number(lat.toFixed(6)), Number(lon.toFixed(6))];
}

function buildStaticTerrain(): GisGridMetadata & { fuelCodes: number[]; histPrior: number[] } {
  const total = GRID_SIZE * GRID_SIZE;
  const elevation = new Array<number>(total);
  const rawNorm = new Array<number>(total);
  const creekDist = new Array<number>(total);
  const moisture = new Array<number>(total);
  const vegetation = new Array<number>(total);
  const fuelCodes = new Array<number>(total);
  const fuelLabels = new Array<string>(total);
  const histPrior = new Array<number>(total);
  const slope = new Array<number>(total);

  let minRaw = Infinity;
  let maxRaw = -Infinity;

  for (let r = 0; r < GRID_SIZE; r++) {
    const yy = -1 + (2 * r) / (GRID_SIZE - 1);
    for (let c = 0; c < GRID_SIZE; c++) {
      const xx = -1 + (2 * c) / (GRID_SIZE - 1);
      const idx = r * GRID_SIZE + c;
      const ridgeMain = Math.exp(-Math.pow(xx - 0.15 * Math.sin(yy * 2.2) + 0.18, 2) / 0.28);
      const ridgeEast = 0.72 * Math.exp(-(Math.pow(xx - 0.55, 2) / 0.18 + Math.pow(yy + 0.25, 2) / 0.35));
      const peakNw = 0.85 * Math.exp(-(Math.pow(xx + 0.42, 2) / 0.16 + Math.pow(yy + 0.38, 2) / 0.16));
      const undul =
        0.18 * Math.sin(xx * 3.4 + 0.4) * Math.cos(yy * 2.7 - 0.2) +
        0.12 * Math.sin(xx * 6.5 - yy * 4.8);
      const cd = Math.abs(yy - (0.65 * xx + 0.18 + 0.03 * Math.sin(xx * 5)));
      creekDist[idx] = cd;
      const val = 0.45 * ridgeMain + 0.32 * ridgeEast + 0.35 * peakNw + undul - 0.38 * Math.exp(-(cd * cd) / 0.045);
      rawNorm[idx] = val;
      if (val < minRaw) minRaw = val;
      if (val > maxRaw) maxRaw = val;
    }
  }

  for (let r = 0; r < GRID_SIZE; r++) {
    const yy = -1 + (2 * r) / (GRID_SIZE - 1);
    for (let c = 0; c < GRID_SIZE; c++) {
      const xx = -1 + (2 * c) / (GRID_SIZE - 1);
      const idx = r * GRID_SIZE + c;
      const ef = (rawNorm[idx] - minRaw) / (maxRaw - minRaw + 1e-9);
      elevation[idx] = Number((1140 + ef * 1320).toFixed(1));
      const vw = Math.exp(-(creekDist[idx] * creekDist[idx]) / 0.06);
      const moist = Math.min(88, Math.max(12, 58 * vw + 34 * (1 - ef) + 8 * Math.cos(xx * 4 + yy * 3)));
      moisture[idx] = Number(moist.toFixed(1));
      const veg = Math.min(
        0.96,
        Math.max(0.22, 0.62 - 0.18 * ef + 0.14 * vw + 0.25 * Math.sin(xx * 5.2) * Math.cos(yy * 4.9) + 0.15 * Math.cos((xx + yy) * 7)),
      );
      vegetation[idx] = Number(veg.toFixed(2));

      let fc = 1;
      if (vw > 0.62 && ef < 0.45) fc = 0;
      else if (ef >= 0.42 && veg >= 0.48) fc = 2;
      if (ef >= 0.72 && moist < 34) fc = 3;
      fuelCodes[idx] = fc;
      fuelLabels[idx] = FUEL_NAMES[fc];

      histPrior[idx] = Math.min(
        0.98,
        Math.max(0.05, 0.55 * Math.exp(-(Math.pow(xx - 0.12, 2) + Math.pow(yy + 0.04, 2)) / 0.24) + 0.35 * ef * (1 - moist / 100)),
      );
    }
  }

  for (let r = 0; r < GRID_SIZE; r++) {
    for (let c = 0; c < GRID_SIZE; c++) {
      const idx = r * GRID_SIZE + c;
      const rPrev = Math.max(0, r - 1);
      const rNext = Math.min(GRID_SIZE - 1, r + 1);
      const cPrev = Math.max(0, c - 1);
      const cNext = Math.min(GRID_SIZE - 1, c + 1);
      const dzdy = (elevation[rNext * GRID_SIZE + c] - elevation[rPrev * GRID_SIZE + c]) / ((rNext - rPrev) * CELL_SIZE_M);
      const dzdx = (elevation[r * GRID_SIZE + cNext] - elevation[r * GRID_SIZE + cPrev]) / ((cNext - cPrev) * CELL_SIZE_M);
      slope[idx] = Number(((Math.atan(Math.hypot(dzdx, dzdy)) * 180) / Math.PI).toFixed(1));
    }
  }

  return {
    rows: GRID_SIZE,
    cols: GRID_SIZE,
    cellResolutionM: CELL_SIZE_M,
    sectorName: 'SECTOR 07 · SOUTHERN APPALACHIANS',
    bounds: SECTOR_BOUNDS,
    elevation,
    slope,
    moisture,
    vegetation,
    fuelLabels,
    fuelCodes,
    histPrior,
    satelliteUrl: '/assets/satellite_ortho.png',
    hillshadeUrl: '/assets/dem_hillshade.png',
  };
}

export const demoGisGrid = buildStaticTerrain();

export const defaultEnvironment: Environment = {
  temperatureC: 31.4,
  humidityPct: 24,
  windKph: 18,
  windDirection: 'NW',
  observedAt: '2026-12-19T08:40:00Z',
  ignitionRow: 31,
  ignitionCol: 36,
  sectorName: 'SECTOR 07 · SOUTHERN APPALACHIANS',
  bounds: SECTOR_BOUNDS,
};

export const datasets: Dataset[] = [
  {
    id: 'DEM-01',
    name: 'Digital Elevation & Slope Model',
    source: 'Procedural 100m DEM raster · Sector 07',
    status: 'DEMO',
    updatedAt: '2026-12-19',
    category: 'CORE',
    recordsTotal: 4096,
    missingImputed: 4,
    duplicatesRemoved: 14,
    resolution: '100m (64×64)',
  },
  {
    id: 'FUEL-01',
    name: 'Vegetation Canopy & Fuel Classification',
    source: 'Synthetic fuel density & landcover grid',
    status: 'DEMO',
    updatedAt: '2026-12-19',
    category: 'CORE',
    recordsTotal: 4096,
    missingImputed: 11,
    duplicatesRemoved: 6,
    resolution: '100m (64×64)',
  },
  {
    id: 'WX-01',
    name: 'Atmospheric & Fuel Moisture Grid',
    source: 'Deterministic demonstration meteorology fixture',
    status: 'DEMO',
    updatedAt: '2026-12-19',
    category: 'CORE',
    recordsTotal: 4096,
    missingImputed: 3,
    duplicatesRemoved: 2,
    resolution: '100m (64×64)',
  },
  {
    id: 'SAT-01',
    name: 'Offline Orthorectified Satellite Imagery',
    source: 'Bundled terrain-locked 1024px offline ortho raster',
    status: 'OFFLINE READY',
    updatedAt: '2026-12-19',
    category: 'CORE',
    recordsTotal: 1024 * 1024,
    missingImputed: 0,
    duplicatesRemoved: 0,
    resolution: '6.25m ortho (1024×1024)',
  },
  {
    id: 'HIST-01',
    name: 'Historical Wildfire Scar & Ignition Priors',
    source: 'Supplementary regional burn history fixture',
    status: 'DEMO',
    updatedAt: '2026-12-19',
    category: 'SUPPLEMENTARY',
    recordsTotal: 4096,
    missingImputed: 19,
    duplicatesRemoved: 27,
    resolution: '100m (64×64)',
  },
];

export function computeDemoRiskGrid(env: Environment): number[] {
  const [wDr, wDc] = WIND_PUSH[env.windDirection];
  const out = new Array<number>(GRID_SIZE * GRID_SIZE);
  for (let r = 0; r < GRID_SIZE; r++) {
    for (let c = 0; c < GRID_SIZE; c++) {
      const idx = r * GRID_SIZE + c;
      const dr = r - env.ignitionRow;
      const dc = c - env.ignitionCol;
      const dist = Math.hypot(dr, dc) + 1e-6;
      const align = Math.min(1, Math.max(-0.4, (dr * wDr + dc * wDc) / dist));
      const corridor = Math.exp(-Math.pow(dist / 26, 1.4)) * (0.55 + 0.45 * align);
      const dryness = Math.min(1, Math.max(0.05, (100 - demoGisGrid.moisture[idx]) / 85));
      const slopeN = Math.min(1, demoGisGrid.slope[idx] / 35);
      const fuelN = [0.25, 0.58, 0.92, 0.82][demoGisGrid.fuelCodes[idx]];
      const stress =
        Math.min(1.2, Math.max(0.1, (env.temperatureC - 15) / 30)) *
        Math.min(1.3, Math.max(0.25, (75 - env.humidityPct) / 60));
      const raw =
        (28 * dryness +
          22 * fuelN +
          18 * slopeN +
          16 * demoGisGrid.histPrior[idx] +
          22 * corridor * (0.6 + env.windKph / 45)) *
        (0.72 + 0.36 * stress);
      out[idx] = Math.min(99, Math.max(4, Math.round(raw)));
    }
  }
  return out;
}

export function runDemoSimulation(
  scenarioId: 'baseline' | 'optimized',
  env: Environment,
  steps = 13,
): { frames: SimulationFrame[]; unitMetrics: UnitEvaluationMetric[] } {
  const isBaseline = scenarioId === 'baseline';
  const baseRisk = computeDemoRiskGrid(env);
  const total = GRID_SIZE * GRID_SIZE;
  const state = new Int32Array(total);
  const intensity = new Float64Array(total);
  const heat = new Float64Array(total);
  const burnAge = new Int32Array(total);

  const ir = Math.max(2, Math.min(GRID_SIZE - 3, env.ignitionRow));
  const ic = Math.max(2, Math.min(GRID_SIZE - 3, env.ignitionCol));

  for (const [dr, dc] of [
    [0, 0],
    [-1, 0],
    [1, 0],
    [0, -1],
    [0, 1],
  ]) {
    const idx = (ir + dr) * GRID_SIZE + (ic + dc);
    state[idx] = 1;
    intensity[idx] = dr === 0 && dc === 0 ? 0.96 : 0.72;
    heat[idx] = 1.2;
  }

  const units = [
    {
      id: 'TANKER-01',
      name: 'Sikorsky Air Tanker 01',
      type: 'Aerial tanker',
      status: 'READY' as Resource['status'],
      capacityPct: 100,
      distanceKm: 0,
      row: 8,
      col: 10,
      cooldownMinutes: 0,
      speedCellsPerStep: 9,
      radius: 3,
      quota: 4,
      cost: 18,
      contained: 0,
      target: null as [number, number] | null,
    },
    {
      id: 'ENGINE-04',
      name: 'Mountain Engine Unit 04',
      type: 'Ground engine',
      status: 'READY' as Resource['status'],
      capacityPct: 100,
      distanceKm: 0,
      row: 46,
      col: 22,
      cooldownMinutes: 0,
      speedCellsPerStep: 4,
      radius: 2,
      quota: 3,
      cost: 14,
      contained: 0,
      target: null as [number, number] | null,
    },
    {
      id: 'ENGINE-07',
      name: 'Alpine Hotshot Crew 07',
      type: 'Hotshot crew',
      status: 'READY' as Resource['status'],
      capacityPct: 100,
      distanceKm: 0,
      row: 22,
      col: 54,
      cooldownMinutes: 0,
      speedCellsPerStep: 4,
      radius: 2,
      quota: 3,
      cost: 12,
      contained: 0,
      target: null as [number, number] | null,
    },
    {
      id: 'DRONE-02',
      name: 'Thermal Recon Drone 02',
      type: 'Recon drone',
      status: 'READY' as Resource['status'],
      capacityPct: 100,
      distanceKm: 0,
      row: 15,
      col: 48,
      cooldownMinutes: 0,
      speedCellsPerStep: 11,
      radius: 3,
      quota: 0,
      cost: 8,
      contained: 0,
      target: null as [number, number] | null,
    },
  ];

  const events: SimulationEvent[] = [
    {
      elapsedMinutes: 0,
      type: 'IGNITION',
      message: `Ignition confirmed at grid ${String(ir).padStart(2, '0')}-${String(ic).padStart(2, '0')} (${demoGisGrid.fuelLabels[ir * GRID_SIZE + ic]})`,
      row: ir,
      col: ic,
    },
  ];

  const [wDr, wDc] = WIND_PUSH[env.windDirection];
  const windFactor = 0.45 + env.windKph / 24;
  const tempFactor = 0.78 + Math.max(0, env.temperatureC - 18) * 0.025;
  const humFactor = Math.max(0.45, (100 - env.humidityPct) / 68);
  const neighbors: [number, number, number][] = [
    [-1, 0, 1],
    [1, 0, 1],
    [0, -1, 1],
    [0, 1, 1],
    [-1, -1, 1.414],
    [-1, 1, 1.414],
    [1, -1, 1.414],
    [1, 1, 1.414],
  ];

  const frames: SimulationFrame[] = [];

  for (let step = 0; step < steps; step++) {
    const elapsed = step * 10;

    if (step > 0) {
      const burning: number[] = [];
      for (let i = 0; i < total; i++) {
        if (state[i] === 1) burning.push(i);
      }
      const nextHeat = new Float64Array(heat);
      for (const idx of burning) {
        const r = Math.floor(idx / GRID_SIZE);
        const c = idx % GRID_SIZE;
        const srcInten = intensity[idx];
        const srcElev = demoGisGrid.elevation[idx];
        for (const [dr, dc, dist] of neighbors) {
          const nr = r + dr;
          const nc = c + dc;
          if (nr < 0 || nr >= GRID_SIZE || nc < 0 || nc >= GRID_SIZE) continue;
          const nIdx = nr * GRID_SIZE + nc;
          if (state[nIdx] !== 0) continue;
          const align = (dr * wDr + dc * wDc) / dist;
          const windMult = Math.max(0.32, 1 + windFactor * align * 0.72);
          const slopeRise = (demoGisGrid.elevation[nIdx] - srcElev) / (CELL_SIZE_M * dist);
          const slopeMult = Math.max(0.55, 1 + slopeRise * 2.1);
          const fuelMult = FUEL_COMBUSTIBILITY[demoGisGrid.fuelCodes[nIdx]];
          const moistDamp = Math.max(0.28, 1.08 - demoGisGrid.moisture[nIdx] / 105);
          nextHeat[nIdx] +=
            (0.44 * srcInten * windMult * slopeMult * fuelMult * moistDamp * tempFactor * humFactor) / dist;
        }
      }

      for (const idx of burning) {
        burnAge[idx] += 1;
        if (burnAge[idx] >= 4) {
          state[idx] = 3;
          intensity[idx] = 0.08;
        } else {
          intensity[idx] = Math.max(0.38, intensity[idx] * 0.88);
        }
      }

      heat.set(nextHeat);
      for (let i = 0; i < total; i++) {
        if (state[i] === 0 && heat[i] >= 0.92) {
          state[i] = 1;
          intensity[i] = Math.min(1, Math.max(0.52, heat[i] * 0.78));
        }
      }

      if (!isBaseline) {
        const candidates = new Map<number, number>();
        const burningNow: number[] = [];
        for (let i = 0; i < total; i++) {
          if (state[i] !== 1) continue;
          burningNow.push(i);
          const r = Math.floor(i / GRID_SIZE);
          const c = i % GRID_SIZE;
          for (const [dr, dc] of neighbors) {
            const tr = r + dr;
            const tc = c + dc;
            if (tr < 0 || tr >= GRID_SIZE || tc < 0 || tc >= GRID_SIZE) continue;
            const tIdx = tr * GRID_SIZE + tc;
            if (state[tIdx] === 0) {
              const score = baseRisk[tIdx] + Math.max(0, (tr - ir) * wDr + (tc - ic) * wDc) * 1.4;
              const prev = candidates.get(tIdx);
              if (prev === undefined || score > prev) candidates.set(tIdx, score);
            }
          }
        }
        if (candidates.size === 0) {
          for (const idx of burningNow) candidates.set(idx, baseRisk[idx] + 25);
        }

        const sortedTargets = Array.from(candidates.entries())
          .sort((a, b) => b[1] - a[1])
          .slice(0, 32)
          .map(([idx]) => [Math.floor(idx / GRID_SIZE), idx % GRID_SIZE] as [number, number]);
        const claimed = new Set<string>();

        for (const u of units) {
          if (u.status === 'COOLDOWN') {
            u.cooldownMinutes = Math.max(0, u.cooldownMinutes - 10);
            if (u.cooldownMinutes === 0) {
              u.status = 'READY';
              u.capacityPct = 100;
            } else {
              continue;
            }
          }
          let chosen: [number, number] | null = null;
          let bestUtil = -Infinity;
          for (let idxT = 0; idxT < sortedTargets.length; idxT++) {
            const [tr, tc] = sortedTargets[idxT];
            const key = `${tr}-${tc}`;
            if (claimed.has(key)) continue;
            const util = (32 - idxT) * 2.5 - Math.hypot(tr - u.row, tc - u.col) * 0.85;
            if (util > bestUtil) {
              bestUtil = util;
              chosen = [tr, tc];
            }
          }
          if (!chosen) {
            u.target = null;
            if (u.status === 'DEPLOYED' && burningNow.length === 0) u.status = 'READY';
            continue;
          }
          const [tr, tc] = chosen;
          claimed.add(`${tr}-${tc}`);
          u.target = [tr, tc];
          const wasReady = u.status === 'READY';
          u.status = 'DEPLOYED';
          if (wasReady && step === 1) {
            events.push({
              elapsedMinutes: elapsed,
              type: 'DISPATCH',
              message: `${u.id} dispatched toward sector ${String(tr).padStart(2, '0')}-${String(tc).padStart(2, '0')}`,
              row: tr,
              col: tc,
              unitId: u.id,
            });
          }

          const distCells = Math.hypot(tr - u.row, tc - u.col);
          if (distCells > 0.5) {
            const move = Math.min(distCells, u.speedCellsPerStep);
            u.row = Math.max(0, Math.min(GRID_SIZE - 1, Math.round(u.row + ((tr - u.row) / distCells) * move)));
            u.col = Math.max(0, Math.min(GRID_SIZE - 1, Math.round(u.col + ((tc - u.col) / distCells) * move)));
            u.distanceKm += move * 0.1;
          }

          if (Math.hypot(tr - u.row, tc - u.col) <= u.radius + 0.6) {
            if (u.quota > 0) {
              const local: [number, number][] = [];
              for (let dr = -2; dr <= 2; dr++) {
                for (let dc = -2; dc <= 2; dc++) {
                  const cr = u.row + dr;
                  const cc = u.col + dc;
                  if (cr < 0 || cr >= GRID_SIZE || cc < 0 || cc >= GRID_SIZE) continue;
                  const cIdx = cr * GRID_SIZE + cc;
                  if (state[cIdx] === 0 || state[cIdx] === 1) {
                    const edge =
                      state[cIdx] === 1 ||
                      neighbors.some(([adr, adc]) => {
                        const ar = cr + adr;
                        const ac = cc + adc;
                        return ar >= 0 && ar < GRID_SIZE && ac >= 0 && ac < GRID_SIZE && state[ar * GRID_SIZE + ac] === 1;
                      });
                    if (edge) local.push([cIdx, baseRisk[cIdx]]);
                  }
                }
              }
              local.sort((a, b) => b[1] - a[1]);
              let containedNow = 0;
              for (const [cIdx] of local.slice(0, u.quota)) {
                state[cIdx] = 2;
                intensity[cIdx] = 0;
                containedNow += 1;
              }
              if (containedNow > 0) {
                u.contained += containedNow;
                u.capacityPct = Math.max(0, u.capacityPct - u.cost);
                if (step % 2 === 1 || containedNow >= 2) {
                  events.push({
                    elapsedMinutes: elapsed,
                    type: 'CONTAINMENT',
                    message: `${u.id} established ${containedNow}-cell firebreak near ${String(u.row).padStart(2, '0')}-${String(u.col).padStart(2, '0')}`,
                    row: u.row,
                    col: u.col,
                    unitId: u.id,
                  });
                }
                if (u.capacityPct <= 14) {
                  u.status = 'COOLDOWN';
                  u.cooldownMinutes = 20;
                  events.push({
                    elapsedMinutes: elapsed,
                    type: 'COOLDOWN',
                    message: `${u.id} entered refill cooldown (20 min)`,
                    row: u.row,
                    col: u.col,
                    unitId: u.id,
                  });
                }
              }
            } else {
              u.capacityPct = Math.max(15, u.capacityPct - u.cost);
            }
          }
        }
      }
    }

    let activeBurning = 0;
    let containedCells = 0;
    let burnedCells = 0;
    const dynRisk = new Array<number>(total);
    for (let i = 0; i < total; i++) {
      if (state[i] === 1) activeBurning++;
      else if (state[i] === 2) containedCells++;
      else if (state[i] === 3) burnedCells++;
      dynRisk[i] = Math.min(
        99,
        Math.max(3, Math.round(baseRisk[i] + intensity[i] * 26 - (state[i] === 2 ? 35 : 0))),
      );
    }

    const containedPct = isBaseline
      ? 0
      : activeBurning === 0
        ? 100
        : Number(Math.min(100, (containedCells / Math.max(1, activeBurning + containedCells)) * 100).toFixed(1));

    if (!isBaseline && activeBurning === 0 && step > 0 && !events.some((e) => e.type === 'COMPLETE')) {
      events.push({
        elapsedMinutes: elapsed,
        type: 'COMPLETE',
        message: `Active wildfire perimeter contained at T+${String(Math.floor(elapsed / 60)).padStart(2, '0')}:${String(elapsed % 60).padStart(2, '0')}`,
        row: ir,
        col: ic,
      });
    }

    frames.push({
      index: step,
      elapsedMinutes: elapsed,
      burnedHectares: activeBurning + burnedCells,
      containedPct,
      activeBurningCells: activeBurning,
      containedCells,
      burnedCells,
      stateGrid: Array.from(state),
      riskGrid: dynRisk,
      intensityGrid: Array.from(intensity, (v) => Number(v.toFixed(3))),
      resources: units.map((u) => {
        const [lat, lon] = cellToLatLon(u.row, u.col);
        return {
          id: u.id,
          name: u.name,
          type: u.type,
          status: u.status,
          capacityPct: u.capacityPct,
          distanceKm: Number(u.distanceKm.toFixed(2)),
          row: u.row,
          col: u.col,
          lat,
          lon,
          cooldownMinutes: u.cooldownMinutes,
          speedCellsPerStep: u.speedCellsPerStep,
          assignedTarget: u.target,
        };
      }),
      events: [...events],
    });
  }

  const unitMetrics: UnitEvaluationMetric[] = units.map((u) => ({
    id: u.id,
    name: u.name,
    type: u.type,
    travelKm: Number(u.distanceKm.toFixed(2)),
    capacityUsedPct: Math.max(0, 100 - u.capacityPct),
    cellsContained: u.contained,
    finalStatus: u.status,
  }));

  return { frames, unitMetrics };
}

export const demoModelValidation: ModelValidationMetrics = {
  modelName: 'Fireline Logistic Ignition-Risk Ensemble (Offline Fixture)',
  trainSamples: 315,
  validationSamples: 105,
  rocAuc: 0.9521,
  prAuc: 0.9444,
  accuracy: 0.8667,
  precision: 0.9216,
  recall: 0.8246,
  f1Score: 0.8704,
  brierScore: 0.1044,
  confusionMatrix: { tp: 47, fp: 4, tn: 44, fn: 10 },
  featureImportances: [
    { feature: 'Historical Scar Prior', importancePct: 37.4 },
    { feature: 'Moisture Deficit', importancePct: 14.5 },
    { feature: 'Humidity Deficit', importancePct: 13.6 },
    { feature: 'Ambient Temperature', importancePct: 9.4 },
    { feature: 'Wind Speed', importancePct: 8.7 },
    { feature: 'Fuel Dryness Index', importancePct: 7.1 },
    { feature: 'Terrain Slope', importancePct: 6.7 },
    { feature: 'Vegetation Density', importancePct: 2.6 },
  ],
};

export const demoPipelineReport: PipelineReportResponse = {
  preprocessing: {
    gridSize: 64,
    cellResolutionM: 100,
    sourcesProcessed: 4,
    totalMissingImputed: 33,
    totalDuplicatesRemoved: 16,
    totalUnitConversions: 609,
    totalOutliersFlagged: 4,
    engineeredFeatures: [
      'slopeDeg',
      'aspectRad',
      'solarExposure',
      'topographicWetness',
      'fuelDrynessIndex',
      'historicalIgnitionPrior',
    ],
  },
  datasets,
  modelValidation: demoModelValidation,
  weatherSchedule: [],
};

export function buildDemoBundle(req?: SimulationRunRequest): {
  environment: Environment;
  baselineFrames: SimulationFrame[];
  optimizedFrames: SimulationFrame[];
  prediction: PredictionResult;
  evaluation: Evaluation;
} {
  const env: Environment = req
    ? {
        ...defaultEnvironment,
        temperatureC: req.temperatureC,
        humidityPct: req.humidityPct,
        windKph: req.windKph,
        windDirection: req.windDirection,
        ignitionRow: req.ignitionRow,
        ignitionCol: req.ignitionCol,
        observedAt: new Date().toISOString(),
      }
    : defaultEnvironment;
  const steps = req?.steps ?? 13;
  const base = runDemoSimulation('baseline', env, steps);
  const opt = runDemoSimulation('optimized', env, steps);
  const riskGrid = computeDemoRiskGrid(env);

  // Top 5 distinct vulnerable zones
  const sortedIdx = riskGrid.map((v, i) => [v, i] as const).sort((a, b) => b[0] - a[0]);
  const buckets = new Set<string>();
  const vulnerableZones: PredictionZone[] = [];
  for (const [val, idx] of sortedIdx) {
    const row = Math.floor(idx / GRID_SIZE);
    const col = idx % GRID_SIZE;
    const key = `${Math.floor(row / 5)}-${Math.floor(col / 5)}`;
    if (buckets.has(key)) continue;
    buckets.add(key);
    const fuel = demoGisGrid.fuelLabels[idx];
    const slope = demoGisGrid.slope[idx];
    vulnerableZones.push({
      row,
      col,
      id: `${String(row).padStart(2, '0')}-${String(col).padStart(2, '0')}`,
      risk: val,
      fuel,
      elevationM: demoGisGrid.elevation[idx],
      reason: slope > 18 ? `Steep ${slope.toFixed(0)}° slope · ${fuel.toLowerCase()}` : `Downwind corridor · ${fuel.toLowerCase()}`,
    });
    if (vulnerableZones.length >= 5) break;
  }

  const timeline: TimelineComparisonPoint[] = base.frames.map((bf, i) => {
    const of = opt.frames[i];
    return {
      elapsedMinutes: bf.elapsedMinutes,
      baselineBurnedHa: bf.burnedHectares,
      optimizedBurnedHa: of.burnedHectares,
      baselineContainedPct: bf.containedPct,
      optimizedContainedPct: of.containedPct,
      baselineActiveCells: bf.activeBurningCells,
      optimizedActiveCells: of.activeBurningCells,
    };
  });

  const bfEnd = base.frames[base.frames.length - 1];
  const ofEnd = opt.frames[opt.frames.length - 1];
  const areaSavedHa = Number(Math.max(0, bfEnd.burnedHectares - ofEnd.burnedHectares).toFixed(1));
  const reductionPct = bfEnd.burnedHectares > 0 ? Number(((areaSavedHa / bfEnd.burnedHectares) * 100).toFixed(1)) : 0;
  const containedFrame = opt.frames.find((f) => f.containedPct >= 80 || f.activeBurningCells === 0) ?? ofEnd;
  const totalTravelKm = Number(opt.unitMetrics.reduce((acc, u) => acc + u.travelKm, 0).toFixed(2));
  const resourceUsePct = Number(
    (opt.unitMetrics.reduce((acc, u) => acc + u.capacityUsedPct, 0) / opt.unitMetrics.length).toFixed(1),
  );

  return {
    environment: env,
    baselineFrames: base.frames,
    optimizedFrames: opt.frames,
    prediction: {
      scenarioId: 'demo',
      generatedAt: env.observedAt,
      modelName: 'Deterministic Offline Demo Fixture',
      gridSize: GRID_SIZE,
      riskGrid,
      maxRisk: Math.max(...riskGrid),
      meanRisk: Number((riskGrid.reduce((a, b) => a + b, 0) / riskGrid.length).toFixed(1)),
      highRiskCellCount: riskGrid.filter((v) => v >= 65).length,
      vulnerableZones,
      validation: demoModelValidation,
    },
    evaluation: {
      scenarioId: 'demo',
      baselineBurnedHa: bfEnd.burnedHectares,
      optimizedBurnedHa: ofEnd.burnedHectares,
      areaSavedHa,
      reductionPct,
      containmentMinutes: containedFrame.elapsedMinutes,
      baselineContainmentMinutes: null,
      resourceUsePct,
      totalTravelKm,
      efficiencyHaPerKm: Number((areaSavedHa / Math.max(0.1, totalTravelKm)).toFixed(2)),
      timeline,
      unitMetrics: opt.unitMetrics,
      baselineFinalStateGrid: bfEnd.stateGrid,
      optimizedFinalStateGrid: ofEnd.stateGrid,
    },
  };
}

export const defaultDemoBundle = buildDemoBundle();

export function runDemoCustom(req: SimulationRunRequest): RunSimulationResponse {
  const b = buildDemoBundle(req);
  return {
    environment: b.environment,
    evaluation: b.evaluation,
    prediction: b.prediction,
  };
}

export function cellAt(
  row: number,
  col: number,
  frame?: SimulationFrame,
  env: Environment = defaultEnvironment,
  grid: GisGridMetadata = demoGisGrid,
): GridCell {
  const r = Math.max(0, Math.min(GRID_SIZE - 1, row));
  const c = Math.max(0, Math.min(GRID_SIZE - 1, col));
  const idx = r * GRID_SIZE + c;
  const [lat, lon] = cellToLatLon(r, c);
  const inten = frame?.intensityGrid[idx] ?? 0;
  const state = CELL_STATES[frame?.stateGrid[idx] ?? 0];
  const risk = frame?.riskGrid[idx] ?? defaultDemoBundle.prediction.riskGrid[idx];
  return {
    id: `${String(r).padStart(2, '0')}-${String(c).padStart(2, '0')}`,
    row: r,
    col: c,
    lat,
    lon,
    elevationM: grid.elevation[idx] ?? demoGisGrid.elevation[idx],
    slopeDeg: grid.slope[idx] ?? demoGisGrid.slope[idx],
    risk,
    temperatureC: Number((env.temperatureC + inten * 24).toFixed(1)),
    humidityPct: Number(Math.max(6, env.humidityPct * (1 - 0.55 * inten)).toFixed(1)),
    moisturePct: grid.moisture[idx] ?? demoGisGrid.moisture[idx],
    vegetationDensity: grid.vegetation[idx] ?? demoGisGrid.vegetation[idx],
    fuel: grid.fuelLabels[idx] ?? demoGisGrid.fuelLabels[idx],
    state,
    fireIntensity: inten,
  };
}
