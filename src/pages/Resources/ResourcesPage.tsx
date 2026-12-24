import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, ClipboardCheck, ShieldAlert, Truck } from 'lucide-react';
import { TerrainCanvas } from '../../components/maps/TerrainCanvas';
import {
  EmptyState,
  IntegrityBadge,
  PanelCard,
  PanelHeader,
  SkeletonBlock,
} from '../../components/ui/Primitives';
import { cellIdToCoord, coordToCellId } from '../../lib/utils';
import { platformApi } from '../../services/platformApi';
import { usePlatformStore } from '../../stores/platformStore';

export default function ResourcesPage() {
  const { activeScenarioId, checkpointStep, selectedCell, setSelectedCell, pushToast } = usePlatformStore();
  const queryClient = useQueryClient();

  const [selectedUnitId, setSelectedUnitId] = useState<string>('U1');
  const [reviewStatus, setReviewStatus] = useState<'APPROVED' | 'REVISION_REQUESTED' | 'REJECTED'>('APPROVED');
  const [reviewNotes, setReviewNotes] = useState('');
  const [typeFilter, setTypeFilter] = useState('ALL');

  const terrainQ = useQuery({
    queryKey: ['terrain', 'blackout'],
    queryFn: () => platformApi.terrain('blackout'),
  });

  const resourcesQ = useQuery({
    queryKey: ['resources', activeScenarioId, checkpointStep],
    queryFn: () => platformApi.resources(activeScenarioId, checkpointStep),
  });

  const historyQ = useQuery({
    queryKey: ['resource-history', activeScenarioId],
    queryFn: () => platformApi.resourceHistory(activeScenarioId),
  });

  const reviewMutation = useMutation({
    mutationFn: (payload: { unit_id: string; review_status: string; review_notes: string }) =>
      platformApi.reviewResource(payload),
    onSuccess: () => {
      pushToast(`Review status updated for ${selectedUnitId}`, 'success');
      setReviewNotes('');
      void queryClient.invalidateQueries({ queryKey: ['resources'] });
      void queryClient.invalidateQueries({ queryKey: ['resource-history'] });
    },
    onError: () => {
      pushToast('Failed to submit resource review decision', 'error');
    },
  });

  const filteredResources = useMemo(() => {
    const items = resourcesQ.data?.resources ?? [];
    if (typeFilter === 'ALL') return items;
    return items.filter((r) => r.unit_type === typeFilter);
  }, [resourcesQ.data, typeFilter]);

  const unitTypes = useMemo(() => {
    const set = new Set((resourcesQ.data?.resources ?? []).map((r) => r.unit_type));
    return ['ALL', ...Array.from(set)];
  }, [resourcesQ.data]);

  const activeUnit = useMemo(() => {
    const items = resourcesQ.data?.resources ?? [];
    return items.find((u) => u.unit_id === selectedUnitId) ?? items[0] ?? null;
  }, [resourcesQ.data, selectedUnitId]);

  const markers = useMemo(() => {
    const items = resourcesQ.data?.resources ?? [];
    const pts: Array<{ id: string; row: number; col: number; color?: string }> = [];
    for (const u of items) {
      const startCoord = cellIdToCoord(u.start_cell);
      pts.push({ id: u.unit_id, row: startCoord.row, col: startCoord.col, color: '#A8D5BA' });
      if (u.target_cell) {
        const tCoord = cellIdToCoord(u.target_cell);
        pts.push({ id: `${u.unit_id}*`, row: tCoord.row, col: tCoord.col, color: '#F97316' });
      }
    }
    return pts;
  }, [resourcesQ.data]);

  const totalCapacity = (resourcesQ.data?.resources ?? []).reduce((acc, r) => acc + r.capacity_cells, 0);
  const assignedCount = (resourcesQ.data?.resources ?? []).filter((r) => r.status === 'ASSIGNED').length;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[var(--border-subtle)] pb-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-[10px] tracking-[0.16em] uppercase text-[#477A5C]">
              05 / RESOURCE MANAGEMENT
            </span>
            <IntegrityBadge status="Model-estimated" />
          </div>
          <h1 className="mt-1 font-serif text-3xl text-[var(--text-primary)]">
            Firefighting Teams &amp; Approval
          </h1>
          <p className="mt-1 text-xs text-[var(--text-secondary)] max-w-3xl">
            Official teams loaded from <code className="font-mono">core_reference/resources.csv</code> paired with
            priority-ranked BLACKOUT dispatch suggestions. Every AI suggestion requires human approval and must never be
            treated as a live field order.
          </p>
        </div>

        <div className="flex gap-3 font-mono text-xs">
          <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-3 py-2">
            <div className="text-[10px] text-[var(--text-secondary)]">UNITS / ASSIGNED</div>
            <div className="text-sm text-[var(--text-primary)]">
              {resourcesQ.data?.resources.length ?? 0} / {assignedCount}
            </div>
          </div>
          <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-3 py-2">
            <div className="text-[10px] text-[var(--text-secondary)]">TOTAL CAPACITY</div>
            <div className="text-sm text-[#A8D5BA]">{totalCapacity} cells</div>
          </div>
        </div>
      </div>

      {/* Map + Unit Inspector / Human Review */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <PanelCard className="lg:col-span-6">
          <PanelHeader
            title="Resource Locations &amp; Proposed Targets"
            meta={`${activeScenarioId} · Step ${checkpointStep}`}
            right={<span className="font-mono text-[10px] text-[var(--text-secondary)]">Green=Start · Orange*=Target</span>}
          />
          {terrainQ.isLoading ? (
            <SkeletonBlock className="h-96" />
          ) : (
            <TerrainCanvas
              values={terrainQ.data?.elevation_m ?? []}
              mode="terrain"
              selectedCell={selectedCell}
              onSelectCell={(coord) => {
                setSelectedCell(coord);
                const cid = coordToCellId(coord.row, coord.col);
                const matched = resourcesQ.data?.resources.find(
                  (r) => r.start_cell === cid || r.target_cell === cid,
                );
                if (matched) setSelectedUnitId(matched.unit_id);
              }}
              markers={markers}
              ariaLabel="Resource Locations Map"
            />
          )}
        </PanelCard>

        <PanelCard className="lg:col-span-6 space-y-4">
          <PanelHeader
            title="Human Review Workflow"
            meta={activeUnit ? `Selected: ${activeUnit.unit_id}` : 'No unit selected'}
            right={<ClipboardCheck className="w-4 h-4 text-[#A8D5BA]" />}
          />

          {!activeUnit ? (
            <EmptyState
              title="Select a Resource Record"
              description="Click any unit in the inventory table or map marker to inspect proposal telemetry and submit a review decision."
            />
          ) : (
            <div className="space-y-4">
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 font-mono text-xs">
                <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2.5">
                  <div className="text-[10px] text-[var(--text-secondary)]">UNIT TYPE</div>
                  <div className="text-[var(--text-primary)]">{activeUnit.unit_type}</div>
                </div>
                <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2.5">
                  <div className="text-[10px] text-[var(--text-secondary)]">PROPOSED TARGET</div>
                  <div className="text-[#F97316]">{activeUnit.target_cell ?? 'STANDBY'}</div>
                </div>
                <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2.5">
                  <div className="text-[10px] text-[var(--text-secondary)]">ETA / PRIORITY</div>
                  <div className="text-[#A8D5BA]">
                    {activeUnit.eta_min ? `${activeUnit.eta_min}m` : '—'} /{' '}
                    {activeUnit.priority_score !== null ? activeUnit.priority_score.toFixed(2) : '—'}
                  </div>
                </div>
              </div>

              <div className="border border-[#EAB54D]/40 bg-[#EAB54D]/10 p-3 text-xs text-[var(--text-primary)]">
                <div className="flex items-center gap-1.5 font-mono text-[10px] uppercase text-[#EAB54D]">
                  <ShieldAlert className="w-3.5 h-3.5" /> Supporting Evidence &amp; Data Limitations
                </div>
                <p className="mt-1 text-[var(--text-secondary)]">
                  Target ranking combines causal probability &amp; expected 30m fire spread normalized by crew travel
                  speed ({activeUnit.speed_m_per_min} m/min) and capacity ({activeUnit.capacity_cells} cells). Verify
                  local wind gusts and blackout sensor coverage before field commitment.
                </p>
              </div>

              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  reviewMutation.mutate({
                    unit_id: activeUnit.unit_id,
                    review_status: reviewStatus,
                    review_notes: reviewNotes || `Reviewed for ${activeScenarioId} checkpoint ${checkpointStep}`,
                  });
                }}
                className="space-y-3 border-t border-[var(--border-subtle)] pt-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono text-[10px] uppercase text-[var(--text-secondary)]">
                    Current Review Status: <strong className="text-[#A8D5BA]">{activeUnit.review_status}</strong>
                  </span>
                  <div className="flex gap-1.5">
                    {(['APPROVED', 'REVISION_REQUESTED', 'REJECTED'] as const).map((status) => (
                      <button
                        key={status}
                        type="button"
                        onClick={() => setReviewStatus(status)}
                        className={`border px-2 py-1 font-mono text-[10px] ${
                          reviewStatus === status
                            ? 'border-[#A8D5BA] bg-[#477A5C]/25 text-[#A8D5BA]'
                            : 'border-[var(--border-subtle)] text-[var(--text-secondary)]'
                        }`}
                      >
                        {status}
                      </button>
                    ))}
                  </div>
                </div>

                <textarea
                  value={reviewNotes}
                  onChange={(e) => setReviewNotes(e.target.value)}
                  rows={2}
                  placeholder="Enter human reviewer rationale, limitations observed, or approval note..."
                  className="w-full border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2.5 text-xs text-[var(--text-primary)]"
                />

                <button
                  type="submit"
                  disabled={reviewMutation.isPending}
                  className="inline-flex items-center gap-2 border border-[#477A5C] bg-[#477A5C]/25 hover:bg-[#477A5C]/40 px-4 py-2 font-mono text-xs text-[#F3F1E7] disabled:opacity-50"
                >
                  <CheckCircle2 className="w-3.5 h-3.5 text-[#A8D5BA]" />
                  {reviewMutation.isPending ? 'Saving Review...' : `Submit Decision for ${activeUnit.unit_id}`}
                </button>
              </form>
            </div>
          )}
        </PanelCard>
      </div>

      {/* Resource Inventory Table */}
      <PanelCard>
        <PanelHeader
          title="Resource Inventory"
          meta={`${filteredResources.length} units`}
          right={
            <select
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
              aria-label="Filter resources by unit type"
              className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-2 py-1 font-mono text-[11px]"
            >
              {unitTypes.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          }
        />

        {resourcesQ.isLoading ? (
          <SkeletonBlock className="h-44" />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left font-mono text-[11px]">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] text-[var(--text-secondary)]">
                  <th className="py-2 pr-3">UNIT</th>
                  <th className="py-2 pr-3">TYPE</th>
                  <th className="py-2 pr-3">POS / START</th>
                  <th className="py-2 pr-3">CAPACITY LEFT</th>
                  <th className="py-2 pr-3">COOLDOWN</th>
                  <th className="py-2 pr-3">STATUS</th>
                  <th className="py-2 pr-3">TARGET</th>
                  <th className="py-2 pr-3">ETA</th>
                  <th className="py-2">REVIEW</th>
                </tr>
              </thead>
              <tbody>
                {filteredResources.map((u) => (
                  <tr
                    key={u.unit_id}
                    onClick={() => {
                      setSelectedUnitId(u.unit_id);
                      if (u.target_cell) setSelectedCell(cellIdToCoord(u.target_cell));
                    }}
                    className={`border-b border-[var(--border-subtle)]/40 cursor-pointer hover:bg-[var(--bg-secondary)] ${
                      activeUnit?.unit_id === u.unit_id ? 'bg-[#477A5C]/15' : ''
                    }`}
                  >
                    <td className="py-2 pr-3 text-[#A8D5BA] font-semibold">
                      <span className="inline-flex items-center gap-1.5">
                        <Truck className="w-3.5 h-3.5" /> {u.unit_id}
                      </span>
                    </td>
                    <td className="py-2 pr-3">{u.unit_type}</td>
                    <td className="py-2 pr-3">{u.current_cell ?? u.start_cell}</td>
                    <td className="py-2 pr-3">
                      {u.remaining_capacity ?? u.capacity_cells}/{u.capacity_cells}
                    </td>
                    <td className="py-2 pr-3">
                      {u.cooldown_remaining_min ? `${u.cooldown_remaining_min}m left` : `${u.cooldown_min}m max`}
                    </td>
                    <td className="py-2 pr-3">{u.status}</td>
                    <td className="py-2 pr-3 text-[#F97316]">{u.target_cell ?? '—'}</td>
                    <td className="py-2 pr-3">{u.eta_min ? `${u.eta_min}m` : '—'}</td>
                    <td className="py-2">{u.review_status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </PanelCard>

      {/* Activity Timeline */}
      <PanelCard>
        <PanelHeader title="Resource Activity &amp; Review Log" meta={`${historyQ.data?.review_logs.length ?? 0} entries`} />
        {(historyQ.data?.review_logs.length ?? 0) === 0 ? (
          <EmptyState
            title="No Review Actions Logged Yet"
            description="Submit a resource review decision above to persist a timestamped audit entry in SQLite."
          />
        ) : (
          <ul className="space-y-2 font-mono text-xs">
            {historyQ.data?.review_logs.map((entry, idx) => (
              <li
                key={idx}
                className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)]/40 pb-2"
              >
                <span className="text-[var(--text-primary)]">{String(entry.message)}</span>
                <span className="text-[10px] text-[var(--text-secondary)]">{String(entry.created_at)}</span>
              </li>
            ))}
          </ul>
        )}
      </PanelCard>
    </div>
  );
}
