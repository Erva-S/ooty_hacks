import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Search, ArrowRight, X } from 'lucide-react';
import { usePlatformStore } from '../../stores/platformStore';

interface PaletteEntry {
  id: string;
  group: string;
  label: string;
  hint: string;
  action: () => void;
}

export function CommandPalette() {
  const navigate = useNavigate();
  const {
    commandPaletteOpen,
    setCommandPaletteOpen,
    setActiveScenarioId,
    setCheckpointStep,
    setConfidenceLens,
    confidenceLens,
    setJudgeDemoStep,
    updatePreferences,
    theme,
  } = usePlatformStore();

  const [query, setQuery] = useState('');

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setCommandPaletteOpen(!commandPaletteOpen);
      } else if (e.key === 'Escape' && commandPaletteOpen) {
        setCommandPaletteOpen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [commandPaletteOpen, setCommandPaletteOpen]);

  const entries: PaletteEntry[] = useMemo(
    () => [
      { id: 'r-dash', group: 'PAGES', label: '01 · Mission Overview', hint: '/dashboard', action: () => navigate('/dashboard') },
      { id: 'r-sim', group: 'PAGES', label: '02 · Wildfire Digital Twin', hint: '/simulation', action: () => navigate('/simulation') },
      { id: 'r-int', group: 'PAGES', label: '03 · AI Risk Intelligence', hint: '/intelligence', action: () => navigate('/intelligence') },
      { id: 'r-blk', group: 'PAGES', label: '04 · Blackout Intelligence', hint: '/blackout', action: () => navigate('/blackout') },
      { id: 'r-res', group: 'PAGES', label: '05 · Resource Management', hint: '/resources', action: () => navigate('/resources') },
      { id: 'r-scn', group: 'PAGES', label: '06 · Scenario Comparison', hint: '/scenarios', action: () => navigate('/scenarios') },
      { id: 'r-ana', group: 'PAGES', label: '07 · Performance Analytics', hint: '/analytics', action: () => navigate('/analytics') },
      { id: 'r-lab', group: 'PAGES', label: '08 · Dataset & Model Lab', hint: '/data-lab', action: () => navigate('/data-lab') },
      { id: 'r-rpt', group: 'PAGES', label: '09 · Incident Reports', hint: '/reports', action: () => navigate('/reports') },
      { id: 'r-set', group: 'PAGES', label: '10 · Settings', hint: '/settings', action: () => navigate('/settings') },
      {
        id: 's-cal01',
        group: 'SCENARIOS',
        label: 'Load CAL01 (Labelled Development)',
        hint: '5 checkpoints',
        action: () => {
          setActiveScenarioId('CAL01');
          navigate('/blackout');
        },
      },
      {
        id: 's-b01',
        group: 'SCENARIOS',
        label: 'Load BLIND01 (Partial Observability)',
        hint: 'causal blind',
        action: () => {
          setActiveScenarioId('BLIND01');
          navigate('/blackout');
        },
      },
      {
        id: 's-b02',
        group: 'SCENARIOS',
        label: 'Load BLIND02 (Wind Shift Evaluation)',
        hint: 'wind shift blind',
        action: () => {
          setActiveScenarioId('BLIND02');
          navigate('/blackout');
        },
      },
      ...[18, 30, 42, 54, 66].map((cp) => ({
        id: `cp-${cp}`,
        group: 'CHECKPOINTS',
        label: `Jump to Observation Checkpoint Step ${cp}`,
        hint: `T+${cp * 10} min`,
        action: () => {
          setCheckpointStep(cp);
          navigate('/blackout');
        },
      })),
      {
        id: 'd-therm',
        group: 'DATASETS',
        label: 'Inspect thermal_packets.csv (60,533 packets)',
        hint: 'Data Lab',
        action: () => navigate('/data-lab?dataset=thermal_packets'),
      },
      {
        id: 'd-terr',
        group: 'DATASETS',
        label: 'Inspect core_reference/terrain.csv (64×64 grid)',
        hint: 'Data Lab',
        action: () => navigate('/data-lab?dataset=terrain'),
      },
      {
        id: 'a-lens',
        group: 'ACTIONS',
        label: `${confidenceLens ? 'Disable' : 'Enable'} Confidence Lens`,
        hint: 'Uncertainty priority',
        action: () => setConfidenceLens(!confidenceLens),
      },
      {
        id: 'a-demo',
        group: 'ACTIONS',
        label: 'Start 7-Step Judge Demonstration Mode',
        hint: 'Guided flow',
        action: () => {
          setJudgeDemoStep(0);
          navigate('/dashboard');
        },
      },
      {
        id: 'a-theme',
        group: 'ACTIONS',
        label: `Switch to ${theme === 'dark' ? 'Light' : 'Dark'} Theme`,
        hint: 'Appearance',
        action: () => updatePreferences({ theme: theme === 'dark' ? 'light' : 'dark' }),
      },
    ],
    [navigate, setActiveScenarioId, setCheckpointStep, setConfidenceLens, confidenceLens, setJudgeDemoStep, updatePreferences, theme],
  );

  if (!commandPaletteOpen) return null;

  const q = query.trim().toLowerCase();
  const filtered = q
    ? entries.filter((e) => e.label.toLowerCase().includes(q) || e.group.toLowerCase().includes(q) || e.hint.toLowerCase().includes(q))
    : entries;

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center pt-20 px-4 bg-black/75 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label="Global command palette"
      onClick={() => setCommandPaletteOpen(false)}
    >
      <div
        className="w-full max-w-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-3 px-4 py-3 border-b border-[var(--border-subtle)]">
          <Search size={15} className="text-[var(--intelligence-accent)]" />
          <input
            autoFocus
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search pages, scenarios, checkpoints, datasets, actions..."
            className="w-full bg-transparent text-sm text-[var(--text-primary)] placeholder:text-[var(--text-secondary)] outline-none"
          />
          <button
            type="button"
            aria-label="Close command palette"
            onClick={() => setCommandPaletteOpen(false)}
            className="p-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          >
            <X size={15} />
          </button>
        </div>

        <div className="max-h-80 overflow-y-auto divide-y divide-[var(--border-subtle)]/40">
          {filtered.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                item.action();
                setCommandPaletteOpen(false);
                setQuery('');
              }}
              className="w-full flex items-center justify-between gap-4 px-4 py-2.5 text-left hover:bg-[var(--bg-surface)] transition-colors"
            >
              <div>
                <span className="font-mono text-[9px] tracking-[0.14em] text-[var(--intelligence-accent)] mr-2">
                  {item.group}
                </span>
                <span className="text-xs text-[var(--text-primary)]">{item.label}</span>
              </div>
              <span className="flex items-center gap-1.5 font-mono text-[10px] text-[var(--text-secondary)]">
                {item.hint}
                <ArrowRight size={11} />
              </span>
            </button>
          ))}
          {filtered.length === 0 && (
            <div className="px-4 py-6 text-center text-xs text-[var(--text-secondary)]">
              No matching pages, scenarios, or datasets for &ldquo;{query}&rdquo;.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
