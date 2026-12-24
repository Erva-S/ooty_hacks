import { useEffect, useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Maximize2, Minimize2, Pause, Play, RotateCcw, SkipBack, SkipForward } from 'lucide-react';
import { TerrainCanvas, type TerrainCanvasMode } from '../../components/maps/TerrainCanvas';
import { IntegrityBadge, PanelCard, PanelHeader, SkeletonBlock } from '../../components/ui/Primitives';
import { cellIdToCoord, coordToCellId, formatLocalMetres } from '../../lib/utils';
import { platformApi } from '../../services/platformApi';
import { usePlatformStore } from '../../stores/platformStore';

const BLACKOUT_CHECKPOINTS = [18, 30, 42, 54, 66];
const SYNTHETIC_STEPS = [0, 3, 6, 9, 12, 15, 18];

type LayerId =
  | 'elevation'
  | 'vegetation'
  | 'moisture'
  | 'observations'
  | 'risk'
  | 'state'
  | 'coverage'
  | 'uncertainty';

const LAYERS: Array<{ id: LayerId; label: string; mode: TerrainCanvasMode }> = [
  { id: 'state', label: 'Model / Incident State', mode: 'risk' },
  { id: 'risk', label: 'Model-Estimated Risk (+30m)', mode: 'risk' },
  { id: 'observations', label: 'Environmental Observations', mode: 'observed' },
  { id: 'uncertainty', label: 'Prediction Uncertainty', mode: 'uncertainty' },
  { id: 'coverage', label: 'Observation Coverage', mode: 'observed' },
  { id: 'elevation', label: 'Terrain Elevation', mode: 'terrain' },
  { id: 'vegetation', label: 'Vegetation Fuel Density', mode: 'vegetation' },
  { id: 'moisture', label: 'Fuel Moisture', mode: 'moisture' },
];

export default function DashboardPage() {
  const {
    activeScenarioId,
    checkpointStep,
    setCheckpointStep,
    selectedCell,
    setSelectedCell,
    confidenceLens,
    setConfidenceLens,
    showGridLines,
    playbackSpeed,
    updatePreferences,
  } = usePlatformStore();

  const checkpoints = activeScenarioId === 'steady' ? SYNTHETIC_STEPS : BLACKOUT_CHECKPOINTS;
  const activeStep = checkpoints.includes(checkpointStep) ? checkpointStep : checkpoints[Math.min(2, checkpoints.length - 1)];

  const [activeLayer, setActiveLayer] = useState<LayerId>('state');
  const [showResourcesOverlay, setShowResourcesOverlay] = useState(true);
  const [fullscreen, setFullscreen] = useState(false);
  const [playing, setPlaying] = useState(false);

  const terrainQ = useQuery({ queryKey: ['terrain', 'blackout'], queryFn: () => platformApi.terrain('blackout') });
  const stateQ = useQuery({
    queryKey: ['simState', activeScenarioId, activeStep],
    queryFn: () => platformApi.simulationState(activeScenarioId, activeStep),
  });
  const obsQ = useQuery({
    queryKey: ['observations', activeScenarioId, activeStep],
    queryFn: () => platformApi.observations(activeScenarioId, activeStep),
  });
  const resQ = useQuery({
    queryKey: ['resources', activeScenarioId, activeStep],
    queryFn: () => platformApi.resources(activeScenarioId, activeStep),
  });

  useEffect(() => {
    if (!playing) return;
    const ms = Math.round(1400 / playbackSpeed);
    const id = window.setInterval(() => {
      const idx = checkpoints.indexOf(activeStep);
      const next = checkpoints[(idx + 1) % checkpoints.length];
      setCheckpointStep(next);
    }, ms);
    return () => window.clearInterval(id);
  }, [playing, playbackSpeed, activeStep, checkpoints, setCheckpointStep]);

  const st = stateQ.data;
  const obs = obsQ.data;
  const terr = terrainQ.data;
  const resources = resQ.data?.resources ?? [];

  const gridValues = useMemo<Array<number | null>>(() => {
    if (activeLayer === 'elevation') return terr?.elevation_m ?? [];
    if (activeLayer === 'vegetation') return terr?.fuel ?? [];
    if (activeLayer === 'moisture') return terr?.moisture ?? [];
    if (activeLayer === 'observations') return obs?.observed_grid ?? [];
    if (activeLayer === 'coverage') return (obs?.observed_grid ?? []).map((v) => (v === null ? null : 1));
    if (activeLayer === 'uncertainty') return st?.uncertainty ?? [];
    if (activeLayer === 'risk') return st?.p_new_30m ?? st?.risk_grid ?? [];
    return st?.p_burning_now ?? st?.state_grid ?? [];
  }, [activeLayer, terr, obs, st]);

  const missingMask = useMemo(() => {
    if (
      activeScenarioId !== 'steady' &&
      (activeLayer === 'observations' || activeLayer === 'coverage' || activeLayer === 'uncertainty' || confidenceLens)
    ) {
      return (obs?.observed_grid ?? []).map((v) => v === null);
    }
    return undefined;
  }, [activeScenarioId, activeLayer, obs, confidenceLens]);

  const markers = useMemo(() => {
    if (!showResourcesOverlay) return [];
    return resources.map((r) => {
      const coord = cellIdToCoord(r.target_cell ?? r.start_cell);
      return { id: r.unit_id, row: coord.row, col: coord.col, color: r.target_cell ? '#A8D5BA' : '#EAB54D' };
    });
  }, [resources, showResourcesOverlay]);

  const metrics = useMemo(() => {
    const pBurn = st?.p_burning_now ?? [];
    const pAff = st?.p_affected_now ?? [];
    const unc = st?.uncertainty ?? [];
    const expectedBurnCells = pBurn.reduce((a, b) => a + b, 0);
    const expectedAffCells = pAff.reduce((a, b) => a + b, 0);
    const highRiskCount = pBurn.filter((v) => v >= 0.5).length;
    const meanUnc = unc.length ? unc.reduce((a, b) => a + b, 0) / unc.length : 0;
    const obsPositive = (obs?.observed_grid ?? []).filter((v) => v !== null && v >= 0.35).length;
    const assigned = resources.filter((r) => r.target_cell !== null).length;
    return {
      observedAreaHa: obsPositive,
      estimatedAreaHa: expectedAffCells > 0 ? expectedAffCells : st?.burned_hectares ?? 0,
      activeBurning: expectedBurnCells > 0 ? expectedBurnCells : st?.active_burning_cells ?? 0,
      highRiskCount,
      coveragePct: obs?.coverage_pct ?? 0,
      meanUnc,
      assigned,
      totalUnits: resources.length,
    };
  }, [st, obs, resources]);

  const selectedIdx = selectedCell.row * 64 + selectedCell.col;
  const selectedObsVal = obs?.observed_grid?.[selectedIdx] ?? null;
  const selectedMode = LAYERS.find((l) => l.id === activeLayer)?.mode ?? 'risk';

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3 border-b border-[var(--border-subtle)] pb-4">
        <div>
          <div className="font-mono text-[10px] tracking-[0.16em] text-[var(--intelligence-accent)] uppercase">
            01 · MISSION OVERVIEW
          </div>
          <h1 className="font-serif text-3xl sm:text-4xl mt-1 text-[var(--text-primary)]">
            Operational Situational Intelligence
          </h1>
          <p className="text-xs text-[var(--text-secondary)] mt-1">
            Scenario <span className="font-mono text-[var(--text-primary)]">{activeScenarioId}</span> · Checkpoint{' '}
            <span className="font-mono text-[var(--text-primary)]">T+{activeStep * 10} min</span> · Local Grid (6,400m × 6,400m)
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setConfidenceLens(!confidenceLens)}
            className={`px-3 py-1.5 border font-mono text-[10px] uppercase ${
              confidenceLens
                ? 'border-[#EAB54D] bg-[#EAB54D]/20 text-[#EAB54D]'
                : 'border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)]'
            }`}
          >
            {confidenceLens ? 'CONFIDENCE LENS: ON' : 'CONFIDENCE LENS: OFF'}
          </button>
          <IntegrityBadge status={activeScenarioId === 'CAL01' ? 'Retrospectively evaluated' : 'Model-estimated'} />
        </div>
      </div>

      {/* Top Calculated Metrics */}
      <div className="grid grid-cols-2 sm:grid-cols-4 xl:grid-cols-8 gap-2.5">
        {[
          { label: 'OBS AFFECTED', val: `${metrics.observedAreaHa} ha`, tag: 'Measured' },
          { label: 'EST AFFECTED', val: `${metrics.estimatedAreaHa.toFixed(1)} ha`, tag: 'Model-estimated' },
          { label: 'EST BURNING', val: `${metrics.activeBurning.toFixed(1)} cells`, tag: 'Model-estimated' },
          { label: 'HIGH-RISK CELLS', val: `${metrics.highRiskCount}`, tag: 'p >= 0.50' },
          { label: 'UNITS ASSIGNED', val: `${metrics.assigned} / ${metrics.totalUnits}`, tag: 'U1–U6 Fleet' },
          { label: 'OBS COVERAGE', val: `${metrics.coveragePct.toFixed(1)}%`, tag: `${obs?.observed_cells_count ?? 0}/4096` },
          { label: 'MEAN UNCERTAINTY', val: `${(metrics.meanUnc * 100).toFixed(1)}%`, tag: `${obs?.conflict_cells_count ?? 0} conflicts` },
          { label: 'TIMESTAMP', val: `T+${activeStep * 10}m`, tag: `Step ${activeStep}` },
        ].map((m) => (
          <div key={m.label} className="border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3">
            <div className="font-mono text-[9px] tracking-[0.12em] text-[var(--text-secondary)]">{m.label}</div>
            <div className="font-mono text-lg font-medium text-[var(--text-primary)] mt-1">{m.val}</div>
            <div className="font-mono text-[9px] text-[var(--intelligence-accent)] mt-0.5">{m.tag}</div>
          </div>
        ))}
      </div>

      {/* Map-first layout */}
      <div className={fullscreen ? 'fixed inset-4 z-50 bg-[var(--bg-primary)] border border-[var(--border-subtle)] p-4 overflow-y-auto grid lg:grid-cols-12 gap-4' : 'grid lg:grid-cols-12 gap-4'}>
        <PanelCard className="lg:col-span-8 flex flex-col justify-between">
          <PanelHeader
            title="CENTRAL 64×64 INTELLIGENCE MAP"
            meta={`${coordToCellId(selectedCell.row, selectedCell.col)} · ${formatLocalMetres(selectedCell.row, selectedCell.col)}`}
            right={
              <button
                type="button"
                onClick={() => setFullscreen((f) => !f)}
                aria-label={fullscreen ? 'Exit fullscreen map' : 'Fullscreen map'}
                className="inline-flex items-center gap-1 border border-[var(--border-subtle)] px-2 py-1 font-mono text-[10px] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              >
                {fullscreen ? <Minimize2 size={12} /> : <Maximize2 size={12} />}
                <span>{fullscreen ? 'EXIT' : 'EXPAND'}</span>
              </button>
            }
          />

          <div className="grid md:grid-cols-12 gap-4 items-start">
            <div className="md:col-span-4 space-y-1.5">
              <div className="font-mono text-[9px] text-[var(--text-secondary)] tracking-[0.12em] mb-2">MAP LAYERS</div>
              {LAYERS.map((l) => (
                <button
                  key={l.id}
                  type="button"
                  onClick={() => setActiveLayer(l.id)}
                  className={`w-full text-left px-2.5 py-2 border font-mono text-[10px] transition-colors ${
                    activeLayer === l.id
                      ? 'border-[#F97316] bg-[#F97316]/12 text-[#F3F1E7]'
                      : 'border-[var(--border-subtle)] bg-[var(--bg-secondary)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
                  }`}
                >
                  {l.label}
                </button>
              ))}
              <label className="flex items-center justify-between pt-2 text-[11px] font-mono text-[var(--text-secondary)] cursor-pointer">
                <span>RESOURCE MARKERS</span>
                <input
                  type="checkbox"
                  checked={showResourcesOverlay}
                  onChange={(e) => setShowResourcesOverlay(e.target.checked)}
                  className="accent-[#A8D5BA]"
                />
              </label>
            </div>

            <div className="md:col-span-8">
              {stateQ.isLoading || terrainQ.isLoading ? (
                <SkeletonBlock className="h-[380px]" />
              ) : (
                <TerrainCanvas
                  values={gridValues}
                  mode={selectedMode}
                  selectedCell={selectedCell}
                  onSelectCell={setSelectedCell}
                  conflictIndices={obs?.conflict_cell_indices ?? []}
                  missingMask={missingMask}
                  confidenceLens={confidenceLens}
                  uncertaintyValues={st?.uncertainty}
                  markers={markers}
                  showGridLines={showGridLines}
                  ariaLabel="Mission Overview 64x64 Terrain and Risk Grid"
                />
              )}
              <div className="mt-3 flex flex-wrap gap-3 font-mono text-[9px] text-[var(--text-secondary)]">
                <span className="inline-flex items-center gap-1"><i className="w-2.5 h-2.5 bg-[#477A5C]" /> LOW</span>
                <span className="inline-flex items-center gap-1"><i className="w-2.5 h-2.5 bg-[#EAB54D]" /> MODERATE / CONFLICT</span>
                <span className="inline-flex items-center gap-1"><i className="w-2.5 h-2.5 bg-[#F97316]" /> HIGH</span>
                <span className="inline-flex items-center gap-1"><i className="w-2.5 h-2.5 bg-[#DC493A]" /> CRITICAL</span>
                <span className="inline-flex items-center gap-1"><i className="w-2.5 h-2.5 bg-[#2B332E] border border-[#66716B]" /> UNKNOWN / BLACKOUT</span>
              </div>
            </div>
          </div>
        </PanelCard>

        {/* Right Intelligence Panel */}
        <PanelCard className="lg:col-span-4 space-y-4">
          <PanelHeader
            title="SCENARIO & SENSOR INTELLIGENCE"
            right={<IntegrityBadge status="Measured" />}
          />

          <div className="grid grid-cols-2 gap-2 text-xs">
            <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2.5">
              <div className="font-mono text-[9px] text-[var(--text-secondary)]">WIND ESTIMATE</div>
              <div className="font-mono text-sm mt-1">
                {st?.wind_estimate ? `${st.wind_estimate.wind_speed_m_s.toFixed(1)} m/s @ ${st.wind_estimate.wind_from_deg.toFixed(0)}°` : 'Calm'}
              </div>
            </div>
            <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2.5">
              <div className="font-mono text-[9px] text-[var(--text-secondary)]">SELECTED CELL</div>
              <div className="font-mono text-sm mt-1">
                {coordToCellId(selectedCell.row, selectedCell.col)} ·{' '}
                {selectedObsVal !== null ? `${Math.round(selectedObsVal * 100)}% OBS` : 'UNOBSERVED'}
              </div>
            </div>
          </div>

          <div>
            <div className="font-mono text-[9px] text-[var(--text-secondary)] tracking-[0.12em] mb-1.5">
              DATA QUALITY &amp; CAUSAL PACKETS
            </div>
            <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] divide-y divide-[var(--border-subtle)]/50 max-h-44 overflow-y-auto">
              {(obs?.thermal_packets ?? []).slice(0, 6).map((p) => (
                <div key={p.packet_id} className="px-2.5 py-1.5 flex justify-between items-center font-mono text-[10px]">
                  <span>{p.source_id} · {p.cell_id} (T{p.available_step})</span>
                  <span className={p.conflict ? 'text-[#EAB54D]' : 'text-[#A8D5BA]'}>
                    {(p.thermal_value * 100).toFixed(0)}% {p.conflict ? 'CONFLICT' : ''}
                  </span>
                </div>
              ))}
            </div>
          </div>

          <div>
            <div className="font-mono text-[9px] text-[var(--text-secondary)] tracking-[0.12em] mb-1.5">
              RESOURCE AVAILABILITY
            </div>
            <div className="space-y-1.5 max-h-44 overflow-y-auto">
              {resources.map((r) => (
                <div key={r.unit_id} className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-2.5 py-1.5 flex justify-between items-center text-[11px] font-mono">
                  <span>{r.unit_id} → {r.target_cell ?? 'STANDBY'}</span>
                  <span className="text-[var(--intelligence-accent)]">{r.eta_min ? `${r.eta_min}m` : 'READY'}</span>
                </div>
              ))}
            </div>
          </div>
        </PanelCard>
      </div>

      {/* Bottom Synchronized Historical Playback Timeline */}
      <PanelCard>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <button
              type="button"
              aria-label="Previous checkpoint"
              onClick={() => {
                const idx = checkpoints.indexOf(activeStep);
                setCheckpointStep(checkpoints[Math.max(0, idx - 1)]);
              }}
              className="p-2 border border-[var(--border-subtle)] bg-[var(--bg-secondary)]"
            >
              <SkipBack size={14} />
            </button>
            <button
              type="button"
              aria-label={playing ? 'Pause playback' : 'Play timeline'}
              onClick={() => setPlaying((p) => !p)}
              className="p-2 border border-[#F97316] bg-[#F97316]/15 text-[#F97316]"
            >
              {playing ? <Pause size={14} /> : <Play size={14} />}
            </button>
            <button
              type="button"
              aria-label="Next checkpoint"
              onClick={() => {
                const idx = checkpoints.indexOf(activeStep);
                setCheckpointStep(checkpoints[Math.min(checkpoints.length - 1, idx + 1)]);
              }}
              className="p-2 border border-[var(--border-subtle)] bg-[var(--bg-secondary)]"
            >
              <SkipForward size={14} />
            </button>
            <button
              type="button"
              aria-label="Reset checkpoint"
              onClick={() => {
                setPlaying(false);
                setCheckpointStep(checkpoints[0]);
              }}
              className="p-2 border border-[var(--border-subtle)] bg-[var(--bg-secondary)]"
            >
              <RotateCcw size={14} />
            </button>

            <label className="ml-2 flex items-center gap-1.5 font-mono text-[10px] text-[var(--text-secondary)]">
              <span>SPEED</span>
              <select
                value={playbackSpeed}
                onChange={(e) => updatePreferences({ playback_speed: Number(e.target.value) })}
                className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-2 py-1 text-[var(--text-primary)]"
              >
                <option value={0.5}>0.5x</option>
                <option value={1}>1x</option>
                <option value={2}>2x</option>
              </select>
            </label>
          </div>

          <div className="flex flex-wrap gap-1.5">
            {checkpoints.map((cp) => (
              <button
                key={cp}
                type="button"
                onClick={() => setCheckpointStep(cp)}
                className={`px-3 py-1.5 border font-mono text-[10px] ${
                  activeStep === cp
                    ? 'border-[#F97316] bg-[#F97316]/20 text-[#F3F1E7]'
                    : 'border-[var(--border-subtle)] bg-[var(--bg-secondary)] text-[var(--text-secondary)]'
                }`}
              >
                STEP {cp} ({cp * 10}m)
              </button>
            ))}
          </div>
        </div>
      </PanelCard>
    </div>
  );
}
