import { useEffect, useRef, useState } from 'react';
import { Download, Play } from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { GRID_SIZE } from '../fixtures/demo';
import { api, getApiBaseUrl } from '../services/api';
import { useMission } from '../store/mission';
import type { CompareBenchmarkResponse } from '../types';

function FootprintCanvas({ stateGrid, label }: { stateGrid: number[]; label: string }) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const scale = 3;
    canvas.width = GRID_SIZE * scale;
    canvas.height = GRID_SIZE * scale;

    for (let r = 0; r < GRID_SIZE; r++) {
      for (let c = 0; c < GRID_SIZE; c++) {
        const st = stateGrid[r * GRID_SIZE + c] ?? 0;
        if (st === 1) ctx.fillStyle = '#ff5733';
        else if (st === 2) ctx.fillStyle = '#44d6c6';
        else if (st === 3) ctx.fillStyle = '#733829';
        else ctx.fillStyle = '#17241e';
        ctx.fillRect(c * scale, r * scale, scale, scale);
      }
    }
  }, [stateGrid]);

  return (
    <div className="footprint-wrap">
      <canvas ref={canvasRef} className="footprint-canvas" aria-label={label} />
      <div className="footprint-legend">
        <span>
          <i style={{ background: '#ff5733' }} /> Active Fire
        </span>
        <span>
          <i style={{ background: '#733829' }} /> Burned Scar
        </span>
        <span>
          <i style={{ background: '#44d6c6' }} /> Contained Break
        </span>
      </div>
    </div>
  );
}

const STRATEGY_LABELS: Record<string, string> = {
  A: 'A · No Intervention',
  B: 'B · Nearest Greedy',
  C: 'C · Optimised Fixed',
  D: 'D · Optimised Adaptive',
};

export default function AnalyticsView() {
  const { evaluation, environment, apiStatus, prediction, pipelineReport } = useMission();
  const validation = prediction.validation ?? pipelineReport.modelValidation;
  const [benchmark, setBenchmark] = useState<CompareBenchmarkResponse | null>(null);
  const [benchLoading, setBenchLoading] = useState(false);
  const [benchError, setBenchError] = useState<string | null>(null);

  const chartData = evaluation.timeline.map((p) => ({
    time: `T+${p.elapsedMinutes}m`,
    baselineHa: p.baselineBurnedHa,
    optimizedHa: p.optimizedBurnedHa,
    baselineContained: p.baselineContainedPct,
    optimizedContained: p.optimizedContainedPct,
    baselineActive: p.baselineActiveCells,
    optimizedActive: p.optimizedActiveCells,
  }));

  const handleExportReport = async () => {
    const base = getApiBaseUrl();
    let payload: unknown = {
      exportedAt: new Date().toISOString(),
      environment,
      preprocessing: pipelineReport.preprocessing,
      modelValidation: validation,
      evaluation,
    };

    if (base !== undefined && apiStatus === 'live') {
      try {
        const res = await fetch(`${base}/api/v1/evaluations/latest/export`);
        if (res.ok) {
          payload = await res.json();
        }
      } catch {
        // Fallback to currently loaded state payload if download stream fails
      }
    }

    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'fireguard-evaluation-report.json';
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleRunBenchmark = async () => {
    setBenchLoading(true);
    setBenchError(null);
    try {
      const data = await api.compareBenchmark();
      setBenchmark(data);
    } catch (err) {
      setBenchError(err instanceof Error ? err.message : 'Benchmark execution failed');
    } finally {
      setBenchLoading(false);
    }
  };

  return (
    <main className="content-page">
      <div className="analytics-top-row">
        <div>
          <div className="eyebrow">
            <span className="eyebrow-mark" /> EVALUATION <span className="slash">/</span> DUAL REALITY
          </div>
          <h1>
            Impact & performance comparison
            <span className="heading-period">.</span>
          </h1>
          <p className="lead">
            Quantitative comparison under identical initial conditions ({environment.temperatureC}°C,{' '}
            {environment.humidityPct}% RH, {environment.windKph} km/h {environment.windDirection}, ignition{' '}
            {String(environment.ignitionRow).padStart(2, '0')}-{String(environment.ignitionCol).padStart(2, '0')}
            {environment.dynamicWeather ? ', dynamic wind shift ON' : ''}).
          </p>
        </div>
        <div className="analytics-actions">
          <button
            type="button"
            className="bench-btn"
            onClick={() => void handleRunBenchmark()}
            disabled={benchLoading}
          >
            <Play size={13} /> {benchLoading ? 'RUNNING A–D...' : 'RUN A/B/C/D BENCHMARK'}
          </button>
          <button type="button" className="export-btn" onClick={() => void handleExportReport()}>
            <Download size={14} /> EXPORT REPORT (.JSON)
          </button>
        </div>
      </div>

      {benchError && <p className="disclaimer">{benchError}</p>}

      <div className="kpi-strip">
        <div className="kpi-card">
          <span>BASELINE BURNED</span>
          <strong>
            {evaluation.baselineBurnedHa} <small>HA</small>
          </strong>
          <em>Nearest / unadaptive spread</em>
        </div>
        <div className="kpi-card">
          <span>OPTIMISED BURNED</span>
          <strong>
            {evaluation.optimizedBurnedHa} <small>HA</small>
          </strong>
          <em>Multi-agent containment</em>
        </div>
        <div className="kpi-card accent">
          <span>AREA SAVED</span>
          <strong>
            {evaluation.areaSavedHa} <small>HA ({evaluation.reductionPct}%)</small>
          </strong>
          <em>Spread reduction vs baseline</em>
        </div>
        <div className="kpi-card">
          <span>CONTAINMENT TIME</span>
          <strong>
            {evaluation.containmentMinutes} <small>MIN</small>
          </strong>
          <em>
            Baseline:{' '}
            {evaluation.baselineContainmentMinutes != null
              ? `${evaluation.baselineContainmentMinutes} min`
              : 'uncontained'}
          </em>
        </div>
        <div className="kpi-card">
          <span>FLEET TRAVEL & EFFICIENCY</span>
          <strong>
            {evaluation.totalTravelKm} <small>KM</small>
          </strong>
          <em>
            {evaluation.efficiencyHaPerKm ?? 0} ha saved/km · {evaluation.resourceUsePct}% used
          </em>
        </div>
      </div>

      {benchmark && (
        <section className="chart-card chart-full">
          <div className="chart-head">
            <h3>PAIRED MULTI-SEED BENCHMARK (A/B/C/D)</h3>
            <span>PROVENANCE: {benchmark.provenance.toUpperCase()}</span>
          </div>
          <div className="metrics-table" style={{ marginTop: 0 }}>
            <div>
              <span>Scenario / Strategy</span>
              <b>Burned Area (ha)</b>
              <b>Resources / Uncontained</b>
            </div>
            {benchmark.aggregates.map((agg) => (
              <div key={`${agg.scenario}-${agg.strategy}`}>
                <span>
                  {agg.scenario} · {STRATEGY_LABELS[agg.strategy] ?? agg.strategy}
                </span>
                <b>{agg.metrics.burned_area_ha?.mean?.toFixed(1) ?? '—'} ha</b>
                <b>
                  {agg.metrics.resource_consumption?.mean?.toFixed(2) ?? '—'} units ·{' '}
                  {agg.uncontained} uncontained
                </b>
              </div>
            ))}
          </div>
        </section>
      )}

      <div className="comparison-grid">
        <div className="comparison">
          <div className="comparison-head">
            <span>BASELINE FINAL FOOTPRINT (64×64)</span>
            <span>NO ADAPTATION</span>
          </div>
          <FootprintCanvas
            stateGrid={evaluation.baselineFinalStateGrid}
            label="Baseline 64x64 burn footprint"
          />
          <strong>
            {evaluation.baselineBurnedHa}
            <small> HA BURNED</small>
          </strong>
        </div>

        <div className="comparison">
          <div className="comparison-head">
            <span>OPTIMISED FINAL FOOTPRINT (64×64)</span>
            <span>{apiStatus === 'live' ? 'FASTAPI LIVE' : 'DEMO FIXTURE'}</span>
          </div>
          <FootprintCanvas
            stateGrid={evaluation.optimizedFinalStateGrid}
            label="Optimised 64x64 burn footprint"
          />
          <strong>
            {evaluation.optimizedBurnedHa}
            <small> HA BURNED</small>
          </strong>
        </div>
      </div>

      <div className="charts-grid">
        <section className="chart-card">
          <div className="chart-head">
            <h3>BURNED AREA PROGRESSION (HECTARES)</h3>
            <span>10-MIN INTERVALS</span>
          </div>
          <div className="chart-box">
            <ResponsiveContainer width="100%" height={240}>
              <AreaChart data={chartData}>
                <CartesianGrid stroke="rgba(182,203,194,0.1)" strokeDasharray="3 3" />
                <XAxis dataKey="time" stroke="#85948a" fontSize={10} />
                <YAxis stroke="#85948a" fontSize={10} />
                <Tooltip
                  contentStyle={{
                    background: '#0d1316',
                    border: '1px solid rgba(182,203,194,0.2)',
                    fontSize: '11px',
                  }}
                />
                <Legend wrapperStyle={{ fontSize: '11px' }} />
                <Area
                  type="monotone"
                  dataKey="baselineHa"
                  name="Baseline (ha)"
                  stroke="#f2784c"
                  fill="rgba(242,120,76,0.22)"
                />
                <Area
                  type="monotone"
                  dataKey="optimizedHa"
                  name="Optimised (ha)"
                  stroke="#65d4a6"
                  fill="rgba(101,212,166,0.22)"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </section>

        <section className="chart-card">
          <div className="chart-head">
            <h3>CONTAINMENT % & ACTIVE FIRE CELLS</h3>
            <span>PER TIMESTEP</span>
          </div>
          <div className="chart-box">
            <ResponsiveContainer width="100%" height={240}>
              <LineChart data={chartData}>
                <CartesianGrid stroke="rgba(182,203,194,0.1)" strokeDasharray="3 3" />
                <XAxis dataKey="time" stroke="#85948a" fontSize={10} />
                <YAxis stroke="#85948a" fontSize={10} />
                <Tooltip
                  contentStyle={{
                    background: '#0d1316',
                    border: '1px solid rgba(182,203,194,0.2)',
                    fontSize: '11px',
                  }}
                />
                <Legend wrapperStyle={{ fontSize: '11px' }} />
                <Line
                  type="monotone"
                  dataKey="optimizedContained"
                  name="Optimised Containment %"
                  stroke="#44d6c6"
                  strokeWidth={2}
                />
                <Line
                  type="monotone"
                  dataKey="baselineActive"
                  name="Baseline Active Cells"
                  stroke="#f2784c"
                  strokeDasharray="4 4"
                />
                <Line
                  type="monotone"
                  dataKey="optimizedActive"
                  name="Optimised Active Cells"
                  stroke="#a4d49c"
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>

      <section className="chart-card chart-full">
        <div className="chart-head">
          <h3>UNIT RESOURCE CONSUMPTION & TRAVEL DISTANCE</h3>
          <span>MULTI-AGENT COORDINATION</span>
        </div>
        <div className="chart-box">
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={evaluation.unitMetrics}>
              <CartesianGrid stroke="rgba(182,203,194,0.1)" strokeDasharray="3 3" />
              <XAxis dataKey="id" stroke="#85948a" fontSize={10} />
              <YAxis stroke="#85948a" fontSize={10} />
              <Tooltip
                contentStyle={{
                  background: '#0d1316',
                  border: '1px solid rgba(182,203,194,0.2)',
                  fontSize: '11px',
                }}
              />
              <Legend wrapperStyle={{ fontSize: '11px' }} />
              <Bar dataKey="travelKm" name="Travel Distance (km)" fill="#7ab8e8" />
              <Bar dataKey="capacityUsedPct" name="Capacity Used (%)" fill="#f2784c" />
              <Bar dataKey="cellsContained" name="Cells Contained" fill="#65d4a6" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>

      <div className="charts-grid">
        <section className="chart-card">
          <div className="chart-head">
            <h3>PREDICTIVE RISK MODEL VALIDATION</h3>
            <span>{validation.validationSamples} HELD-OUT SAMPLES</span>
          </div>
          <div className="val-grid">
            <div>
              <span>ROC-AUC</span>
              <strong>{validation.rocAuc.toFixed(4)}</strong>
            </div>
            <div>
              <span>PR-AUC</span>
              <strong>{validation.prAuc.toFixed(4)}</strong>
            </div>
            <div>
              <span>F1-SCORE</span>
              <strong>{validation.f1Score.toFixed(4)}</strong>
            </div>
            <div>
              <span>ACCURACY</span>
              <strong>{(validation.accuracy * 100).toFixed(1)}%</strong>
            </div>
            <div>
              <span>PRECISION / RECALL</span>
              <strong>
                {(validation.precision * 100).toFixed(1)}% / {(validation.recall * 100).toFixed(1)}%
              </strong>
            </div>
            <div>
              <span>BRIER SCORE (CALIBRATION)</span>
              <strong>{validation.brierScore.toFixed(4)}</strong>
            </div>
          </div>
          <div className="confusion-strip">
            <span>TP {validation.confusionMatrix.tp}</span>
            <span>FP {validation.confusionMatrix.fp}</span>
            <span>TN {validation.confusionMatrix.tn}</span>
            <span>FN {validation.confusionMatrix.fn}</span>
          </div>
        </section>

        <section className="chart-card">
          <div className="chart-head">
            <h3>MODEL FEATURE IMPORTANCE (%)</h3>
            <span>STANDARDIZED WEIGHTS</span>
          </div>
          <div className="chart-box">
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={validation.featureImportances} layout="vertical" margin={{ left: 32 }}>
                <CartesianGrid stroke="rgba(182,203,194,0.1)" strokeDasharray="3 3" />
                <XAxis type="number" stroke="#85948a" fontSize={10} />
                <YAxis type="category" dataKey="feature" stroke="#aeb9b1" fontSize={9} width={125} />
                <Tooltip
                  contentStyle={{
                    background: '#0d1316',
                    border: '1px solid rgba(182,203,194,0.2)',
                    fontSize: '11px',
                  }}
                />
                <Bar dataKey="importancePct" name="Importance (%)" fill="#e89b68" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>

      <div className="metrics-table">
        <div>
          <span>Burned area</span>
          <b>{evaluation.baselineBurnedHa} ha (baseline)</b>
          <b>{evaluation.optimizedBurnedHa} ha (optimised)</b>
        </div>
        <div>
          <span>Containment time</span>
          <b>
            {evaluation.baselineContainmentMinutes != null
              ? `${evaluation.baselineContainmentMinutes} min`
              : 'Uncontained'}
          </b>
          <b>{evaluation.containmentMinutes} min</b>
        </div>
        <div>
          <span>Resource consumption & travel</span>
          <b>0% / 0 km</b>
          <b>
            {evaluation.resourceUsePct}% / {evaluation.totalTravelKm} km
          </b>
        </div>
        <div>
          <span>Simulation resolution</span>
          <b>64 × 64 (100m/cell)</b>
          <b>{evaluation.timeline.length} frames (10m step)</b>
        </div>
      </div>
    </main>
  );
}
