import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, GitCompare, Play, Save } from 'lucide-react';
import { DifferenceSliderCanvas } from '../../components/maps/DifferenceSliderCanvas';
import { TerrainCanvas } from '../../components/maps/TerrainCanvas';
import {
  EmptyState,
  IntegrityBadge,
  PanelCard,
  PanelHeader,
  SkeletonBlock,
} from '../../components/ui/Primitives';
import { downloadTextFile } from '../../lib/utils';
import { platformApi } from '../../services/platformApi';
import { usePlatformStore } from '../../stores/platformStore';

const STRATEGIES = [
  { code: 'A', label: 'A · No-Intervention Baseline' },
  { code: 'B', label: 'B · Static Perimeter Containment' },
  { code: 'C', label: 'C · Greedy Front Chasing' },
  { code: 'D', label: 'D · Adaptive Risk + Slope Dispatch' },
] as const;

export default function ScenariosPage() {
  const { pushToast } = usePlatformStore();
  const queryClient = useQueryClient();

  const [scenarioId, setScenarioId] = useState('steady');
  const [baselineStrategy, setBaselineStrategy] = useState<'A' | 'B' | 'C' | 'D'>('A');
  const [alternativeStrategy, setAlternativeStrategy] = useState<'A' | 'B' | 'C' | 'D'>('D');
  const [steps, setSteps] = useState(18);
  const [cmpName, setCmpName] = useState('Baseline vs Adaptive Containment');
  const [notes, setNotes] = useState('Paired cellular automata stress evaluation.');
  const [activeId, setActiveId] = useState<string | null>(null);
  const [editName, setEditName] = useState('');
  const [editNotes, setEditNotes] = useState('');

  const comparisonsQ = useQuery({
    queryKey: ['comparisons'],
    queryFn: () => platformApi.comparisons(),
  });

  const activeComparison =
    comparisonsQ.data?.find((c) => c.id === activeId) ?? comparisonsQ.data?.[0] ?? null;

  useEffect(() => {
    if (activeComparison) {
      setEditName(activeComparison.name);
      setEditNotes(activeComparison.notes);
    }
  }, [activeComparison?.id]);

  const runMutation = useMutation({
    mutationFn: () =>
      platformApi.createComparison({
        name: cmpName,
        scenario_id: scenarioId,
        baseline_strategy: baselineStrategy,
        alternative_strategy: alternativeStrategy,
        steps,
        notes,
      }),
    onSuccess: (created) => {
      setActiveId(created.id);
      pushToast(`Saved comparison "${created.name}"`, 'success');
      void queryClient.invalidateQueries({ queryKey: ['comparisons'] });
    },
    onError: () => pushToast('Failed to run paired scenario comparison', 'error'),
  });

  const updateMutation = useMutation({
    mutationFn: () => {
      if (!activeComparison) throw new Error('No active comparison');
      return platformApi.updateComparison(activeComparison.id, {
        name: editName,
        notes: editNotes,
      });
    },
    onSuccess: () => {
      pushToast('Comparison metadata saved', 'success');
      void queryClient.invalidateQueries({ queryKey: ['comparisons'] });
    },
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[var(--border-subtle)] pb-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-[10px] tracking-[0.16em] uppercase text-[#477A5C]">
              06 / SCENARIO COMPARISON LABORATORY
            </span>
            <IntegrityBadge status="Demonstration-only" />
          </div>
          <h1 className="mt-1 font-serif text-3xl text-[var(--text-primary)]">
            Synchronized Strategy &amp; Difference Lens
          </h1>
          <p className="mt-1 text-xs text-[var(--text-secondary)] max-w-3xl">
            Run two fire simulations side by side with matching terrain and wind, compare changes with the draggable
            Difference Lens, and save your research notes.
          </p>
        </div>

        {activeComparison && (
          <button
            type="button"
            onClick={() =>
              downloadTextFile(
                `${activeComparison.id}_comparison.json`,
                JSON.stringify(activeComparison, null, 2),
                'application/json',
              )
            }
            className="inline-flex items-center gap-1.5 border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-3 py-1.5 font-mono text-xs text-[var(--text-primary)] hover:border-[#A8D5BA]"
          >
            <Download className="w-3.5 h-3.5" /> Export JSON Report
          </button>
        )}
      </div>

      {/* Comparison Builder Controls */}
      <PanelCard>
        <PanelHeader title="Run New Paired Strategy Comparison" meta="Identical seed & horizon" />
        <div className="grid grid-cols-1 md:grid-cols-6 gap-3 items-end font-mono text-xs">
          <div>
            <label className="block text-[10px] text-[var(--text-secondary)] mb-1">SCENARIO</label>
            <select
              value={scenarioId}
              onChange={(e) => setScenarioId(e.target.value)}
              className="w-full border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2"
            >
              <option value="steady">steady</option>
              <option value="wind_reversal">wind_reversal</option>
              <option value="ridge_steep">ridge_steep</option>
              <option value="spotting_extreme">spotting_extreme</option>
            </select>
          </div>

          <div>
            <label className="block text-[10px] text-[var(--text-secondary)] mb-1">BASELINE</label>
            <select
              value={baselineStrategy}
              onChange={(e) => setBaselineStrategy(e.target.value as 'A' | 'B' | 'C' | 'D')}
              className="w-full border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2"
            >
              {STRATEGIES.map((s) => (
                <option key={s.code} value={s.code}>
                  {s.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-[10px] text-[var(--text-secondary)] mb-1">ALTERNATIVE</label>
            <select
              value={alternativeStrategy}
              onChange={(e) => setAlternativeStrategy(e.target.value as 'A' | 'B' | 'C' | 'D')}
              className="w-full border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2"
            >
              {STRATEGIES.map((s) => (
                <option key={s.code} value={s.code}>
                  {s.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-[10px] text-[var(--text-secondary)] mb-1">HORIZON (STEPS)</label>
            <input
              type="number"
              min={6}
              max={24}
              value={steps}
              onChange={(e) => setSteps(Math.max(6, Math.min(24, Number(e.target.value))))}
              className="w-full border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2"
            />
          </div>

          <div className="md:col-span-2 flex gap-2">
            <input
              type="text"
              value={cmpName}
              onChange={(e) => setCmpName(e.target.value)}
              placeholder="Comparison label"
              className="flex-1 border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2"
            />
            <button
              type="button"
              onClick={() => runMutation.mutate()}
              disabled={runMutation.isPending}
              className="inline-flex items-center gap-1.5 border border-[#477A5C] bg-[#477A5C]/25 hover:bg-[#477A5C]/40 px-4 py-2 text-[#F3F1E7] whitespace-nowrap"
            >
              <Play className="w-3.5 h-3.5" />
              {runMutation.isPending ? 'Running...' : 'Run & Save'}
            </button>
          </div>
          <div className="md:col-span-6">
            <input
              type="text"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Notes for new comparison run..."
              aria-label="New comparison run notes"
              className="w-full border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-2.5 py-1.5 text-xs text-[var(--text-secondary)]"
            />
          </div>
        </div>
      </PanelCard>

      {/* Main Synchronized Views */}
      {comparisonsQ.isLoading ? (
        <SkeletonBlock className="h-96" />
      ) : !activeComparison ? (
        <EmptyState
          title="No Saved Comparisons Yet"
          description="Click 'Run & Save' above to execute a baseline vs optimized comparison on the synthetic Cellular Automata engine."
          action={
            <button
              type="button"
              onClick={() => runMutation.mutate()}
              className="border border-[#477A5C] bg-[#477A5C]/25 px-4 py-2 font-mono text-xs text-[#A8D5BA]"
            >
              Run Initial Comparison
            </button>
          }
        />
      ) : (
        <>
          {/* Metrics Strip */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 font-mono">
            <PanelCard className="p-3">
              <div className="text-[10px] text-[var(--text-secondary)]">
                BASELINE ({activeComparison.baseline_strategy}) BURNED
              </div>
              <div className="mt-1 text-xl text-[#DC493A]">
                {activeComparison.metrics.baseline.burned_area_ha} ha
              </div>
            </PanelCard>
            <PanelCard className="p-3">
              <div className="text-[10px] text-[var(--text-secondary)]">
                ALTERNATIVE ({activeComparison.alternative_strategy}) BURNED
              </div>
              <div className="mt-1 text-xl text-[#A8D5BA]">
                {activeComparison.metrics.alternative.burned_area_ha} ha
              </div>
            </PanelCard>
            <PanelCard className="p-3">
              <div className="text-[10px] text-[var(--text-secondary)]">SIMULATED AREA DELTA</div>
              <div className="mt-1 text-xl text-[#F3F1E7]">{activeComparison.metrics.area_saved_ha} ha</div>
            </PanelCard>
            <PanelCard className="p-3">
              <div className="text-[10px] text-[var(--text-secondary)]">RESOURCE UTILISATION</div>
              <div className="mt-1 text-xl text-[#EAB54D]">
                {activeComparison.metrics.alternative.resource_consumption} units
              </div>
            </PanelCard>
          </div>

          <div className="flex items-center justify-between font-mono text-[10px] text-[var(--text-secondary)] border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-3 py-1.5">
            <span>
              ACTIVE TERRAIN: <strong className="text-[#A8D5BA]">{(activeComparison.metrics as { terrain_source?: string }).terrain_source ?? 'core_reference/terrain.csv'}</strong>
            </span>
            <span>Identical seed, slope &amp; weather schedule across both runs</span>
          </div>

          {/* Synchronized Side-by-Side + Difference Lens */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <PanelCard>
              <PanelHeader
                title={`Baseline (${activeComparison.baseline_strategy})`}
                meta={`${activeComparison.metrics.baseline.burned_area_ha} ha`}
              />
              <TerrainCanvas
                values={activeComparison.metrics.baseline_grid}
                mode="state"
                ariaLabel="Baseline Scenario State"
              />
            </PanelCard>

            <PanelCard>
              <PanelHeader
                title="Difference Lens Slider"
                meta="Drag split control"
                right={<GitCompare className="w-4 h-4 text-[#F97316]" />}
              />
              <DifferenceSliderCanvas
                baselineGrid={activeComparison.metrics.baseline_grid}
                alternativeGrid={activeComparison.metrics.alternative_grid}
                baselineLabel={`Baseline ${activeComparison.baseline_strategy}`}
                alternativeLabel={`Alt ${activeComparison.alternative_strategy}`}
              />
            </PanelCard>

            <PanelCard>
              <PanelHeader
                title={`Alternative (${activeComparison.alternative_strategy})`}
                meta={`${activeComparison.metrics.alternative.burned_area_ha} ha`}
              />
              <TerrainCanvas
                values={activeComparison.metrics.alternative_grid}
                mode="state"
                ariaLabel="Alternative Scenario State"
              />
            </PanelCard>
          </div>

          {/* Saved Comparison Library & Rename/Notes Editor */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            <PanelCard className="lg:col-span-7">
              <PanelHeader title="Saved Comparison Library" meta={`${comparisonsQ.data?.length ?? 0} stored`} />
              <div className="space-y-2 max-h-60 overflow-y-auto">
                {(comparisonsQ.data ?? []).map((c) => (
                  <button
                    key={c.id}
                    type="button"
                    onClick={() => setActiveId(c.id)}
                    className={`w-full text-left border p-2.5 flex items-center justify-between gap-2 transition-colors ${
                      c.id === activeComparison.id
                        ? 'border-[#A8D5BA] bg-[#477A5C]/15'
                        : 'border-[var(--border-subtle)] bg-[var(--bg-secondary)] hover:border-[#477A5C]'
                    }`}
                  >
                    <div>
                      <div className="font-mono text-xs text-[var(--text-primary)]">{c.name}</div>
                      <div className="font-mono text-[10px] text-[var(--text-secondary)]">
                        {c.scenario_id} · {c.baseline_strategy} vs {c.alternative_strategy} · {c.steps} steps
                      </div>
                    </div>
                    <span className="font-mono text-xs text-[#A8D5BA]">{c.metrics.area_saved_ha} ha Δ</span>
                  </button>
                ))}
              </div>
            </PanelCard>

            <PanelCard className="lg:col-span-5">
              <PanelHeader title="Edit Saved Comparison Metadata" meta={activeComparison.id} />
              <div className="space-y-3">
                <input
                  type="text"
                  value={editName}
                  onChange={(e) => setEditName(e.target.value)}
                  aria-label="Rename saved comparison"
                  className="w-full border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2 font-mono text-xs"
                />
                <textarea
                  value={editNotes}
                  onChange={(e) => setEditNotes(e.target.value)}
                  rows={3}
                  aria-label="Comparison research notes"
                  className="w-full border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2 text-xs"
                />
                <button
                  type="button"
                  onClick={() => updateMutation.mutate()}
                  disabled={updateMutation.isPending}
                  className="inline-flex items-center gap-1.5 border border-[#477A5C] bg-[#477A5C]/25 px-3 py-1.5 font-mono text-xs text-[#F3F1E7]"
                >
                  <Save className="w-3.5 h-3.5" /> Save Comparison Notes
                </button>
              </div>
            </PanelCard>
          </div>
        </>
      )}
    </div>
  );
}
