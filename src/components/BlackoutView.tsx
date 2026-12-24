import { useEffect, useRef, useState } from 'react';
import { Download, RadioTower, ShieldAlert, TriangleAlert } from 'lucide-react';
import { api, getApiBaseUrl } from '../services/api';
import type {
  BlackoutCalibrationResponse,
  BlackoutCellResponse,
  BlackoutCheckpointResponse,
  BlackoutScenarioId,
  BlackoutScenarioSummary,
  BlackoutStatusResponse,
} from '../types';

type HeatmapLayer = 'p_burning_now' | 'p_affected_now' | 'p_new_30m' | 'p_new_60m' | 'uncertainty';

const LAYER_LABELS: { id: HeatmapLayer; label: string }[] = [
  { id: 'p_burning_now', label: 'ACTIVE BURNING NOW' },
  { id: 'p_affected_now', label: 'CUMULATIVE AFFECTED' },
  { id: 'p_new_30m', label: '+30M NEW SPREAD' },
  { id: 'p_new_60m', label: '+60M NEW SPREAD' },
  { id: 'uncertainty', label: 'SPATIAL UNCERTAINTY' },
];

function colorForProbability(value: number, layer: HeatmapLayer): string {
  const v = Math.max(0, Math.min(1, value));
  if (layer === 'uncertainty') {
    const r = Math.round(24 + v * 212);
    const g = Math.round(36 + v * 158);
    const b = Math.round(38 + (1 - Math.abs(v - 0.5)) * 120);
    return `rgb(${r},${g},${b})`;
  }
  if (layer === 'p_new_30m' || layer === 'p_new_60m') {
    const r = Math.round(18 + v * 234);
    const g = Math.round(30 + Math.pow(v, 0.8) * 165);
    const b = Math.round(28 + (1 - v) * 28);
    return `rgb(${r},${g},${b})`;
  }
  if (layer === 'p_affected_now') {
    const r = Math.round(20 + v * 195);
    const g = Math.round(34 + (1 - v) * 26 + v * 68);
    const b = Math.round(30 + v * 25);
    return `rgb(${r},${g},${b})`;
  }
  const r = Math.round(18 + Math.pow(v, 0.65) * 237);
  const g = Math.round(28 + v * 84);
  const b = Math.round(26 + v * 32);
  return `rgb(${r},${g},${b})`;
}

export default function BlackoutView() {
  const [scenarios, setScenarios] = useState<BlackoutScenarioSummary[]>([]);
  const [scenarioId, setScenarioId] = useState<BlackoutScenarioId>('BLIND01');
  const [cutoffStep, setCutoffStep] = useState<number>(30);
  const [layer, setLayer] = useState<HeatmapLayer>('p_burning_now');
  const [checkpoint, setCheckpoint] = useState<BlackoutCheckpointResponse | null>(null);
  const [statusData, setStatusData] = useState<BlackoutStatusResponse | null>(null);
  const [calibration, setCalibration] = useState<BlackoutCalibrationResponse | null>(null);
  const [selectedCoord, setSelectedCoord] = useState<{ row: number; col: number }>({ row: 31, col: 31 });
  const [cellDetail, setCellDetail] = useState<BlackoutCellResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([api.blackoutScenarios(), api.blackoutStatus(), api.blackoutCalibration()])
      .then(([scenRes, statRes, calRes]) => {
        if (!active) return;
        setScenarios(scenRes.scenarios);
        setStatusData(statRes);
        setCalibration(calRes);
        const firstBlind = scenRes.scenarios.find((s) => s.scenario_id === 'BLIND01') ?? scenRes.scenarios[0];
        if (firstBlind) {
          setScenarioId(firstBlind.scenario_id);
          setCutoffStep(firstBlind.checkpoints.includes(30) ? 30 : firstBlind.checkpoints[0] ?? 18);
        }
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : 'Unable to load THE BLACKOUT metadata');
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    api
      .blackoutCheckpoint(scenarioId, cutoffStep)
      .then((data) => {
        if (!active) return;
        setCheckpoint(data);
        setLoading(false);
      })
      .catch((err) => {
        if (!active) return;
        setLoading(false);
        setError(err instanceof Error ? err.message : 'Checkpoint request failed');
      });
    return () => {
      active = false;
    };
  }, [scenarioId, cutoffStep]);

  useEffect(() => {
    let active = true;
    api
      .blackoutCell(scenarioId, cutoffStep, selectedCoord.row, selectedCoord.col)
      .then((detail) => {
        if (active) setCellDetail(detail);
      })
      .catch(() => {
        // Keep previously inspected cell details on transient poll failures
      });
    return () => {
      active = false;
    };
  }, [scenarioId, cutoffStep, selectedCoord.row, selectedCoord.col]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !checkpoint) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const matrix = checkpoint[layer];
    const scale = 6;
    canvas.width = 64 * scale;
    canvas.height = 64 * scale;

    for (let r = 0; r < 64; r++) {
      const rowArr = matrix[r] ?? [];
      for (let c = 0; c < 64; c++) {
        ctx.fillStyle = colorForProbability(rowArr[c] ?? 0, layer);
        ctx.fillRect(c * scale, r * scale, scale, scale);
      }
    }

    // Selected coordinate crosshair
    ctx.strokeStyle = '#ffffff';
    ctx.lineWidth = 1.5;
    ctx.strokeRect(selectedCoord.col * scale + 0.5, selectedCoord.row * scale + 0.5, scale - 1, scale - 1);

    // Draw U1..U6 dispatch target pins
    ctx.font = 'bold 9px monospace';
    checkpoint.dispatch_plan.forEach((d) => {
      if (d.target_row !== undefined && d.target_col !== undefined) {
        const cx = d.target_col * scale + scale / 2;
        const cy = d.target_row * scale + scale / 2;
        ctx.fillStyle = '#5eead4';
        ctx.beginPath();
        ctx.arc(cx, cy, 4, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = '#f8fafc';
        ctx.fillText(d.unit_id, Math.min(365, cx + 5), Math.max(10, cy - 3));
      }
    });
  }, [checkpoint, layer, selectedCoord]);

  const activeScenario = scenarios.find((s) => s.scenario_id === scenarioId);
  const checkpoints = activeScenario?.checkpoints ?? [18, 30, 42, 54, 66];

  const handleCanvasClick = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const col = Math.max(0, Math.min(63, Math.floor(((e.clientX - rect.left) / rect.width) * 64)));
    const row = Math.max(0, Math.min(63, Math.floor(((e.clientY - rect.top) / rect.height) * 64)));
    setSelectedCoord({ row, col });
  };

  const handleExportCheckpoint = async () => {
    const base = getApiBaseUrl();
    let payload: unknown = checkpoint;
    if (base !== undefined) {
      try {
        const res = await fetch(`${base}/api/blackout/export/${scenarioId}/${cutoffStep}`);
        if (res.ok) {
          payload = await res.json();
        }
      } catch {
        // Fallback to currently rendered checkpoint data
      }
    }
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `fireline-blackout-${scenarioId}-step${cutoffStep}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const sourceEntries = Object.entries(
    checkpoint?.source_reliability ?? statusData?.source_reliability ?? {},
  );
  const pooledMetrics = Object.entries(calibration?.pooled_loco_cv_metrics ?? {});

  return (
    <main className="content-page">
      <div className="analytics-top-row">
        <div>
          <div className="eyebrow">
            <span className="eyebrow-mark" /> BONUS MISSION <span className="slash">/</span> THE BLACKOUT
          </div>
          <h1>
            Resilient intelligence under partial observability<span className="heading-period">.</span>
          </h1>
          <p className="lead">
            Strictly causal state reconstruction (<code>available_step &lt;= cutoff_step</code>) fusing
            unreliable multi-source thermal packets, wind shifts, and uncertainty-aware U1–U6 dispatch.
          </p>
        </div>
        <div className="analytics-actions">
          <button type="button" className="export-btn" onClick={() => void handleExportCheckpoint()}>
            <Download size={14} /> EXPORT CHECKPOINT (.JSON)
          </button>
        </div>
      </div>

      <div className="blackout-controls-row">
        <div className="blackout-control-group">
          <span>SCENARIO</span>
          <div className="segmented-control" role="group" aria-label="Blackout scenario">
            {(['CAL01', 'BLIND01', 'BLIND02'] as BlackoutScenarioId[]).map((sid) => (
              <button
                key={sid}
                type="button"
                className={scenarioId === sid ? 'active' : ''}
                onClick={() => {
                  setScenarioId(sid);
                  const found = scenarios.find((s) => s.scenario_id === sid);
                  if (found && !found.checkpoints.includes(cutoffStep)) {
                    setCutoffStep(found.checkpoints[0] ?? 18);
                  }
                }}
              >
                {sid}
              </button>
            ))}
          </div>
        </div>

        <div className="blackout-control-group">
          <span>CAUSAL CHECKPOINT (T+MIN)</span>
          <div className="segmented-control" role="group" aria-label="Checkpoint cutoff step">
            {checkpoints.map((cp) => (
              <button
                key={cp}
                type="button"
                className={cutoffStep === cp ? 'active' : ''}
                onClick={() => setCutoffStep(cp)}
              >
                STEP {cp} ({cp * 10}M)
              </button>
            ))}
          </div>
        </div>
      </div>

      {error && (
        <div className="api-error-banner" role="alert" style={{ marginBottom: 16 }}>
          <span>{error}</span>
        </div>
      )}

      <div className="kpi-strip">
        <div className="kpi-card">
          <span>CAUSAL PACKETS</span>
          <strong>{checkpoint ? checkpoint.causal_thermal_packets : '—'}</strong>
          <em>available_step &lt;= {cutoffStep}</em>
        </div>
        <div className="kpi-card">
          <span>OBSERVED CELLS</span>
          <strong>
            {checkpoint ? checkpoint.observed_cells_count : '—'} <small>/ 4096</small>
          </strong>
          <em>Sensor blackout coverage</em>
        </div>
        <div className="kpi-card accent">
          <span>SENSOR CONFLICTS</span>
          <strong>{checkpoint ? checkpoint.sensor_conflicts_detected : '—'}</strong>
          <em>Multi-source disagreements &gt; 0.40</em>
        </div>
        <div className="kpi-card">
          <span>CAUSAL WIND ESTIMATE</span>
          <strong>
            {checkpoint ? checkpoint.wind_estimate.wind_speed_m_s.toFixed(1) : '—'} <small>M/S</small>
          </strong>
          <em>
            From {checkpoint ? checkpoint.wind_estimate.wind_from_deg.toFixed(0) : '—'}° ·{' '}
            {checkpoint ? checkpoint.wind_estimate.packet_count : 0} packets
          </em>
        </div>
      </div>

      <div className="blackout-grid">
        <section className="chart-card">
          <div className="chart-head">
            <h3>64×64 PROBABILISTIC FORECAST FIELD</h3>
            <span>{loading ? 'RECONSTRUCTING...' : `${scenarioId} · STEP ${cutoffStep}`}</span>
          </div>
          <div className="blackout-layer-tabs" role="tablist" aria-label="Blackout probability layers">
            {LAYER_LABELS.map((item) => (
              <button
                key={item.id}
                type="button"
                role="tab"
                aria-selected={layer === item.id}
                className={layer === item.id ? 'blackout-tab active' : 'blackout-tab'}
                onClick={() => setLayer(item.id)}
              >
                {item.label}
              </button>
            ))}
          </div>
          <div className="blackout-canvas-wrap">
            <canvas
              ref={canvasRef}
              onClick={handleCanvasClick}
              className="blackout-canvas"
              aria-label="Blackout 64x64 forecast grid"
            />
            <div className="blackout-canvas-meta">
              <span>CLICK ANY CELL TO INSPECT CAUSAL SENSOR HISTORY · TEAL DOTS = U1–U6 TARGETS</span>
              <span>CELL {cellDetail?.cell_id ?? `R${selectedCoord.row}-C${selectedCoord.col}`}</span>
            </div>
          </div>
        </section>

        <section className="chart-card">
          <div className="chart-head">
            <h3>CELL INSPECTION & SOURCE RELIABILITY</h3>
            <span>
              ({selectedCoord.row}, {selectedCoord.col})
            </span>
          </div>
          <div className="val-grid">
            <div>
              <span>P(BURNING NOW)</span>
              <strong>{cellDetail ? `${Math.round(cellDetail.p_burning_now * 100)}%` : '—'}</strong>
            </div>
            <div>
              <span>P(AFFECTED NOW)</span>
              <strong>{cellDetail ? `${Math.round(cellDetail.p_affected_now * 100)}%` : '—'}</strong>
            </div>
            <div>
              <span>+30M NEW SPREAD</span>
              <strong>{cellDetail ? `${Math.round(cellDetail.p_new_30m * 100)}%` : '—'}</strong>
            </div>
            <div>
              <span>+60M NEW SPREAD</span>
              <strong>{cellDetail ? `${Math.round(cellDetail.p_new_60m * 100)}%` : '—'}</strong>
            </div>
          </div>

          {cellDetail && (
            <div className="blackout-cell-env">
              <span>ELEV {cellDetail.elevation_m.toFixed(0)}m</span>
              <span>FUEL {(cellDetail.fuel * 100).toFixed(0)}%</span>
              <span>MOISTURE {(cellDetail.moisture * 100).toFixed(0)}%</span>
              <span>UNCERTAINTY {(cellDetail.uncertainty * 100).toFixed(0)}%</span>
              {cellDetail.conflict_detected && (
                <span className="blackout-conflict-pill">
                  <TriangleAlert size={11} /> SENSOR CONFLICT
                </span>
              )}
            </div>
          )}

          <div className="blackout-subhead">
            <RadioTower size={13} /> CAL01 CALIBRATED SOURCE RELIABILITY
          </div>
          <div className="reliability-bars">
            {sourceEntries.map(([src, score]) => (
              <div key={src} className="rel-row">
                <span>{src}</span>
                <div className="rel-track">
                  <div className="rel-fill" style={{ width: `${Math.round(score * 100)}%` }} />
                </div>
                <b>{(score * 100).toFixed(1)}%</b>
              </div>
            ))}
          </div>

          <div className="blackout-subhead">
            <ShieldAlert size={13} /> CAUSAL CELL PACKETS (AVAILABLE &lt;= STEP {cutoffStep})
          </div>
          {cellDetail && cellDetail.causal_packets.length > 0 ? (
            <div className="metrics-table" style={{ marginTop: 8 }}>
              <div>
                <span>Source · Event / Arrival</span>
                <b>Thermal</b>
                <b>Quality · Rel</b>
              </div>
              {cellDetail.causal_packets.slice(0, 5).map((pkt, idx) => (
                <div key={`${pkt.source_id}-${pkt.event_step}-${idx}`}>
                  <span>
                    {pkt.source_id} · T{pkt.event_step} → T{pkt.available_step}
                  </span>
                  <b>{(pkt.value * 100).toFixed(0)}%</b>
                  <b>
                    {pkt.quality_hint.toFixed(2)} · {(pkt.reliability * 100).toFixed(0)}%
                  </b>
                </div>
              ))}
            </div>
          ) : (
            <p className="blackout-empty-note">
              No direct causal packets at this cell — state reconstructed via neighbor priors & terrain model.
            </p>
          )}
        </section>
      </div>

      <div className="charts-grid">
        <section className="chart-card">
          <div className="chart-head">
            <h3>U1–U6 UNCERTAINTY-AWARE DISPATCH PLAN</h3>
            <span>STEP {cutoffStep} TARGET ALLOCATION</span>
          </div>
          <div className="metrics-table" style={{ marginTop: 0 }}>
            <div>
              <span>Unit · Start → Target</span>
              <b>ETA · Capacity</b>
              <b>Burn / +30m / Priority</b>
            </div>
            {(checkpoint?.dispatch_plan ?? []).map((item) => (
              <div key={item.unit_id}>
                <span>
                  {item.unit_id} · {item.start_cell} → {item.target_cell ?? 'STANDBY'}
                </span>
                <b>
                  {item.eta_min !== null ? `${item.eta_min} min` : '—'} · {item.capacity_cells} cells
                </b>
                <b>
                  {item.p_burning_now !== undefined ? `${(item.p_burning_now * 100).toFixed(0)}%` : '—'} /{' '}
                  {item.p_new_30m !== undefined ? `${(item.p_new_30m * 100).toFixed(0)}%` : '—'} /{' '}
                  {item.priority_score !== undefined ? item.priority_score.toFixed(3) : '—'}
                </b>
              </div>
            ))}
          </div>
        </section>

        <section className="chart-card">
          <div className="chart-head">
            <h3>CAL01 LEAVE-ONE-CHECKPOINT-OUT VALIDATION</h3>
            <span>POOLED 5-FOLD LOCO CV</span>
          </div>
          <div className="metrics-table" style={{ marginTop: 0 }}>
            <div>
              <span>Forecast Target</span>
              <b>ROC-AUC · PR-AUC</b>
              <b>Brier · Prevalence</b>
            </div>
            {pooledMetrics.map(([target, m]) => (
              <div key={target}>
                <span>{target}</span>
                <b>
                  {m.roc_auc.toFixed(4)} · {m.pr_auc.toFixed(4)}
                </b>
                <b>
                  {m.brier_score.toFixed(4)} · {(m.prevalence * 100).toFixed(1)}%
                </b>
              </div>
            ))}
          </div>
        </section>
      </div>
    </main>
  );
}
