import { Suspense, lazy, useMemo, useState } from 'react';
import { useQueries, useQuery } from '@tanstack/react-query';
import { Play, RotateCcw } from 'lucide-react';
import { TerrainCanvas, type TerrainCanvasMode } from '../../components/maps/TerrainCanvas';
import { IntegrityBadge, PanelCard, PanelHeader, SkeletonBlock } from '../../components/ui/Primitives';
import { coordToCellId, formatLocalMetres } from '../../lib/utils';
import { platformApi } from '../../services/platformApi';
import { usePlatformStore } from '../../stores/platformStore';

const LegacySimulationDashboard = lazy(() => import('../../components/Dashboard'));

const BLACKOUT_CHECKPOINTS = [18, 30, 42, 54, 66];
const SYNTHETIC_STEPS = [0, 3, 6, 9, 12, 15, 18];

type VisMode = 'terrain' | 'heat' | 'observed' | 'model' | 'uncertainty' | 'historical';

export default function SimulationPage() {
  const { activeScenarioId, checkpointStep, setCheckpointStep, selectedCell, setSelectedCell, showGridLines } =
    usePlatformStore();

  const checkpoints = activeScenarioId === 'steady' ? SYNTHETIC_STEPS : BLACKOUT_CHECKPOINTS;
  const activeStep = checkpoints.includes(checkpointStep) ? checkpointStep : checkpoints[Math.min(2, checkpoints.length - 1)];

  const [tab, setTab] = useState<'causal' | 'sandbox'>('causal');
  const [visMode, setVisMode] = useState<VisMode>('model');

  const terrainQ = useQuery({ queryKey: ['terrain', 'blackout'], queryFn: () => platformApi.terrain('blackout') });
  const stateQ = useQuery({
    queryKey: ['simState', activeScenarioId, activeStep],
    queryFn: () => platformApi.simulationState(activeScenarioId, activeStep),
  });
  const obsQ = useQuery({
    queryKey: ['observations', activeScenarioId, activeStep],
    queryFn: () => platformApi.observations(activeScenarioId, activeStep),
  });

  // Innovation: Temporal Intelligence Lens across scenario checkpoints for the selected cell
  const temporalQueries = useQueries({
    queries: checkpoints.map((cp) => ({
      queryKey: ['simState', activeScenarioId, cp],
      queryFn: () => platformApi.simulationState(activeScenarioId, cp),
    })),
  });

  const idx = selectedCell.row * 64 + selectedCell.col;
  const st = stateQ.data;
  const obs = obsQ.data;
  const terr = terrainQ.data;

  const { values, mode, missingMask } = useMemo<{
    values: Array<number | null>;
    mode: TerrainCanvasMode;
    missingMask?: boolean[];
  }>(() => {
    if (visMode === 'terrain') return { values: terr?.elevation_m ?? [], mode: 'terrain' };
    if (visMode === 'heat') return { values: obs?.observed_grid ?? [], mode: 'observed' };
    if (visMode === 'observed') {
      const grid = obs?.observed_grid ?? [];
      return { values: grid, mode: 'observed', missingMask: grid.map((v) => v === null) };
    }
    if (visMode === 'uncertainty') return { values: st?.uncertainty ?? [], mode: 'uncertainty' };
    if (visMode === 'historical') return { values: st?.p_affected_now ?? [], mode: 'risk' };
    return { values: st?.p_burning_now ?? [], mode: 'risk' };
  }, [visMode, terr, obs, st]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3 border-b border-[var(--border-subtle)] pb-4">
        <div>
          <div className="font-mono text-[10px] tracking-[0.16em] text-[#F97316] uppercase">
            02 · WILDFIRE DIGITAL TWIN
          </div>
          <h1 className="font-serif text-3xl sm:text-4xl mt-1">Interactive Geospatial Simulation Workspace</h1>
          <p className="text-xs text-[var(--text-secondary)] mt-1">
            Visualise validated CA spread, causal sensor heatmaps, and inspect cell history with the Temporal Intelligence Lens.
          </p>
        </div>

        <div className="flex border border-[var(--border-subtle)] bg-[var(--bg-secondary)]">
          <button
            type="button"
            onClick={() => setTab('causal')}
            className={`px-3 py-2 font-mono text-[10px] ${
              tab === 'causal' ? 'bg-[#F97316]/20 text-[#F3F1E7] border-b-2 border-[#F97316]' : 'text-[var(--text-secondary)]'
            }`}
          >
            BLACKOUT &amp; TEMPORAL LENS
          </button>
          <button
            type="button"
            onClick={() => setTab('sandbox')}
            className={`px-3 py-2 font-mono text-[10px] ${
              tab === 'sandbox' ? 'bg-[#F97316]/20 text-[#F3F1E7] border-b-2 border-[#F97316]' : 'text-[var(--text-secondary)]'
            }`}
          >
            3D TWIN &amp; WEATHER CONTROLS
          </button>
        </div>
      </div>

      {tab === 'sandbox' ? (
        <Suspense fallback={<SkeletonBlock className="h-[480px]" />}>
          <LegacySimulationDashboard variant="simulation" />
        </Suspense>
      ) : (
        <div className="grid lg:grid-cols-12 gap-4">
          <PanelCard className="lg:col-span-7 space-y-4">
            <PanelHeader
              title="SCIENTIFIC CANVAS VIEWPORT"
              meta={`${activeScenarioId} · STEP ${activeStep}`}
              right={<IntegrityBadge status={st?.integrity?.includes('CAL01') ? 'Retrospectively evaluated' : 'Model-estimated'} />}
            />

            <div className="flex flex-wrap gap-1.5">
              {(
                [
                  ['terrain', 'Standard Terrain'],
                  ['heat', 'Thermal Signal'],
                  ['observed', 'Observation View'],
                  ['model', 'Model Estimate'],
                  ['uncertainty', 'Uncertainty View'],
                  ['historical', 'Historical Cumulative'],
                ] as const
              ).map(([m, label]) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => setVisMode(m)}
                  className={`px-2.5 py-1.5 border font-mono text-[10px] ${
                    visMode === m
                      ? 'border-[#F97316] bg-[#F97316]/15 text-[#F3F1E7]'
                      : 'border-[var(--border-subtle)] bg-[var(--bg-secondary)] text-[var(--text-secondary)]'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>

            {stateQ.isLoading ? (
              <SkeletonBlock className="h-[380px]" />
            ) : (
              <TerrainCanvas
                values={values}
                mode={mode}
                selectedCell={selectedCell}
                onSelectCell={setSelectedCell}
                conflictIndices={obs?.conflict_cell_indices ?? []}
                missingMask={missingMask}
                showGridLines={showGridLines}
                ariaLabel="Digital Twin 64x64 Canvas"
              />
            )}

            <div className="pt-2 border-t border-[var(--border-subtle)]">
              <div className="flex items-center justify-between font-mono text-[10px] text-[var(--text-secondary)] mb-2">
                <span>TIMELINE SCRUBBER (T+{activeStep * 10} MIN)</span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => setCheckpointStep(checkpoints[Math.min(checkpoints.length - 1, Math.max(0, checkpoints.indexOf(activeStep)) + 1)])}
                    className="inline-flex items-center gap-1 border border-[var(--border-subtle)] px-2 py-0.5 text-[#A8D5BA]"
                  >
                    <Play size={11} /> STEP NEXT
                  </button>
                  <button
                    type="button"
                    onClick={() => setCheckpointStep(checkpoints[0])}
                    className="inline-flex items-center gap-1 border border-[var(--border-subtle)] px-2 py-0.5"
                  >
                    <RotateCcw size={11} /> RESET
                  </button>
                </div>
              </div>
              <input
                type="range"
                min={0}
                max={checkpoints.length - 1}
                value={Math.max(0, checkpoints.indexOf(activeStep))}
                onChange={(e) => setCheckpointStep(checkpoints[Number(e.target.value)] ?? checkpoints[0])}
                aria-label="Simulation checkpoint scrubber"
                className="w-full accent-[#F97316]"
              />
              <div className="flex justify-between font-mono text-[9px] text-[var(--text-secondary)] mt-1">
                {checkpoints.map((cp) => (
                  <button key={cp} type="button" onClick={() => setCheckpointStep(cp)} className={cp === activeStep ? 'text-[#F97316]' : ''}>
                    T+{cp * 10}m
                  </button>
                ))}
              </div>
            </div>
          </PanelCard>

          {/* Cell Inspector + Temporal Intelligence Lens */}
          <div className="lg:col-span-5 space-y-4">
            <PanelCard>
              <PanelHeader
                title="CELL INSPECTOR"
                meta={`${coordToCellId(selectedCell.row, selectedCell.col)} · ${formatLocalMetres(selectedCell.row, selectedCell.col)}`}
              />
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 font-mono text-xs">
                <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2.5">
                  <div className="text-[9px] text-[var(--text-secondary)]">ELEVATION</div>
                  <div className="mt-1">{terr ? `${terr.elevation_m[idx]?.toFixed(1)} m` : '—'}</div>
                </div>
                <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2.5">
                  <div className="text-[9px] text-[var(--text-secondary)]">SLOPE</div>
                  <div className="mt-1">{terr ? `${terr.slope_deg[idx]?.toFixed(1)}°` : '—'}</div>
                </div>
                <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2.5">
                  <div className="text-[9px] text-[var(--text-secondary)]">FUEL / MOIST</div>
                  <div className="mt-1">
                    {terr ? `${Math.round((terr.fuel[idx] ?? 0) * 100)}% / ${Math.round((terr.moisture[idx] ?? 0) * 100)}%` : '—'}
                  </div>
                </div>
                <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2.5">
                  <div className="text-[9px] text-[var(--text-secondary)]">OBS THERMAL</div>
                  <div className="mt-1 text-[#A8D5BA]">
                    {obs?.observed_grid?.[idx] !== null && obs?.observed_grid?.[idx] !== undefined
                      ? `${Math.round((obs.observed_grid[idx] as number) * 100)}%`
                      : 'MISSING DATA'}
                  </div>
                </div>
                <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2.5">
                  <div className="text-[9px] text-[var(--text-secondary)]">MODEL BURN P</div>
                  <div className="mt-1 text-[#F97316]">
                    {st?.p_burning_now ? `${Math.round((st.p_burning_now[idx] ?? 0) * 100)}%` : '—'}
                  </div>
                </div>
                <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2.5">
                  <div className="text-[9px] text-[var(--text-secondary)]">UNCERTAINTY</div>
                  <div className="mt-1 text-[#EAB54D]">
                    {st?.uncertainty ? `${Math.round((st.uncertainty[idx] ?? 0) * 100)}%` : '—'}
                  </div>
                </div>
              </div>
            </PanelCard>

            <PanelCard>
              <PanelHeader
                title="TEMPORAL INTELLIGENCE LENS"
                meta={`${coordToCellId(selectedCell.row, selectedCell.col)} ACROSS STEPS`}
              />
              <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] divide-y divide-[var(--border-subtle)]/50 font-mono text-[10px]">
                <div className="grid grid-cols-5 px-2.5 py-1.5 text-[var(--text-secondary)]">
                  <span>STEP</span>
                  <span>OBS</span>
                  <span>P(BURN)</span>
                  <span>P(AFF)</span>
                  <span>UNCERT</span>
                </div>
                {checkpoints.map((cp, i) => {
                  const data = temporalQueries[i]?.data;
                  const obsV = data?.observed_grid?.[idx];
                  const pb = data?.p_burning_now?.[idx];
                  const pa = data?.p_affected_now?.[idx];
                  const un = data?.uncertainty?.[idx];
                  return (
                    <button
                      key={cp}
                      type="button"
                      onClick={() => setCheckpointStep(cp)}
                      className={`w-full grid grid-cols-5 px-2.5 py-2 text-left hover:bg-[var(--bg-surface)] ${
                        cp === activeStep ? 'bg-[#F97316]/12 text-[#F3F1E7]' : 'text-[var(--text-secondary)]'
                      }`}
                    >
                      <span>T+{cp * 10}m</span>
                      <span>{obsV !== null && obsV !== undefined ? `${Math.round(obsV * 100)}%` : 'UNKNOWN'}</span>
                      <span className="text-[#F97316]">{pb !== undefined ? `${Math.round(pb * 100)}%` : '…'}</span>
                      <span className="text-[#A8D5BA]">{pa !== undefined ? `${Math.round(pa * 100)}%` : '…'}</span>
                      <span className="text-[#EAB54D]">{un !== undefined ? `${Math.round(un * 100)}%` : '…'}</span>
                    </button>
                  );
                })}
              </div>
            </PanelCard>
          </div>
        </div>
      )}
    </div>
  );
}
