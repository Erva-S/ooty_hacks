import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, Cpu, Database, FileSpreadsheet, GitBranch, Upload } from 'lucide-react';
import {
  EmptyState,
  IntegrityBadge,
  PanelCard,
  PanelHeader,
  SkeletonBlock,
} from '../../components/ui/Primitives';
import { platformApi } from '../../services/platformApi';
import { usePlatformStore } from '../../stores/platformStore';

const TRACE_CONSUMER_MAP: Record<string, { metric: string; consumer: string }> = {
  terrain: {
    metric: 'Local Terrain Elevation, Slope & Fuel (4,096 cells)',
    consumer: 'Dashboard Map, Digital Twin, Physics CA & BLACKOUT Models',
  },
  thermal_packets: {
    metric: 'CAL01 / BLIND01 / BLIND02 Asynchronous Thermal Packets',
    consumer: 'Blackout Three-Panel Lab, Evidence Trail, Logistic Forecaster',
  },
  weather_packets: {
    metric: 'Asynchronous Station Wind & Atmosphere Packets',
    consumer: 'Circular Causal Wind Reconstruction, Physics Rollout Prior',
  },
  calibration_truth: {
    metric: 'CAL01 Ground-Truth Labels (Blind Scenarios Withheld)',
    consumer: 'CAL01 LOCO-CV Metrics, Reliability Curve & Reality Gap',
  },
  resources: {
    metric: 'Suppression Unit Speed, Capacity & Cooldown Specs',
    consumer: 'Resource Management Inventory, Stateful Dispatch & Review',
  },
};

const TRACE_ORDER = ['terrain', 'thermal_packets', 'weather_packets', 'calibration_truth', 'resources'] as const;

export default function DataLabPage() {
  const { activeScenarioId, checkpointStep, pushToast } = usePlatformStore();
  const queryClient = useQueryClient();

  const [selectedDatasetId, setSelectedDatasetId] = useState('terrain');
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [activeTraceIdx, setActiveTraceIdx] = useState(0);

  const datasetsQ = useQuery({
    queryKey: ['datasets'],
    queryFn: () => platformApi.datasets(),
  });

  const modelsQ = useQuery({
    queryKey: ['models'],
    queryFn: () => platformApi.models(),
  });

  const validationQ = useQuery({
    queryKey: ['dataset-validation', selectedDatasetId],
    queryFn: () => platformApi.datasetValidation(selectedDatasetId),
    enabled: Boolean(selectedDatasetId),
  });

  const previewQ = useQuery({
    queryKey: ['dataset-preview', selectedDatasetId, activeScenarioId, checkpointStep],
    queryFn: () => platformApi.datasetPreview(selectedDatasetId, activeScenarioId, checkpointStep),
    enabled: Boolean(selectedDatasetId),
  });

  const uploadMutation = useMutation({
    mutationFn: (file: File) => platformApi.uploadDataset(file),
    onSuccess: (res) => {
      pushToast(`Validated and registered CSV dataset: ${res.filename}`, 'success');
      setSelectedDatasetId(res.dataset_id);
      setSelectedFile(null);
      void queryClient.invalidateQueries({ queryKey: ['datasets'] });
    },
    onError: (err) => {
      pushToast(err instanceof Error ? err.message : 'Dataset upload failed', 'error');
    },
  });

  const activeTraceId = TRACE_ORDER[activeTraceIdx] ?? 'terrain';
  const activeDsMeta = (datasetsQ.data ?? []).find((d) => d.id === activeTraceId);
  const activeTraceInfo = TRACE_CONSUMER_MAP[activeTraceId] ?? TRACE_CONSUMER_MAP.terrain;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[var(--border-subtle)] pb-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-[10px] tracking-[0.16em] uppercase text-[#477A5C]">
              08 / DATASET &amp; MODEL LABORATORY
            </span>
            <IntegrityBadge status="Measured" />
          </div>
          <h1 className="mt-1 font-serif text-3xl text-[var(--text-primary)]">
            Datasets, Data Checks &amp; AI Models
          </h1>
          <p className="mt-1 text-xs text-[var(--text-secondary)] max-w-3xl">
            Checks all official CSV files, previews sensor reports up to the chosen step, lets you upload CSV files
            (&lt;= 2 MB), and lists registered AI model details.
          </p>
        </div>

        {/* CSV Upload Form */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (selectedFile) uploadMutation.mutate(selectedFile);
          }}
          className="flex flex-wrap items-center gap-2 border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2"
        >
          <input
            type="file"
            accept=".csv"
            aria-label="Upload CSV dataset"
            onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
            className="font-mono text-[11px] text-[var(--text-secondary)] max-w-[210px]"
          />
          <button
            type="submit"
            disabled={!selectedFile || uploadMutation.isPending}
            className="inline-flex items-center gap-1.5 border border-[#477A5C] bg-[#477A5C]/25 px-3 py-1.5 font-mono text-xs text-[#F3F1E7] disabled:opacity-40"
          >
            <Upload className="w-3.5 h-3.5" />
            {uploadMutation.isPending ? 'Validating...' : 'Upload CSV'}
          </button>
        </form>
      </div>

      {/* Dataset Registry */}
      <PanelCard>
        <PanelHeader
          title="Official &amp; Registered Dataset Registry"
          meta={`${datasetsQ.data?.length ?? 0} datasets indexed`}
          right={<Database className="w-4 h-4 text-[#A8D5BA]" />}
        />
        {datasetsQ.isLoading ? (
          <SkeletonBlock className="h-56" />
        ) : (
          <div className="overflow-x-auto max-h-72 overflow-y-auto">
            <table className="w-full text-left font-mono text-[11px]">
              <thead className="sticky top-0 bg-[var(--bg-surface)] border-b border-[var(--border-subtle)] text-[var(--text-secondary)]">
                <tr>
                  <th className="py-2 pr-3">ID</th>
                  <th className="py-2 pr-3">FILENAME</th>
                  <th className="py-2 pr-3">CATEGORY</th>
                  <th className="py-2 pr-3">ROWS</th>
                  <th className="py-2 pr-3">MISSING</th>
                  <th className="py-2 pr-3">DEDUP</th>
                  <th className="py-2">STATUS</th>
                </tr>
              </thead>
              <tbody>
                {(datasetsQ.data ?? []).map((ds) => (
                  <tr
                    key={ds.id}
                    onClick={() => setSelectedDatasetId(ds.id)}
                    className={`border-b border-[var(--border-subtle)]/40 cursor-pointer hover:bg-[var(--bg-secondary)] ${
                      selectedDatasetId === ds.id ? 'bg-[#477A5C]/15' : ''
                    }`}
                  >
                    <td className="py-2 pr-3 text-[#A8D5BA] font-semibold">{ds.id}</td>
                    <td className="py-2 pr-3">{ds.filename}</td>
                    <td className="py-2 pr-3">{ds.category}</td>
                    <td className="py-2 pr-3">{ds.row_count.toLocaleString()}</td>
                    <td className="py-2 pr-3">{ds.missing_values}</td>
                    <td className="py-2 pr-3">{ds.duplicates_removed}</td>
                    <td className="py-2">
                      <span className="inline-flex items-center gap-1 text-[#477A5C]">
                        <CheckCircle2 className="w-3 h-3" /> {ds.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </PanelCard>

      {/* Validation & Causal Preview */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <PanelCard className="lg:col-span-5">
          <PanelHeader
            title={`Schema Validation · ${selectedDatasetId}`}
            meta={validationQ.data?.valid ? 'PASSED' : 'CHECK'}
            right={<FileSpreadsheet className="w-4 h-4 text-[#A8D5BA]" />}
          />
          {validationQ.isLoading ? (
            <SkeletonBlock className="h-48" />
          ) : validationQ.data ? (
            <div className="space-y-3 font-mono text-xs">
              <div className="grid grid-cols-2 gap-2">
                <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2">
                  <div className="text-[10px] text-[var(--text-secondary)]">MISSING VALUES</div>
                  <div className="text-sm">{validationQ.data.missing_values_total}</div>
                </div>
                <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2">
                  <div className="text-[10px] text-[var(--text-secondary)]">DUPLICATE ROWS</div>
                  <div className="text-sm">{validationQ.data.duplicate_rows}</div>
                </div>
              </div>

              <div>
                <div className="text-[10px] text-[var(--text-secondary)] mb-1 uppercase">Preprocessing Pipeline Stages</div>
                <div className="flex flex-wrap gap-1.5">
                  {validationQ.data.pipeline_stages.map((st, idx) => (
                    <span
                      key={st}
                      className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-2 py-0.5 text-[10px]"
                    >
                      {idx + 1}. {st}
                    </span>
                  ))}
                </div>
              </div>

              <div>
                <div className="text-[10px] text-[var(--text-secondary)] mb-1 uppercase">Columns &amp; Data Types</div>
                <div className="max-h-36 overflow-y-auto border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2 space-y-1 text-[11px]">
                  {validationQ.data.columns.map((col) => (
                    <div key={col} className="flex justify-between">
                      <span>{col}</span>
                      <span className="text-[#A8D5BA]">{validationQ.data?.dtypes[col] ?? 'object'}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            <EmptyState title="Select a Dataset" description="Click any row above to inspect its validation metrics." />
          )}
        </PanelCard>

        <PanelCard className="lg:col-span-7">
          <PanelHeader
            title={`Causal Dataset Preview · ${selectedDatasetId}`}
            meta={previewQ.data?.causality_filtered ? `Filtered (${activeScenarioId} <= ${checkpointStep})` : 'Reference Table'}
          />
          {previewQ.isLoading ? (
            <SkeletonBlock className="h-56" />
          ) : previewQ.data && previewQ.data.rows.length > 0 ? (
            <div className="overflow-x-auto max-h-72 overflow-y-auto">
              <table className="w-full text-left font-mono text-[11px]">
                <thead className="sticky top-0 bg-[var(--bg-surface)] border-b border-[var(--border-subtle)] text-[var(--text-secondary)]">
                  <tr>
                    {previewQ.data.columns.map((c) => (
                      <th key={c} className="py-1.5 pr-3 whitespace-nowrap">
                        {c}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {previewQ.data.rows.slice(0, 15).map((row, idx) => (
                    <tr key={idx} className="border-b border-[var(--border-subtle)]/40">
                      {previewQ.data!.columns.map((c) => (
                        <td key={c} className="py-1.5 pr-3 whitespace-nowrap">
                          {row[c] === null || row[c] === undefined ? 'null' : String(row[c])}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState title="No Preview Rows Available" description="Ensure selected dataset is accessible." />
          )}
        </PanelCard>
      </div>

      {/* Innovation: Data Provenance Explorer + Model Registry */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <PanelCard className="lg:col-span-6">
          <PanelHeader
            title="Innovation · Data Provenance Explorer"
            meta="Trace value -> CSV -> Pipeline"
            right={<GitBranch className="w-4 h-4 text-[#A8D5BA]" />}
          />
          <div className="flex flex-wrap gap-1.5 mb-3">
            {TRACE_ORDER.map((id, i) => (
              <button
                key={id}
                type="button"
                onClick={() => {
                  setActiveTraceIdx(i);
                  setSelectedDatasetId(id);
                }}
                className={`border px-2.5 py-1 font-mono text-[10px] ${
                  activeTraceIdx === i
                    ? 'border-[#A8D5BA] bg-[#477A5C]/25 text-[#A8D5BA]'
                    : 'border-[var(--border-subtle)] text-[var(--text-secondary)]'
                }`}
              >
                {id}
              </button>
            ))}
          </div>
          <div className="space-y-2 border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-3 font-mono text-xs">
            <div>
              <span className="text-[var(--text-secondary)]">OUTPUT VALUE: </span>
              <span className="text-[var(--text-primary)]">{activeTraceInfo.metric}</span>
            </div>
            <div>
              <span className="text-[var(--text-secondary)]">SOURCE CSV: </span>
              <span className="text-[#A8D5BA] break-all">
                {activeDsMeta?.source_path ?? `core_reference/${activeTraceId}.csv`} ({activeDsMeta?.row_count?.toLocaleString() ?? '—'} rows · v{activeDsMeta?.version ?? '1.0.0'})
              </span>
            </div>
            <div>
              <span className="text-[var(--text-secondary)]">SHA-256 / CHECKS: </span>
              <span className="text-[var(--text-primary)]">
                {activeDsMeta?.sha256 ? `${activeDsMeta.sha256.slice(0, 16)}… · ` : ''}
                {validationQ.data?.dataset_id === activeTraceId && validationQ.data.anomalies_handled.length > 0
                  ? validationQ.data.anomalies_handled.join(' · ')
                  : `${activeDsMeta?.duplicates_removed ?? 0} duplicates removed · ${activeDsMeta?.missing_values ?? 0} missing/sentinels handled`}
              </span>
            </div>
            <div>
              <span className="text-[var(--text-secondary)]">CONSUMED BY: </span>
              <span className="text-[#EAB54D]">{activeTraceInfo.consumer}</span>
            </div>
          </div>
        </PanelCard>

        <PanelCard className="lg:col-span-6">
          <PanelHeader
            title="Registered Models"
            meta={`${modelsQ.data?.length ?? 0} artifacts`}
            right={<Cpu className="w-4 h-4 text-[#EAB54D]" />}
          />
          {modelsQ.isLoading ? (
            <SkeletonBlock className="h-44" />
          ) : (modelsQ.data ?? []).length === 0 ? (
            <EmptyState title="No Models Registered" description="Model registry metadata loads from FastAPI SQLite." />
          ) : (
            <div className="space-y-2 max-h-56 overflow-y-auto">
              {(modelsQ.data ?? []).map((m) => (
                <div key={m.id} className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono text-xs text-[#A8D5BA] font-semibold">
                      {m.id} <span className="text-[var(--text-secondary)]">v{m.version}</span>
                    </span>
                    <span className="font-mono text-[10px] text-[var(--text-secondary)]">{m.algorithm}</span>
                  </div>
                  <p className="mt-1 text-[11px] text-[var(--text-secondary)]">{m.limitations}</p>
                </div>
              ))}
            </div>
          )}
        </PanelCard>
      </div>
    </div>
  );
}
