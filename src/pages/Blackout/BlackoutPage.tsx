import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { AlertTriangle, Eye, Layers, ShieldAlert } from 'lucide-react';
import { TerrainCanvas } from '../../components/maps/TerrainCanvas';
import {
  EmptyState,
  InfoTooltip,
  IntegrityBadge,
  PanelCard,
  PanelHeader,
  SkeletonBlock,
} from '../../components/ui/Primitives';
import { cellIdToCoord, coordToCellId, formatLocalMetres } from '../../lib/utils';
import { platformApi } from '../../services/platformApi';
import { usePlatformStore } from '../../stores/platformStore';

const BLACKOUT_SCENARIOS = ['CAL01', 'BLIND01', 'BLIND02'] as const;
const CHECKPOINTS = [18, 30, 42, 54, 66] as const;

export default function BlackoutPage() {
  const {
    activeScenarioId,
    setActiveScenarioId,
    checkpointStep,
    setCheckpointStep,
    confidenceLens,
    setConfidenceLens,
    selectedCell,
    setSelectedCell,
    showGridLines,
  } = usePlatformStore();

  const blackoutScenario = BLACKOUT_SCENARIOS.includes(activeScenarioId as (typeof BLACKOUT_SCENARIOS)[number])
    ? activeScenarioId
    : 'BLIND01';

  const [conflictsOnly, setConflictsOnly] = useState(false);
  const [sourceFilter, setSourceFilter] = useState('ALL');
  const [estimateTarget, setEstimateTarget] = useState<'p_affected_now' | 'p_burning_now' | 'p_new_30m' | 'p_new_60m'>(
    'p_affected_now',
  );
  const [showRealityGap, setShowRealityGap] = useState(false);

  const scenariosQ = useQuery({
    queryKey: ['scenarios'],
    queryFn: () => platformApi.scenarios(),
  });

  const obsQ = useQuery({
    queryKey: ['blackout-observations', blackoutScenario, checkpointStep, conflictsOnly],
    queryFn: () => platformApi.observations(blackoutScenario, checkpointStep, conflictsOnly),
  });

  const stateQ = useQuery({
    queryKey: ['blackout-state', blackoutScenario, checkpointStep],
    queryFn: () => platformApi.simulationState(blackoutScenario, checkpointStep),
  });

  const uncQ = useQuery({
    queryKey: ['blackout-uncertainty', blackoutScenario, checkpointStep],
    queryFn: () => platformApi.intelligenceUncertainty(blackoutScenario, checkpointStep),
  });

  const currentCatalogMeta = useMemo(
    () => scenariosQ.data?.find((s) => s.scenario_id === blackoutScenario),
    [scenariosQ.data, blackoutScenario],
  );

  const selectedCellIdx = selectedCell.row * 64 + selectedCell.col;
  const selectedCellId = coordToCellId(selectedCell.row, selectedCell.col);

  const cellEvidenceQ = useQuery({
    queryKey: ['blackout-cell-evidence', blackoutScenario, checkpointStep, selectedCellId],
    queryFn: () => platformApi.observationsByCell(blackoutScenario, checkpointStep, selectedCellId),
  });

  const estimateGrid = useMemo(() => {
    const s = stateQ.data;
    if (!s) return new Array<number>(4096).fill(0);
    if (estimateTarget === 'p_burning_now') return s.p_burning_now ?? [];
    if (estimateTarget === 'p_new_30m') return s.p_new_30m ?? [];
    if (estimateTarget === 'p_new_60m') return s.p_new_60m ?? [];
    return s.p_affected_now ?? [];
  }, [stateQ.data, estimateTarget]);

  const evidencePacketsForCell = useMemo(() => {
    const cellFeed = cellEvidenceQ.data?.thermal_packets;
    if (cellFeed && cellFeed.length > 0) return cellFeed;
    const pkts = obsQ.data?.thermal_packets ?? [];
    return pkts.filter((p) => p.cell_id === selectedCellId);
  }, [cellEvidenceQ.data, obsQ.data, selectedCellId]);

  const filteredTablePackets = useMemo(() => {
    const pkts = obsQ.data?.thermal_packets ?? [];
    if (sourceFilter === 'ALL') return pkts;
    return pkts.filter((p) => p.source_id === sourceFilter);
  }, [obsQ.data, sourceFilter]);

  const realityGapGrid = useMemo(() => {
    if (blackoutScenario !== 'CAL01' || !stateQ.data?.cal01_truth_affected || !stateQ.data?.p_affected_now) {
      return null;
    }
    const truth = stateQ.data.cal01_truth_affected;
    const pred = stateQ.data.p_affected_now;
    // Signed error normalized across baseline (-1..+1): >0 indicates missed burn vs truth, <0 false alarm
    return truth.map((t, i) => Number((t - (pred[i] ?? 0)).toFixed(3)));
  }, [blackoutScenario, stateQ.data]);

  const loading = obsQ.isLoading || stateQ.isLoading || uncQ.isLoading;

  return (
    <div className="space-y-4">
      {/* Header & Causal Gate Controls */}
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[var(--border-subtle)] pb-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-[10px] tracking-[0.16em] uppercase text-[#EAB54D]">
              04 / THE BLACKOUT LABORATORY
            </span>
            <IntegrityBadge status={blackoutScenario === 'CAL01' ? 'Retrospectively evaluated' : 'Model-estimated'} />
            <span className="font-mono text-[10px] border border-[var(--border-subtle)] px-2 py-0.5 text-[var(--text-secondary)]">
              DATA CUTOFF: Step &lt;= {checkpointStep}
            </span>
          </div>
          <h1 className="mt-1 font-serif text-3xl text-[var(--text-primary)]">
            Missing Sensor Data &amp; Uncertainty Lab
          </h1>
          <p className="mt-1 text-xs text-[var(--text-secondary)] max-w-3xl">
            {String(currentCatalogMeta?.name ?? blackoutScenario)} · Shows only sensor reports received by step {checkpointStep}. Missing areas stay clearly marked UNKNOWN, and blind test answers stay hidden.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center border border-[var(--border-subtle)] bg-[var(--bg-secondary)]">
            {BLACKOUT_SCENARIOS.map((sid) => (
              <button
                key={sid}
                type="button"
                onClick={() => setActiveScenarioId(sid)}
                className={`px-3 py-1.5 font-mono text-[11px] transition-colors ${
                  blackoutScenario === sid
                    ? 'bg-[#477A5C]/25 text-[#A8D5BA] font-semibold'
                    : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
                }`}
              >
                {sid}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={() => setConfidenceLens(!confidenceLens)}
            aria-pressed={confidenceLens}
            className={`inline-flex items-center gap-1.5 border px-3 py-1.5 font-mono text-[11px] transition-colors ${
              confidenceLens
                ? 'border-[#EAB54D] bg-[#EAB54D]/15 text-[#EAB54D]'
                : 'border-[var(--border-subtle)] bg-[var(--bg-secondary)] text-[var(--text-primary)]'
            }`}
          >
            <Eye className="w-3.5 h-3.5" />
            Confidence Lens: {confidenceLens ? 'ON' : 'OFF'}
          </button>
        </div>
      </div>

      {/* Checkpoint Step Selector Bar */}
      <PanelCard className="p-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-[var(--text-secondary)]">
              Checkpoints (10-min intervals):
            </span>
            {CHECKPOINTS.map((cp) => (
              <button
                key={cp}
                type="button"
                onClick={() => setCheckpointStep(cp)}
                className={`border px-3 py-1 font-mono text-xs transition-colors ${
                  checkpointStep === cp
                    ? 'border-[#F97316] bg-[#F97316]/15 text-[#F97316]'
                    : 'border-[var(--border-subtle)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
                }`}
              >
                Step {cp} ({cp * 10}m)
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-4 font-mono text-[11px]">
            <span>
              Coverage: <strong className="text-[#A8D5BA]">{obsQ.data?.coverage_pct ?? '—'}%</strong>
            </span>
            <span>
              Packets:{' '}
              <strong className="text-[var(--text-primary)]">{obsQ.data?.thermal_packet_count ?? '—'}</strong>
            </span>
            <span>
              Conflicts:{' '}
              <strong className="text-[#EAB54D]">{obsQ.data?.conflict_cells_count ?? '—'}</strong>
            </span>
          </div>
        </div>
      </PanelCard>

      {/* Three-Panel Intelligence Workspace */}
      {loading ? (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <SkeletonBlock className="h-96" />
          <SkeletonBlock className="h-96" />
          <SkeletonBlock className="h-96" />
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {/* Panel A: Observed Reality */}
          <PanelCard>
            <PanelHeader
              title="Panel A · Observed Reality"
              meta={`${obsQ.data?.observed_cells_count ?? 0}/4096 cells`}
              right={<IntegrityBadge status="Measured" />}
            />
            <TerrainCanvas
              values={obsQ.data?.observed_grid ?? []}
              mode="observed"
              selectedCell={selectedCell}
              onSelectCell={setSelectedCell}
              missingMask={uncQ.data?.missing_observation_mask}
              conflictIndices={obsQ.data?.conflict_cell_indices}
              showGridLines={showGridLines}
              ariaLabel="Panel A Observed Reality Grid"
            />
            <div className="mt-3 flex flex-wrap gap-3 font-mono text-[10px] text-[var(--text-secondary)]">
              <span className="inline-flex items-center gap-1">
                <span className="w-2.5 h-2.5 bg-[#DC493A]" /> High Thermal
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="w-2.5 h-2.5 bg-[#477A5C]" /> Low Thermal
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="w-2.5 h-2.5 bg-[#EAB54D]" /> Sensor Conflict
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="w-2.5 h-2.5 bg-[#2B332E]" /> Unobserved / Blackout
              </span>
            </div>
          </PanelCard>

          {/* Panel B: Estimated Reality */}
          <PanelCard>
            <PanelHeader
              title="Panel B · Estimated Reality"
              meta={estimateTarget}
              right={<IntegrityBadge status="Model-estimated" />}
            />
            <div className="flex flex-wrap gap-1.5 mb-3">
              {(
                [
                  ['p_affected_now', 'Affected Now'],
                  ['p_burning_now', 'Burning Now'],
                  ['p_new_30m', '+30m Spread'],
                  ['p_new_60m', '+60m Spread'],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setEstimateTarget(key)}
                  className={`border px-2 py-0.5 font-mono text-[10px] ${
                    estimateTarget === key
                      ? 'border-[#A8D5BA] bg-[#477A5C]/25 text-[#A8D5BA]'
                      : 'border-[var(--border-subtle)] text-[var(--text-secondary)]'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
            <TerrainCanvas
              values={estimateGrid}
              mode="risk"
              selectedCell={selectedCell}
              onSelectCell={setSelectedCell}
              missingMask={uncQ.data?.missing_observation_mask}
              conflictIndices={obsQ.data?.conflict_cell_indices}
              confidenceLens={confidenceLens}
              uncertaintyValues={uncQ.data?.uncertainty_grid}
              showGridLines={showGridLines}
              ariaLabel="Panel B Estimated Reality Grid"
            />
            <div className="mt-3 flex flex-wrap gap-3 font-mono text-[10px] text-[var(--text-secondary)]">
              <span className="inline-flex items-center gap-1">
                <span className="w-2.5 h-2.5 bg-[#DC493A]" /> &gt;=75%
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="w-2.5 h-2.5 bg-[#F97316]" /> 50–74%
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="w-2.5 h-2.5 bg-[#EAB54D]" /> 25–49%
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="w-2.5 h-2.5 bg-[#66716B]" /> Unobserved Gap
              </span>
              {confidenceLens && <span className="text-[#EAB54D]">Shading shows heuristic uncertainty, not a calibrated confidence probability.</span>}
            </div>
          </PanelCard>

          {/* Panel C: Uncertainty & Conflicts */}
          <PanelCard>
            <PanelHeader
              title="Panel C · Uncertainty & Gap"
              meta={`Mean ${(uncQ.data?.mean_uncertainty ?? 0).toFixed(3)}`}
              right={
                <InfoTooltip text="Combines observation absence/staleness, sensor conflicts, and burn ambiguity. Unmonitored blackout cells stay high-uncertainty." />
              }
            />
            <TerrainCanvas
              values={uncQ.data?.uncertainty_grid ?? []}
              mode="uncertainty"
              selectedCell={selectedCell}
              onSelectCell={setSelectedCell}
              conflictIndices={uncQ.data?.conflict_cell_indices}
              showGridLines={showGridLines}
              ariaLabel="Panel C Uncertainty Grid"
            />
            <div className="mt-3 grid grid-cols-2 gap-2 font-mono text-[10px]">
              <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2">
                <div className="text-[var(--text-secondary)]">MISSING CELLS</div>
                <div className="text-sm text-[var(--text-primary)]">{uncQ.data?.missing_cells_count ?? '—'}</div>
              </div>
              <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2">
                <div className="text-[var(--text-secondary)]">CONFLICT CELLS</div>
                <div className="text-sm text-[#EAB54D]">{uncQ.data?.conflict_cell_indices.length ?? '—'}</div>
              </div>
            </div>
          </PanelCard>
        </div>
      )}

      {/* Evidence Trail + Reality Gap */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Innovation: Evidence Trail */}
        <PanelCard>
          <PanelHeader
            title={`Evidence Trail · Cell ${selectedCellId}`}
            meta={formatLocalMetres(selectedCell.row, selectedCell.col)}
            right={
              <span className="font-mono text-[10px] text-[#A8D5BA]">
                P(affected)={(stateQ.data?.p_affected_now?.[selectedCellIdx] ?? 0).toFixed(3)} · U=
                {(uncQ.data?.uncertainty_grid?.[selectedCellIdx] ?? 0).toFixed(3)}
              </span>
            }
          />
          <div className="grid grid-cols-3 gap-2 mb-3 font-mono text-xs">
            <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2.5">
              <div className="text-[10px] text-[var(--text-secondary)]">EVIDENCE STATUS</div>
              <div className="text-xs mt-0.5 text-[#A8D5BA]">
                {obsQ.data?.conflict_cell_indices.includes(selectedCellIdx)
                  ? 'CONFLICTING'
                  : obsQ.data?.observed_grid?.[selectedCellIdx] !== null &&
                      obsQ.data?.observed_grid?.[selectedCellIdx] !== undefined
                    ? 'OBSERVED'
                    : 'INSUFFICIENT DATA'}
              </div>
            </div>
            <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2.5">
              <div className="text-[10px] text-[var(--text-secondary)]">OBSERVED THERMAL</div>
              <div className="text-sm text-[var(--text-primary)]">
                {obsQ.data?.observed_grid?.[selectedCellIdx] !== null &&
                obsQ.data?.observed_grid?.[selectedCellIdx] !== undefined
                  ? Number(obsQ.data.observed_grid[selectedCellIdx]).toFixed(3)
                  : 'UNKNOWN'}
              </div>
            </div>
            <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2.5">
              <div className="text-[10px] text-[var(--text-secondary)]">P(BURNING) / P(+30M)</div>
              <div className="text-sm text-[#F97316]">
                {((stateQ.data?.p_burning_now?.[selectedCellIdx] ?? 0) * 100).toFixed(1)}% /{' '}
                {((stateQ.data?.p_new_30m?.[selectedCellIdx] ?? 0) * 100).toFixed(1)}%
              </div>
            </div>
          </div>

          {evidencePacketsForCell.length === 0 ? (
            <EmptyState
              title={`No Sensor Reports Yet for ${selectedCellId}`}
              description={`Either no sensor sent data for this spot by step ${checkpointStep}, or click an orange/yellow square on Panel A to inspect its reports.`}
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left font-mono text-[11px]">
                <thead>
                  <tr className="border-b border-[var(--border-subtle)] text-[var(--text-secondary)]">
                    <th className="py-1.5 pr-3">PACKET</th>
                    <th className="py-1.5 pr-3">SOURCE / CSV</th>
                    <th className="py-1.5 pr-3">EVENT→AVAIL</th>
                    <th className="py-1.5 pr-3">THERMAL</th>
                    <th className="py-1.5">REL</th>
                  </tr>
                </thead>
                <tbody>
                  {evidencePacketsForCell.slice(0, 6).map((p) => (
                    <tr key={p.packet_id} className="border-b border-[var(--border-subtle)]/50">
                      <td className="py-1.5 pr-3">{p.packet_id}</td>
                      <td className="py-1.5 pr-3 text-[#A8D5BA]">
                        {p.source_id} <span className="text-[9px] text-[var(--text-secondary)]">({p.validation_status})</span>
                      </td>
                      <td className="py-1.5 pr-3">
                        {p.event_step}→{p.available_step}
                      </td>
                      <td className="py-1.5 pr-3">{p.thermal_value.toFixed(3)}</td>
                      <td className="py-1.5">{p.reliability.toFixed(2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </PanelCard>

        {/* Innovation: Reality Gap */}
        <PanelCard>
          <PanelHeader
            title="Reality Gap · Retrospective Evaluation"
            meta={blackoutScenario === 'CAL01' ? 'CAL01 Official Labelled Truth' : 'Truth Withheld'}
            right={
              blackoutScenario === 'CAL01' ? (
                <button
                  type="button"
                  onClick={() => setShowRealityGap((v) => !v)}
                  className="border border-[#477A5C] bg-[#477A5C]/20 px-2.5 py-1 font-mono text-[10px] text-[#A8D5BA]"
                >
                  {showRealityGap ? 'Hide Gap Map' : 'Reveal CAL01 Truth Gap'}
                </button>
              ) : (
                <IntegrityBadge status="Unavailable" />
              )
            }
          />
          {blackoutScenario !== 'CAL01' ? (
            <EmptyState
              title="Evaluation Ground Truth Protected"
              description={`Scenario ${blackoutScenario} is a blind test case, so true fire answers stay hidden to keep scoring fair. Switch to CAL01 to compare AI guesses against real fire records.`}
              action={
                <button
                  type="button"
                  onClick={() => setActiveScenarioId('CAL01')}
                  className="border border-[#477A5C] bg-[#477A5C]/20 px-3 py-1.5 font-mono text-xs text-[#A8D5BA]"
                >
                  Switch to CAL01 Calibration Scenario
                </button>
              }
            />
          ) : !showRealityGap ? (
            <EmptyState
              title="CAL01 Truth Ready (Protected Behind Toggle)"
              description="Click 'Reveal CAL01 Truth Gap' above to compare AI fire estimates against official CAL01 fire records (calibration_truth.csv)."
            />
          ) : realityGapGrid ? (
            <div className="space-y-2">
              {stateQ.data?.reality_gap_summary && (
                <div className="grid grid-cols-3 gap-2 font-mono text-[10px]">
                  <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2">
                    <div className="text-[var(--text-secondary)]">MAE / RMSE</div>
                    <div className="text-xs text-[var(--text-primary)]">
                      {stateQ.data.reality_gap_summary.mae} / {stateQ.data.reality_gap_summary.rmse}
                    </div>
                  </div>
                  <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2">
                    <div className="text-[var(--text-secondary)]">TRUE AFFECTED</div>
                    <div className="text-xs text-[#A8D5BA]">{stateQ.data.reality_gap_summary.truth_affected_cells} cells</div>
                  </div>
                  <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2">
                    <div className="text-[var(--text-secondary)]">EST AFFECTED</div>
                    <div className="text-xs text-[#F97316]">{stateQ.data.reality_gap_summary.est_affected_cells} cells</div>
                  </div>
                </div>
              )}
              <TerrainCanvas
                values={realityGapGrid}
                mode="difference"
                selectedCell={selectedCell}
                onSelectCell={setSelectedCell}
                showGridLines={showGridLines}
                ariaLabel="CAL01 Reality Gap Map"
              />
              <div className="flex flex-wrap justify-between font-mono text-[10px] text-[var(--text-secondary)]">
                <span className="text-[#DC493A]">■ Red: Under-predicted truth burn (Truth &gt; Est)</span>
                <span className="text-[#477A5C]">■ Green: Over-predicted / false alarm (Est &gt; Truth)</span>
              </div>
            </div>
          ) : (
            <EmptyState
              title="CAL01 Truth Unavailable Offline"
              description="Connect to FastAPI backend to compute cell-level calibration_truth.csv difference residuals."
            />
          )}
        </PanelCard>
      </div>

      {/* Sensor Observation Table */}
      <PanelCard>
        <PanelHeader
          title="Causal Sensor Packet Feed"
          meta={`${filteredTablePackets.length} shown (ordered by recency)`}
          right={
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={sourceFilter}
                onChange={(e) => setSourceFilter(e.target.value)}
                aria-label="Filter by sensor source"
                className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-2 py-1 font-mono text-[11px]"
              >
                <option value="ALL">All Sources</option>
                {Object.keys(obsQ.data?.source_reliability ?? {}).map((src) => (
                  <option key={src} value={src}>
                    {src} (rel={obsQ.data?.source_reliability[src]?.toFixed(2)})
                  </option>
                ))}
              </select>
              <label className="inline-flex items-center gap-1.5 font-mono text-[11px] text-[var(--text-secondary)] cursor-pointer">
                <input
                  type="checkbox"
                  checked={conflictsOnly}
                  onChange={(e) => setConflictsOnly(e.target.checked)}
                />
                Conflicts Only
              </label>
            </div>
          }
        />

        {filteredTablePackets.length === 0 ? (
          <EmptyState
            title="No Matching Sensor Packets"
            description="Adjust the source filter or uncheck Conflicts Only to inspect all causal thermal packets."
          />
        ) : (
          <div className="overflow-x-auto max-h-80 overflow-y-auto">
            <table className="w-full text-left font-mono text-[11px]">
              <thead className="sticky top-0 bg-[var(--bg-surface)] border-b border-[var(--border-subtle)] text-[var(--text-secondary)]">
                <tr>
                  <th className="py-2 pr-3">SENSOR ID</th>
                  <th className="py-2 pr-3">CELL</th>
                  <th className="py-2 pr-3">OBS STEP</th>
                  <th className="py-2 pr-3">RCV STEP</th>
                  <th className="py-2 pr-3">THERMAL</th>
                  <th className="py-2 pr-3">RELIABILITY</th>
                  <th className="py-2 pr-3">CONFLICT</th>
                  <th className="py-2">STATUS</th>
                </tr>
              </thead>
              <tbody>
                {filteredTablePackets.slice(0, 80).map((pkt) => (
                  <tr
                    key={pkt.packet_id}
                    onClick={() => setSelectedCell(cellIdToCoord(pkt.cell_id))}
                    className="border-b border-[var(--border-subtle)]/40 hover:bg-[var(--bg-secondary)] cursor-pointer"
                  >
                    <td className="py-1.5 pr-3 text-[#A8D5BA]">{pkt.source_id}</td>
                    <td className="py-1.5 pr-3">{pkt.cell_id}</td>
                    <td className="py-1.5 pr-3">{pkt.event_step * 10}m</td>
                    <td className="py-1.5 pr-3">{pkt.available_step * 10}m</td>
                    <td className="py-1.5 pr-3">{pkt.thermal_value.toFixed(3)}</td>
                    <td className="py-1.5 pr-3">{pkt.reliability.toFixed(2)}</td>
                    <td className="py-1.5 pr-3">
                      {pkt.conflict ? (
                        <span className="inline-flex items-center gap-1 text-[#EAB54D]">
                          <AlertTriangle className="w-3 h-3" /> CONFLICT
                        </span>
                      ) : (
                        <span className="text-[var(--text-secondary)]">Consistent</span>
                      )}
                    </td>
                    <td className="py-1.5">
                      <span className="inline-flex items-center gap-1 text-[#477A5C]">
                        <Layers className="w-3 h-3" /> {pkt.validation_status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="mt-3 flex items-center gap-2 border-t border-[var(--border-subtle)] pt-2.5 font-mono text-[10px] text-[var(--text-secondary)]">
          <ShieldAlert className="w-3.5 h-3.5 text-[#EAB54D]" />
          <span>
            Notice: Estimated fire states in Panels B &amp; C are AI research estimates only and are not verified
            real-world emergency orders.
          </span>
        </div>
      </PanelCard>
    </div>
  );
}
