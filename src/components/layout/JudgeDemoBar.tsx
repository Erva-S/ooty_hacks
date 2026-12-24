import { useNavigate } from 'react-router-dom';
import { ChevronLeft, ChevronRight, Presentation, X } from 'lucide-react';
import { usePlatformStore } from '../../stores/platformStore';

const DEMO_STEPS = [
  {
    route: '/dashboard',
    title: '01 · Mission Overview',
    note: 'Inspect real 64×64 local terrain coverage, active fire state, available suppression units, and checkpoint timeline.',
  },
  {
    route: '/simulation',
    title: '02 · Wildfire Digital Twin',
    note: 'Switch layers, scrub 10-minute intervals, and inspect individual cells with the Temporal Intelligence Lens.',
  },
  {
    route: '/intelligence',
    title: '03 · Explainable AI Risk Intelligence',
    note: 'Review +30m / +60m probabilistic risk classes alongside mathematically exact additive log-odds explanations.',
  },
  {
    route: '/blackout',
    title: '04 · THE BLACKOUT Uncertainty Lab',
    note: 'Compare Observed Reality (strictly available_step <= cutoff_step), Estimated Reality, Conflicts, Evidence Trail, and Confidence Lens.',
  },
  {
    route: '/resources',
    title: '05 · Resource Management & Human Review',
    note: 'Audit U1–U6 unit constraints, travel ETAs, priority allocations, and human-in-the-loop review notes stored in SQLite.',
  },
  {
    route: '/scenarios',
    title: '06 · Scenario Comparison & Difference Lens',
    note: 'Drag the synchronized Difference Lens slider between Baseline (Strategy A) and Optimised (Strategy D) containment footprints.',
  },
  {
    route: '/analytics',
    title: '07 · Scientific Evaluation & Integrity',
    note: 'Inspect CAL01 LOCO-CV ROC/PR/Brier metrics, calibration curve, and transparent Scientific Integrity classification tags.',
  },
];

export function JudgeDemoBar() {
  const navigate = useNavigate();
  const { judgeDemoStep, setJudgeDemoStep } = usePlatformStore();

  if (judgeDemoStep === null) return null;

  const current = DEMO_STEPS[judgeDemoStep] ?? DEMO_STEPS[0];

  const go = (idx: number) => {
    const nextIdx = Math.max(0, Math.min(DEMO_STEPS.length - 1, idx));
    setJudgeDemoStep(nextIdx);
    navigate(DEMO_STEPS[nextIdx].route);
  };

  return (
    <div
      className="border-b border-[#477A5C] bg-[#132018] px-4 py-2.5 flex flex-wrap items-center justify-between gap-3"
      role="region"
      aria-label="Judge demonstration walkthrough"
    >
      <div className="flex items-center gap-3 min-w-0">
        <span className="inline-flex items-center gap-1.5 font-mono text-[10px] tracking-[0.14em] uppercase text-[#A8D5BA] whitespace-nowrap">
          <Presentation size={14} /> JUDGE DEMO · {judgeDemoStep + 1}/{DEMO_STEPS.length}
        </span>
        <div className="min-w-0">
          <strong className="text-xs font-medium text-[#F3F1E7] mr-2">{current.title}</strong>
          <span className="text-xs text-[#9CAAA0]">{current.note}</span>
        </div>
      </div>

      <div className="flex items-center gap-2 shrink-0">
        <button
          type="button"
          disabled={judgeDemoStep === 0}
          onClick={() => go(judgeDemoStep - 1)}
          className="inline-flex items-center gap-1 border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-2.5 py-1 font-mono text-[10px] text-[var(--text-primary)] disabled:opacity-40"
        >
          <ChevronLeft size={12} /> PREV
        </button>
        <button
          type="button"
          disabled={judgeDemoStep === DEMO_STEPS.length - 1}
          onClick={() => go(judgeDemoStep + 1)}
          className="inline-flex items-center gap-1 border border-[#477A5C] bg-[#477A5C]/25 px-2.5 py-1 font-mono text-[10px] text-[#A8D5BA] disabled:opacity-40"
        >
          NEXT <ChevronRight size={12} />
        </button>
        <button
          type="button"
          onClick={() => setJudgeDemoStep(null)}
          aria-label="Exit judge demonstration mode"
          className="inline-flex items-center gap-1 border border-[var(--border-subtle)] px-2 py-1 font-mono text-[10px] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
        >
          <X size={12} /> EXIT
        </button>
      </div>
    </div>
  );
}
