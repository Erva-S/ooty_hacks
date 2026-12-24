import React, { Suspense, lazy, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import {
  ArrowUpRight,
  ChevronDown,
  ChevronUp,
  Clock3,
  Crosshair,
  Droplets,
  Expand,
  Flame,
  Layers3,
  LocateFixed,
  Map as MapIcon,
  Pause,
  Play,
  RotateCcw,
  SkipBack,
  SkipForward,
  SlidersHorizontal,
  Thermometer,
  Wind,
} from 'lucide-react';
const GridMap = lazy(() => import('./GridMap'));
const Terrain = lazy(() => import('./Terrain'));
const FireScrollStory = lazy(() => import('./FireScrollStory'));
import { useMission, type LayerState } from '../store/mission';
import type { ScenarioId, ViewMode, WindDirection } from '../types';

const LAYER_OPTIONS: [keyof LayerState, string][] = [
  ['satellite', 'Satellite ortho (offline)'],
  ['elevation', 'DEM elevation & relief'],
  ['risk', 'AI risk heatmap'],
  ['vegetation', 'Vegetation density'],
  ['moisture', 'Fuel moisture'],
  ['grid', '100m spatial grid (64×64)'],
  ['units', 'Fleet markers & paths'],
];

const WIND_DIRS: WindDirection[] = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'];

function degToWindDir(deg?: number): WindDirection {
  if (deg === undefined || !Number.isFinite(deg)) return 'NW';
  const idx = Math.round((((deg % 360) + 360) % 360) / 45) % 8;
  return WIND_DIRS[idx];
}

export default function Dashboard({ variant = 'dashboard' }: { variant?: string }) {
  const title =
    variant === 'simulation'
      ? 'Simulation lab'
      : variant === 'intelligence'
        ? 'Intelligence atlas'
        : variant === 'resources'
          ? 'Virtual resource command'
          : 'Mission command centre';

  const {
    frame,
    playing,
    speed,
    scenario,
    viewMode,
    pickIgnitionMode,
    selectedCellDetail,
    layers,
    environment,
    baselineFrames,
    optimizedFrames,
    prediction,
    simRunning,
    mlStatus,
    stressScenarios,
    setFrame,
    togglePlay,
    setPlaying,
    setSpeed,
    setScenario,
    setViewMode,
    setPickIgnitionMode,
    selectCell,
    toggleLayer,
    runSimulation,
  } = useMission();

  const [left, setLeft] = useState(true);
  const [right, setRight] = useState(true);
  const [logs, setLogs] = useState(true);
  const [showSimForm, setShowSimForm] = useState(variant === 'simulation');

  const [tempInput, setTempInput] = useState(environment.temperatureC);
  const [humInput, setHumInput] = useState(environment.humidityPct);
  const [windInput, setWindInput] = useState(environment.windKph);
  const [windDirInput, setWindDirInput] = useState<WindDirection>(environment.windDirection);
  const [ignRowInput, setIgnRowInput] = useState(environment.ignitionRow);
  const [ignColInput, setIgnColInput] = useState(environment.ignitionCol);
  const [dynamicWeatherInput, setDynamicWeatherInput] = useState(Boolean(environment.dynamicWeather));
  const [selectedPreset, setSelectedPreset] = useState('');

  useEffect(() => {
    setTempInput(environment.temperatureC);
    setHumInput(environment.humidityPct);
    setWindInput(environment.windKph);
    setWindDirInput(environment.windDirection);
    setIgnRowInput(environment.ignitionRow);
    setIgnColInput(environment.ignitionCol);
    setDynamicWeatherInput(Boolean(environment.dynamicWeather));
  }, [environment]);

  useEffect(() => {
    if (variant === 'simulation') setShowSimForm(true);
  }, [variant]);

  const activeFrames = scenario === 'baseline' ? baselineFrames : optimizedFrames;
  const maxIdx = Math.max(0, activeFrames.length - 1);
  const currentFrame = activeFrames[Math.min(frame, maxIdx)];

  useEffect(() => {
    if (!playing) return;
    const t = window.setInterval(() => {
      setFrame(frame >= maxIdx ? 0 : frame + 1);
    }, Math.max(250, 1100 / speed));
    return () => clearInterval(t);
  }, [playing, frame, maxIdx, speed, setFrame]);

  const handleIgnitionPick = (row: number, col: number) => {
    const clampedR = Math.max(2, Math.min(61, row));
    const clampedC = Math.max(2, Math.min(61, col));
    setIgnRowInput(clampedR);
    setIgnColInput(clampedC);
    setPickIgnitionMode(false);
    selectCell({ row: clampedR, col: clampedC });
  };

  const handleRunSimulation = (e: React.FormEvent) => {
    e.preventDefault();
    void runSimulation({
      temperatureC: Number(tempInput),
      humidityPct: Number(humInput),
      windKph: Number(windInput),
      windDirection: windDirInput,
      ignitionRow: Number(ignRowInput),
      ignitionCol: Number(ignColInput),
      steps: activeFrames.length || 13,
      dynamicWeather: dynamicWeatherInput,
    });
  };

  const handleApplyPreset = (scenarioId: string) => {
    setSelectedPreset(scenarioId);
    const match = stressScenarios.find((s) => s.scenario_id === scenarioId);
    if (!match) return;
    const t = match.temperature_c ?? 34;
    const h = match.relative_humidity_pct ?? 22;
    const wKph = match.wind_speed_m_s !== undefined ? Math.round(match.wind_speed_m_s * 3.6) : 26;
    const wDir = degToWindDir(match.wind_from_degrees);
    const ir = match.ignitions?.[0]?.[0] ?? 31;
    const ic = match.ignitions?.[0]?.[1] ?? 36;
    const clampedR = Math.max(2, Math.min(61, ir));
    const clampedC = Math.max(2, Math.min(61, ic));
    setTempInput(t);
    setHumInput(h);
    setWindInput(wKph);
    setWindDirInput(wDir);
    setIgnRowInput(clampedR);
    setIgnColInput(clampedC);
    setDynamicWeatherInput(match.category === 'wind_reversal' || match.category === 'combined');
    void runSimulation({
      temperatureC: t,
      humidityPct: h,
      windKph: wKph,
      windDirection: wDir,
      ignitionRow: clampedR,
      ignitionCol: clampedC,
      steps: activeFrames.length || 13,
      dynamicWeather: match.category === 'wind_reversal' || match.category === 'combined',
    });
  };

  const elapsed = currentFrame?.elapsedMinutes ?? 0;

  return (
    <main className="workspace">
      <div className="workspace-heading">
        <div>
          <div className="eyebrow">
            <span className="eyebrow-mark" /> AUTONOMOUS WILDFIRE INTELLIGENCE
          </div>
          <h1>
            {title}
            <span className="heading-period">.</span>
          </h1>
          <p>
            {environment.sectorName} <span className="separator">/</span>{' '}
            <span className="mono">64 × 64 GRID · 100M/CELL · 10 MIN STEP</span>
          </p>
        </div>

        <div className="heading-actions">
          <div className="segmented-control" role="group" aria-label="Simulation scenario">
            {(['optimized', 'baseline'] as ScenarioId[]).map((id) => (
              <button
                key={id}
                type="button"
                className={scenario === id ? 'active' : ''}
                onClick={() => setScenario(id)}
              >
                {id === 'optimized' ? 'OPTIMISED AI' : 'BASELINE'}
              </button>
            ))}
          </div>

          <div className="segmented-control" role="group" aria-label="Viewport mode">
            {([
              ['2d', '2D GIS'],
              ['3d', '3D TWIN'],
              ['split', 'SPLIT'],
            ] as [ViewMode, string][]).map(([mode, label]) => (
              <button
                key={mode}
                type="button"
                className={viewMode === mode ? 'active' : ''}
                onClick={() => setViewMode(mode)}
              >
                {label}
              </button>
            ))}
          </div>

          <button
            type="button"
            className={`icon-button ${showSimForm ? 'active' : ''}`}
            aria-label="Toggle simulation parameters"
            title="Simulation controls"
            onClick={() => setShowSimForm((v) => !v)}
          >
            <SlidersHorizontal size={15} />
          </button>

          <button
            type="button"
            className="icon-button"
            aria-label="Reset simulation"
            onClick={() => {
              setPlaying(false);
              setFrame(0);
              selectCell({ row: environment.ignitionRow, col: environment.ignitionCol });
            }}
          >
            <RotateCcw size={15} />
          </button>
        </div>
      </div>

      {showSimForm && (
        <form className="sim-params-bar" onSubmit={handleRunSimulation}>
          <label>
            TEMP °C
            <input
              type="number"
              step="0.1"
              min="5"
              max="55"
              value={tempInput}
              onChange={(e) => setTempInput(Number(e.target.value))}
            />
          </label>
          <label>
            HUMIDITY %
            <input
              type="number"
              step="1"
              min="5"
              max="95"
              value={humInput}
              onChange={(e) => setHumInput(Number(e.target.value))}
            />
          </label>
          <label>
            WIND KM/H
            <input
              type="number"
              step="1"
              min="0"
              max="120"
              value={windInput}
              onChange={(e) => setWindInput(Number(e.target.value))}
            />
          </label>
          <label>
            WIND DIR
            <select
              value={windDirInput}
              onChange={(e) => setWindDirInput(e.target.value as WindDirection)}
            >
              {WIND_DIRS.map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </select>
          </label>
          <label>
            IGNITION ROW
            <input
              type="number"
              min="2"
              max="61"
              value={ignRowInput}
              onChange={(e) => setIgnRowInput(Number(e.target.value))}
            />
          </label>
          <label>
            IGNITION COL
            <input
              type="number"
              min="2"
              max="61"
              value={ignColInput}
              onChange={(e) => setIgnColInput(Number(e.target.value))}
            />
          </label>
          <label className="checkbox-label">
            WIND SHIFT
            <input
              type="checkbox"
              checked={dynamicWeatherInput}
              onChange={(e) => setDynamicWeatherInput(e.target.checked)}
            />
          </label>
          {stressScenarios.length > 0 && (
            <label className="preset-select-label">
              PRESET SCENARIO
              <select
                aria-label="Preset scenario"
                value={selectedPreset}
                onChange={(e) => handleApplyPreset(e.target.value)}
              >
                <option value="">Custom parameters</option>
                {stressScenarios.map((s) => (
                  <option key={s.scenario_id} value={s.scenario_id}>
                    {s.name ?? s.scenario_id}
                  </option>
                ))}
              </select>
            </label>
          )}
          <button
            type="button"
            className={`pick-ignition-btn ${pickIgnitionMode ? 'active' : ''}`}
            onClick={() => setPickIgnitionMode(!pickIgnitionMode)}
          >
            <Crosshair size={13} />
            {pickIgnitionMode ? 'CLICK GRID CELL...' : 'PICK ON MAP'}
          </button>
          <button type="submit" className="run-sim-btn" disabled={simRunning}>
            <Flame size={13} />
            {simRunning ? 'COMPUTING...' : 'RUN SIMULATION'}
          </button>
        </form>
      )}

      <section className={`command-view ${viewMode === 'split' ? 'split-view' : ''}`}>
        <div className="command-map-stage">
          <Suspense fallback={<div className="terrain" />}>
            {viewMode === '2d' && <GridMap onSelectIgnition={handleIgnitionPick} />}
            {viewMode === '3d' && <Terrain onSelectIgnition={handleIgnitionPick} />}
            {viewMode === 'split' && (
              <div className="split-panes">
                <div className="split-pane">
                  <GridMap onSelectIgnition={handleIgnitionPick} />
                </div>
                <div className="split-pane">
                  <Terrain onSelectIgnition={handleIgnitionPick} />
                </div>
              </div>
            )}
          </Suspense>

          <div className="view-label">
            <MapIcon size={12} /> {viewMode === '3d' ? '3D DIGITAL TWIN' : 'GIS 64×64 GRID'}{' '}
            <span>/</span> {scenario === 'baseline' ? 'BASELINE' : 'OPTIMISED'}
          </div>

          <button
            type="button"
            className="map-control map-control-top"
            onClick={() => {
              const next = !(left && right);
              setLeft(next);
              setRight(next);
            }}
            aria-label="Toggle panels"
          >
            <Expand size={15} />
          </button>

          <div className="float-panel top-metrics">
            <span>
              <i /> {playing ? 'PLAYING' : 'SIMULATION READY'}
            </span>
            <b>
              {String(Math.floor(elapsed / 60)).padStart(2, '0')}
              <small>H</small>:{String(elapsed % 60).padStart(2, '0')}
              <small>M</small>
            </b>
            <em>{currentFrame?.activeBurningCells ?? 0} ACTIVE CELLS</em>
          </div>

          <button
            type="button"
            className="map-control map-control-bottom"
            aria-label="Toggle inspection panel"
            onClick={() => setRight((v) => !v)}
          >
            <LocateFixed size={15} />
          </button>
        </div>

        <AnimatePresence>
          {left && (
            <motion.aside
              initial={{ opacity: 0, x: -14 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: -14 }}
              className="float-panel panel-left"
            >
              <div className="panel-title">
                <span>FIELD CONDITIONS</span>
                <Wind size={14} />
              </div>
              <div className="condition-grid">
                <div>
                  <Thermometer />
                  <strong>{environment.temperatureC}°</strong>
                  <small>TEMP °C</small>
                </div>
                <div>
                  <Droplets />
                  <strong>{environment.humidityPct}%</strong>
                  <small>HUMIDITY</small>
                </div>
                <div>
                  <Wind />
                  <strong>{environment.windKph}</strong>
                  <small>WIND {environment.windDirection}</small>
                </div>
              </div>
              <div className="hairline" />
              <div className="panel-title">
                <span>GIS & RISK LAYERS</span>
                <Layers3 size={13} />
              </div>
              <div className="layer-list">
                {LAYER_OPTIONS.map(([id, name], i) => (
                  <button
                    key={id}
                    type="button"
                    className="layer-row"
                    onClick={() => toggleLayer(id)}
                  >
                    <span className={`layer-index ${layers[id] ? 'on' : ''}`}>0{i + 1}</span>
                    <span>{name}</span>
                    <span className={`toggle ${layers[id] ? 'checked' : ''}`}>
                      <i />
                    </span>
                  </button>
                ))}
              </div>
            </motion.aside>
          )}
        </AnimatePresence>

        <AnimatePresence>
          {right && (
            <motion.aside
              initial={{ opacity: 0, x: 14 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: 14 }}
              className="float-panel panel-right"
            >
              <div className="panel-title">
                <span>CELL INSPECTION</span>
                <LocateFixed size={14} />
              </div>
              <div className="cell-coordinate">
                {selectedCellDetail
                  ? `GRID ${selectedCellDetail.id} · ${selectedCellDetail.state}`
                  : 'SELECT A GRID CELL'}
              </div>
              {selectedCellDetail && (
                <div className="cell-meta-sub">
                  {selectedCellDetail.lat.toFixed(4)}°N, {Math.abs(selectedCellDetail.lon).toFixed(4)}°W ·{' '}
                  {selectedCellDetail.elevationM}m · {selectedCellDetail.slopeDeg}°
                </div>
              )}
              <div className="risk-readout">
                <div>
                  <span>RISK INDEX</span>
                  <strong>
                    {selectedCellDetail ? selectedCellDetail.risk : '—'}
                    <small>/100</small>
                  </strong>
                </div>
                <div className="risk-gauge">
                  <i style={{ width: `${selectedCellDetail?.risk ?? 0}%` }} />
                </div>
                <span className="risk-status">
                  {selectedCellDetail
                    ? `${selectedCellDetail.fuel.toUpperCase()} · MOIST ${selectedCellDetail.moisturePct}%`
                    : 'AWAITING SELECTION'}
                </span>
              </div>

              <div className="hairline" />
              <div className="panel-title">
                <span>RESPONSE FLEET</span>
                <span className="tiny-count">0{currentFrame?.resources.length ?? 0} UNITS</span>
              </div>
              <div className="fleet-scroll">
                {(currentFrame?.resources ?? []).map((r) => (
                  <button
                    type="button"
                    className="unit-row unit-button"
                    key={r.id}
                    onClick={() => selectCell({ row: r.row, col: r.col })}
                  >
                    <span className="unit-mark">{r.type[0]}</span>
                    <span>
                      <b>{r.id}</b>
                      <small>
                        ({r.row},{r.col}) · {r.capacityPct}% · {r.distanceKm} km
                      </small>
                    </span>
                    <em className={`status-${r.status.toLowerCase()}`}>{r.status}</em>
                  </button>
                ))}
              </div>

              {(variant === 'intelligence' || variant === 'dashboard') &&
                prediction.vulnerableZones.length > 0 && (
                  <>
                    <div className="hairline" />
                    <div className="panel-title">
                      <span>TOP RISK ZONES</span>
                      <span className="tiny-count">MAX {prediction.maxRisk}</span>
                    </div>
                    {(prediction.validation || mlStatus) && (
                      <div className="val-mini-strip">
                        <span>{mlStatus ? mlStatus.prediction_source.toUpperCase() : 'MODEL'}</span>
                        {prediction.validation && (
                          <>
                            <span>AUC {prediction.validation.rocAuc.toFixed(2)}</span>
                            <span>F1 {prediction.validation.f1Score.toFixed(2)}</span>
                          </>
                        )}
                      </div>
                    )}
                    <div className="zones-mini">
                      {prediction.vulnerableZones.slice(0, 3).map((z) => (
                        <button
                          type="button"
                          key={z.id}
                          className="zone-chip"
                          onClick={() => selectCell({ row: z.row, col: z.col })}
                        >
                          <b>{z.id}</b>
                          <span>{z.risk}/100</span>
                        </button>
                      ))}
                    </div>
                  </>
                )}

              <Link className="panel-link" to="/analytics">
                COMPARE BASELINE VS OPTIMISED <ArrowUpRight size={12} />
              </Link>
            </motion.aside>
          )}
        </AnimatePresence>
      </section>

      <section className="timeline">
        <div className="timeline-header">
          <div className="timeline-title">
            <Clock3 size={14} />
            <span>SIMULATION TIMELINE</span>
            <b>
              FRAME {String(frame + 1).padStart(2, '0')} / {String(activeFrames.length).padStart(2, '0')}
            </b>
          </div>
          <div className="timeline-readouts">
            <span>
              BURNED AREA <b>{currentFrame?.burnedHectares ?? 0} <small>HA</small></b>
            </span>
            <span>
              CONTAINED CELLS <b>{currentFrame?.containedCells ?? 0}</b>
            </span>
            <span>
              CONTAINMENT <b>{currentFrame?.containedPct ?? 0}<small>%</small></b>
            </span>
          </div>
        </div>

        <input
          aria-label="Simulation time step"
          className="scrubber"
          type="range"
          min="0"
          max={maxIdx}
          value={frame}
          onChange={(e) => {
            setPlaying(false);
            setFrame(Number(e.target.value));
          }}
          style={{ '--progress': `${maxIdx > 0 ? (frame / maxIdx) * 100 : 0}%` } as React.CSSProperties}
        />

        <div className="time-labels">
          {activeFrames.map((f) => (
            <span key={f.index}>
              T+{String(Math.floor(f.elapsedMinutes / 60)).padStart(2, '0')}:
              {String(f.elapsedMinutes % 60).padStart(2, '0')}
            </span>
          ))}
        </div>

        <div className="timeline-controls">
          <div>
            <button
              type="button"
              aria-label="Reset"
              onClick={() => {
                setPlaying(false);
                setFrame(0);
              }}
            >
              <RotateCcw size={14} />
            </button>
            <button
              type="button"
              aria-label="Step back"
              onClick={() => {
                setPlaying(false);
                setFrame(Math.max(0, frame - 1));
              }}
            >
              <SkipBack size={14} />
            </button>
            <button
              type="button"
              className="play-button"
              aria-label={playing ? 'Pause' : 'Play'}
              onClick={togglePlay}
            >
              {playing ? <Pause size={14} /> : <Play size={14} fill="currentColor" />}
            </button>
            <button
              type="button"
              aria-label="Step forward"
              onClick={() => {
                setPlaying(false);
                setFrame(Math.min(maxIdx, frame + 1));
              }}
            >
              <SkipForward size={14} />
            </button>
            <button type="button" className="log-toggle" onClick={() => setLogs((v) => !v)}>
              {logs ? <ChevronDown size={14} /> : <ChevronUp size={14} />} EVENT LOG{' '}
              <span>{String(currentFrame?.events.length ?? 0).padStart(2, '0')}</span>
            </button>
          </div>

          <label>
            SPEED{' '}
            <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))}>
              <option value="0.5">0.5×</option>
              <option value="1">1×</option>
              <option value="2">2×</option>
              <option value="4">4×</option>
            </select>
          </label>
          <span className="interval-label">
            INTERVAL <b>10 MINUTES</b>
          </span>
        </div>

        {logs && currentFrame && (
          <div className="event-log">
            {currentFrame.events.slice(-4).map((ev, idx) => (
              <span key={`${ev.elapsedMinutes}-${idx}`}>
                <i /> T+{String(Math.floor(ev.elapsedMinutes / 60)).padStart(2, '0')}:
                {String(ev.elapsedMinutes % 60).padStart(2, '0')} <b>{ev.message}</b>
              </span>
            ))}
          </div>
        )}
      </section>
      {variant === 'dashboard' && (
        <Suspense fallback={null}>
          <FireScrollStory />
        </Suspense>
      )}
    </main>
  );
}
