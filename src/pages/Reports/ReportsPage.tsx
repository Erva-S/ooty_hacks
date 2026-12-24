import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, FileText, PlusCircle, Printer, ShieldAlert } from 'lucide-react';
import {
  EmptyState,
  IntegrityBadge,
  PanelCard,
  PanelHeader,
  SkeletonBlock,
} from '../../components/ui/Primitives';
import { csvSafeCell, downloadTextFile } from '../../lib/utils';
import { platformApi } from '../../services/platformApi';
import { usePlatformStore } from '../../stores/platformStore';

const REPORT_TYPES = [
  { id: 'scenario_summary', label: 'Scenario Summary' },
  { id: 'model_evaluation', label: 'Model Evaluation Report' },
  { id: 'observation_quality', label: 'Observation Quality Report' },
  { id: 'resource_utilization', label: 'Resource Utilisation Report' },
  { id: 'blackout_uncertainty', label: 'BLACKOUT Uncertainty Report' },
  { id: 'baseline_comparison', label: 'Baseline Comparison Report' },
] as const;

export default function ReportsPage() {
  const { activeScenarioId, checkpointStep, pushToast } = usePlatformStore();
  const queryClient = useQueryClient();

  const [reportType, setReportType] = useState<string>('blackout_uncertainty');
  const [title, setTitle] = useState('');
  const [notes, setNotes] = useState('Prepared for scientific decision-support audit.');
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const reportsQ = useQuery({
    queryKey: ['reports'],
    queryFn: () => platformApi.reports(),
  });

  const activeReport = reportsQ.data?.find((r) => r.id === selectedId) ?? reportsQ.data?.[0] ?? null;

  const createMutation = useMutation({
    mutationFn: () =>
      platformApi.createReport({
        report_type: reportType,
        title: title.trim() || undefined,
        scenario_id: activeScenarioId,
        cutoff_step: checkpointStep,
        notes,
      }),
    onSuccess: (created) => {
      setSelectedId(created.id);
      setTitle('');
      pushToast(`Generated report "${created.title}"`, 'success');
      void queryClient.invalidateQueries({ queryKey: ['reports'] });
    },
    onError: () => pushToast('Failed to generate report', 'error'),
  });

  function exportCsvReport() {
    if (!activeReport) return;
    const c = activeReport.content as {
      scenario_id?: string;
      cutoff_step?: number;
      generated_at?: string;
      expected_totals?: Record<string, unknown>;
      dispatch_plan?: Array<Record<string, unknown>>;
    };
    const lines: string[] = ['section,key,value'];
    lines.push(['metadata', 'report_id', activeReport.id].map(csvSafeCell).join(','));
    lines.push(['metadata', 'title', activeReport.title].map(csvSafeCell).join(','));
    lines.push(['metadata', 'notes', activeReport.notes ?? ''].map(csvSafeCell).join(','));
    lines.push(['metadata', 'scenario_id', c.scenario_id ?? activeReport.scenario_id].map(csvSafeCell).join(','));
    lines.push(['metadata', 'cutoff_step', c.cutoff_step ?? checkpointStep].map(csvSafeCell).join(','));
    for (const [k, v] of Object.entries(c.expected_totals ?? {})) {
      lines.push(['forecast_totals', k, v].map(csvSafeCell).join(','));
    }
    downloadTextFile(`${activeReport.id}.csv`, lines.join('\n'), 'text/csv');
    pushToast(`Exported ${activeReport.id}.csv`, 'success');
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[var(--border-subtle)] pb-4 print:hidden">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-[10px] tracking-[0.16em] uppercase text-[#477A5C]">
              09 / INCIDENT &amp; SCIENTIFIC REPORTS
            </span>
            <IntegrityBadge status="Model-estimated" />
          </div>
          <h1 className="mt-1 font-serif text-3xl text-[var(--text-primary)]">
            Decision-Support Reporting &amp; Export Center
          </h1>
          <p className="mt-1 text-xs text-[var(--text-secondary)] max-w-3xl">
            Create clear summary reports for any scenario and time step, including calculated totals and known limits.
            Export cleanly as PDF (Print Layout), CSV, or JSON.
          </p>
        </div>

        {activeReport && (
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => window.print()}
              className="inline-flex items-center gap-1.5 border border-[#477A5C] bg-[#477A5C]/25 px-3 py-1.5 font-mono text-xs text-[#F3F1E7]"
            >
              <Printer className="w-3.5 h-3.5" /> PDF / Print
            </button>
            <button
              type="button"
              onClick={exportCsvReport}
              className="inline-flex items-center gap-1.5 border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-3 py-1.5 font-mono text-xs text-[var(--text-primary)]"
            >
              <Download className="w-3.5 h-3.5" /> Export CSV
            </button>
            <button
              type="button"
              onClick={() =>
                downloadTextFile(
                  `${activeReport.id}.json`,
                  JSON.stringify(activeReport, null, 2),
                  'application/json',
                )
              }
              className="inline-flex items-center gap-1.5 border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-3 py-1.5 font-mono text-xs text-[var(--text-primary)]"
            >
              <Download className="w-3.5 h-3.5" /> Export JSON
            </button>
          </div>
        )}
      </div>

      {/* Report Generator */}
      <PanelCard className="print:hidden">
        <PanelHeader
          title="Generate New Report"
          meta={`Active: ${activeScenarioId} · Step ${checkpointStep} (${checkpointStep * 10}m)`}
        />
        <div className="grid grid-cols-1 md:grid-cols-12 gap-3 items-end font-mono text-xs">
          <div className="md:col-span-3">
            <label className="block text-[10px] text-[var(--text-secondary)] mb-1">REPORT TYPE</label>
            <select
              value={reportType}
              onChange={(e) => setReportType(e.target.value)}
              className="w-full border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2"
            >
              {REPORT_TYPES.map((rt) => (
                <option key={rt.id} value={rt.id}>
                  {rt.label}
                </option>
              ))}
            </select>
          </div>

          <div className="md:col-span-3">
            <label className="block text-[10px] text-[var(--text-secondary)] mb-1">CUSTOM TITLE (OPTIONAL)</label>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder={`${activeScenarioId} Step ${checkpointStep} Audit`}
              className="w-full border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2"
            />
          </div>

          <div className="md:col-span-4">
            <label className="block text-[10px] text-[var(--text-secondary)] mb-1">RESEARCH NOTES</label>
            <input
              type="text"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              className="w-full border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2"
            />
          </div>

          <div className="md:col-span-2">
            <button
              type="button"
              onClick={() => createMutation.mutate()}
              disabled={createMutation.isPending}
              className="w-full inline-flex items-center justify-center gap-1.5 border border-[#477A5C] bg-[#477A5C]/25 hover:bg-[#477A5C]/40 px-3 py-2 text-[#F3F1E7]"
            >
              <PlusCircle className="w-3.5 h-3.5" />
              {createMutation.isPending ? 'Saving...' : 'Generate'}
            </button>
          </div>
        </div>
      </PanelCard>

      {/* Split Layout: Report Archive + Printable Inspector */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <PanelCard className="lg:col-span-4 print:hidden">
          <PanelHeader title="Saved Reports" meta={`${reportsQ.data?.length ?? 0} archived`} />
          {reportsQ.isLoading ? (
            <SkeletonBlock className="h-64" />
          ) : (reportsQ.data ?? []).length === 0 ? (
            <EmptyState title="No Reports Archived" description="Click Generate above to persist your first report." />
          ) : (
            <div className="space-y-2 max-h-[480px] overflow-y-auto">
              {(reportsQ.data ?? []).map((rpt) => (
                <button
                  key={rpt.id}
                  type="button"
                  onClick={() => setSelectedId(rpt.id)}
                  className={`w-full text-left border p-2.5 transition-colors ${
                    activeReport?.id === rpt.id
                      ? 'border-[#A8D5BA] bg-[#477A5C]/15'
                      : 'border-[var(--border-subtle)] bg-[var(--bg-secondary)] hover:border-[#477A5C]'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 font-mono text-xs text-[var(--text-primary)]">
                    <span className="inline-flex items-center gap-1.5 truncate">
                      <FileText className="w-3.5 h-3.5 text-[#A8D5BA] shrink-0" />
                      {rpt.title}
                    </span>
                  </div>
                  <div className="mt-1 font-mono text-[10px] text-[var(--text-secondary)]">
                    {rpt.scenario_id} · {rpt.report_type} · {rpt.created_at.slice(0, 16)}
                  </div>
                </button>
              ))}
            </div>
          )}
        </PanelCard>

        <PanelCard className="lg:col-span-8 print:col-span-12">
          {!activeReport ? (
            <EmptyState
              title="Select or Generate a Report"
              description="Archived report contents, limitations, expected totals, and dispatch reviews appear here."
            />
          ) : (
            <div className="space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--border-subtle)] pb-3">
                <div>
                  <div className="font-mono text-[10px] uppercase tracking-[0.14em] text-[#477A5C]">
                    FIRELINE AI SCIENTIFIC REPORT · {activeReport.id}
                  </div>
                  <h2 className="mt-1 font-serif text-2xl text-[var(--text-primary)]">{activeReport.title}</h2>
                  <div className="mt-1 font-mono text-[11px] text-[var(--text-secondary)]">
                    Scenario {activeReport.scenario_id} · Generated {activeReport.created_at}
                  </div>
                </div>
                <IntegrityBadge status={activeReport.integrity_status} />
              </div>

              {/* Expected Totals */}
              {Boolean((activeReport.content as { expected_totals?: Record<string, unknown> }).expected_totals) && (
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 font-mono text-xs">
                  {Object.entries(
                    (activeReport.content as { expected_totals: Record<string, unknown> }).expected_totals,
                  ).map(([k, v]) => (
                    <div key={k} className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2.5">
                      <div className="text-[10px] text-[var(--text-secondary)] uppercase">{k.replace(/_/g, ' ')}</div>
                      <div className="mt-1 text-sm text-[var(--text-primary)]">{String(v)}</div>
                    </div>
                  ))}
                </div>
              )}

              {/* Warnings / Limitations */}
              <div className="border border-[#EAB54D]/40 bg-[#EAB54D]/10 p-3 text-xs space-y-1">
                <div className="flex items-center gap-1.5 font-mono text-[10px] uppercase text-[#EAB54D]">
                  <ShieldAlert className="w-3.5 h-3.5" /> Scientific Limitations &amp; Data Warnings
                </div>
                {(
                  ((activeReport.content as { limitations?: string[] }).limitations as string[] | undefined) ?? [
                    'Conditioned strictly on packets with available_step <= cutoff_step.',
                    'Experimental research predictions; do not treat as verified real-world emergency orders.',
                  ]
                ).map((lim, i) => (
                  <p key={i} className="text-[var(--text-secondary)]">
                    • {lim}
                  </p>
                ))}
              </div>

              {activeReport.notes && (
                <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-3 text-xs">
                  <div className="font-mono text-[10px] text-[var(--text-secondary)] uppercase mb-1">Research Notes</div>
                  <p>{activeReport.notes}</p>
                </div>
              )}

              <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-3">
                <div className="font-mono text-[10px] text-[var(--text-secondary)] uppercase mb-2">
                  Structured Report Payload
                </div>
                <pre className="font-mono text-[11px] overflow-x-auto max-h-60 text-[var(--text-secondary)]">
                  {JSON.stringify(activeReport.content, null, 2)}
                </pre>
              </div>
            </div>
          )}
        </PanelCard>
      </div>
    </div>
  );
}
