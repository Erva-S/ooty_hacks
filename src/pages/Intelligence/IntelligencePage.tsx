import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { TerrainCanvas } from '../../components/maps/TerrainCanvas';
import { IntegrityBadge, PanelCard, PanelHeader, SkeletonBlock } from '../../components/ui/Primitives';
import { coordToCellId } from '../../lib/utils';
import { platformApi } from '../../services/platformApi';
import { usePlatformStore } from '../../stores/platformStore';

export default function IntelligencePage() {
  const { activeScenarioId, checkpointStep, selectedCell, setSelectedCell, showGridLines } = usePlatformStore();
  const [horizonMinutes, setHorizonMinutes] = useState<0 | 30 | 60>(30);

  const predQ = useQuery({
    queryKey: ['intelPred', activeScenarioId, checkpointStep, horizonMinutes, selectedCell.row, selectedCell.col],
    queryFn: () =>
      platformApi.intelligencePredictions(activeScenarioId, checkpointStep, horizonMinutes, selectedCell.row, selectedCell.col),
  });

  const uncQ = useQuery({
    queryKey: ['intelUnc', activeScenarioId, checkpointStep],
    queryFn: () => platformApi.intelligenceUncertainty(activeScenarioId, checkpointStep),
  });

  const pred = predQ.data;
  const unc = uncQ.data;

  const missingMask = useMemo(() => {
    if (!pred) return undefined;
    return pred.risk_classes.map((cls) => cls === 'unknown');
  }, [pred]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3 border-b border-[var(--border-subtle)] pb-4">
        <div>
          <div className="font-mono text-[10px] tracking-[0.16em] text-[#A8D5BA] uppercase">
            03 · AI RISK INTELLIGENCE &amp; EXPLANATIONS
          </div>
          <h1 className="font-serif text-3xl sm:text-4xl mt-1">Fire Risk Map &amp; Top Reasons</h1>
          <p className="text-xs text-[var(--text-secondary)] mt-1">
            See 30- and 60-minute fire spread forecasts alongside the top factors driving each score — missing sensor zones stay marked UNKNOWN.
          </p>
        </div>

        <div className="flex items-center gap-2">
          {([
            [0, 'NOW (BURNING)'],
            [30, '+30M HORIZON'],
            [60, '+60M HORIZON'],
          ] as const).map(([h, label]) => (
            <button
              key={h}
              type="button"
              onClick={() => setHorizonMinutes(h)}
              className={`px-3 py-1.5 border font-mono text-[10px] ${
                horizonMinutes === h
                  ? 'border-[#F97316] bg-[#F97316]/15 text-[#F3F1E7]'
                  : 'border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)]'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {/* Calibrated discrete risk class summary */}
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5">
        {[
          { k: 'low', label: 'LOW (<25%)', color: 'text-[#A8D5BA]' },
          { k: 'moderate', label: 'MODERATE (25–50%)', color: 'text-[#EAB54D]' },
          { k: 'high', label: 'HIGH (50–75%)', color: 'text-[#F97316]' },
          { k: 'critical', label: 'CRITICAL (≥75%)', color: 'text-[#DC493A]' },
          { k: 'unknown', label: 'UNKNOWN DATA', color: 'text-[#9CAAA0]' },
        ].map((band) => (
          <div key={band.k} className="border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3">
            <div className="font-mono text-[9px] text-[var(--text-secondary)]">{band.label}</div>
            <div className={`font-mono text-xl mt-1 ${band.color}`}>
              {pred ? pred.class_counts[band.k as keyof typeof pred.class_counts] : '—'}
            </div>
          </div>
        ))}
      </div>
      {pred?.f1_tuned_threshold !== undefined && (
        <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-3 py-2 font-mono text-[10px] text-[var(--text-secondary)] flex flex-wrap items-center justify-between gap-2">
          <span>
            CAL01 Base Rate: <strong className="text-[var(--text-primary)]">{((pred.target_base_rate ?? 0) * 100).toFixed(1)}%</strong> ·
            F1-Tuned Watch Threshold: <strong className="text-[#EAB54D]">&gt;={(pred.f1_tuned_threshold * 100).toFixed(0)}%</strong>{' '}
            (<strong className="text-[#F97316]">{pred.above_tuned_watch_count ?? 0}</strong> elevated frontier cells)
          </span>
          <span>Well-calibrated rare-event probabilities stay &lt;25% when spread chance is diffuse across many frontier cells.</span>
        </div>
      )}

      <div className="grid lg:grid-cols-12 gap-4">
        <PanelCard className="lg:col-span-6 space-y-3">
          <PanelHeader
            title={`CALIBRATED RISK MAP · +${horizonMinutes}M`}
            meta={pred?.model_version ?? ''}
            right={<IntegrityBadge status="Model-estimated" />}
          />
          {predQ.isLoading ? (
            <SkeletonBlock className="h-[380px]" />
          ) : (
            <TerrainCanvas
              values={pred?.risk_grid ?? []}
              mode="risk"
              selectedCell={selectedCell}
              onSelectCell={setSelectedCell}
              missingMask={missingMask}
              conflictIndices={unc?.conflict_cell_indices ?? []}
              showGridLines={showGridLines}
              ariaLabel="Explainable Risk Map"
            />
          )}
        </PanelCard>

        {/* Innovation: Why This Prediction? */}
        <div className="lg:col-span-6 space-y-4">
          <PanelCard>
            <PanelHeader
              title="WHY THIS PREDICTION?"
              meta={`${coordToCellId(selectedCell.row, selectedCell.col)} · ADDITIVE LOG-ODDS`}
            />
            {pred?.cell_explanation ? (
              <div className="space-y-3">
                <div className="grid grid-cols-3 gap-2 font-mono text-xs">
                  <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2.5">
                    <div className="text-[9px] text-[var(--text-secondary)]">EST PROBABILITY</div>
                    <div className="text-[#F97316] mt-1">{(pred.cell_explanation.probability * 100).toFixed(1)}%</div>
                  </div>
                  <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2.5">
                    <div className="text-[9px] text-[var(--text-secondary)]">CAUSAL OBS</div>
                    <div className="text-[#A8D5BA] mt-1">
                      {pred.cell_explanation.observed_thermal !== null
                        ? `${Math.round(pred.cell_explanation.observed_thermal * 100)}%`
                        : 'UNOBSERVED'}
                    </div>
                  </div>
                  <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2.5">
                    <div className="text-[9px] text-[var(--text-secondary)]">TOP DRIVER / EVIDENCE</div>
                    <div className="mt-1 truncate">
                      {pred.cell_explanation.top_risk_driver ?? 'physics_prior'}
                      {pred.cell_explanation.evidence_status ? ` · ${pred.cell_explanation.evidence_status}` : ''}
                    </div>
                  </div>
                </div>

                <div className="space-y-2">
                  {pred.cell_explanation.contributions.slice(0, 6).map((c) => (
                    <div key={c.feature} className="grid grid-cols-12 items-center gap-2 font-mono text-[10px]">
                      <span className="col-span-5 truncate text-[var(--text-secondary)]">{c.feature}</span>
                      <div className="col-span-5 h-2 bg-[var(--bg-secondary)] border border-[var(--border-subtle)] overflow-hidden">
                        <div
                          className={c.log_odds_contribution >= 0 ? 'h-full bg-[#F97316]' : 'h-full bg-[#477A5C]'}
                          style={{ width: `${Math.min(100, Math.abs(c.log_odds_contribution) * 35)}%` }}
                        />
                      </div>
                      <span className="col-span-2 text-right">
                        {c.log_odds_contribution >= 0 ? '+' : ''}
                        {c.log_odds_contribution.toFixed(2)}
                      </span>
                    </div>
                  ))}
                </div>

                <p className="font-mono text-[10px] text-[var(--text-secondary)] border-t border-[var(--border-subtle)] pt-2">
                  {pred.cell_explanation.limitations}
                </p>
              </div>
            ) : (
              <SkeletonBlock className="h-44" />
            )}
          </PanelCard>

          <PanelCard>
            <PanelHeader title="GLOBAL MODEL WEIGHTS" meta="TRAINED ON CAL01 LOCO" />
            <div className="space-y-2">
              {(pred?.global_feature_factors ?? []).slice(0, 6).map((f) => (
                <div key={f.feature} className="flex items-center justify-between font-mono text-[11px] border-b border-[var(--border-subtle)]/40 pb-1.5">
                  <span>{f.feature}</span>
                  <span className={f.direction === 'increases_risk' ? 'text-[#F97316]' : 'text-[#A8D5BA]'}>
                    {f.relative_importance_pct}% ({f.direction === 'increases_risk' ? '+risk' : '-risk'})
                  </span>
                </div>
              ))}
            </div>
          </PanelCard>
        </div>
      </div>
    </div>
  );
}
