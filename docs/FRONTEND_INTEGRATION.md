# FIRELINE Backend — Complete Frontend Integration Guide

> **For frontend teammate**: All backend APIs are live on `http://127.0.0.1:8000` (single Uvicorn worker).
> Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`.
> WebSocket stream: `ws://127.0.0.1:8000/ws/simulation`.
> Default CORS origins: `http://localhost:3000`, `http://127.0.0.1:3000`, `http://localhost:5173`, `http://127.0.0.1:5173` (override via `FIRELINE_CORS_ORIGINS`).

## 1. Backend Startup Command (Windows PowerShell)

```powershell
cd E:\OneDrive\Desktop\ooty_hacks
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

## 2. Core Conventions

- **Grid**: `64 × 64` spatial grid, `100 m` cell resolution, `600 s` (10-minute) simulation timestep.
- **Coordinates**: zero-based `[row][col]` with `0 <= row, col <= 63`.
- **State Encoding**:
  - Core `/api/*` & `/ws/simulation`: `0=unburned`, `1=burning`, `2=burned`, `3=suppressed`, `4=nonburnable`.
  - Frontend adapter `/api/v1/*` (auto-mapped): `0=UNBURNED`, `1=BURNING`, `2=CONTAINED`, `3=BURNED`.
- **Weather units**: `temperature_c` (°C), `relative_humidity_pct` (`0..100`), `wind_speed_m_s` (m/s), `wind_from_degrees` (`0 <= x < 360`).
- **Errors**: FastAPI JSON `{"detail": "..."}` (`404`, `409` revision/lifecycle conflict, `422` validation, `503` missing data/report).

## 3. Original Mission Endpoints (`/api/v1/*` — already wired to FireGuard UI)

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/health` | Service status, `gridSize=64`, `cellResolutionM=100`, `intervalMinutes=10` |
| `GET` | `/api/v1/environment` | Current weather, ignition cell, sector bounds |
| `GET` | `/api/v1/datasets` | Live inventory (synthetic grid, UCI #547, UCI #162, local model registry) |
| `GET` | `/api/v1/gis/grid` | Flat 4096-element `elevation`, `slope`, `moisture`, `vegetation`, `fuelLabels` |
| `GET` | `/api/v1/gis/cell/{row}/{col}?scenario=&frame=` | Single-cell inspection |
| `GET` | `/api/v1/resources?scenario=&frame=` | Firefighting unit states & positions |
| `GET` | `/api/v1/simulations/{baseline\|optimized}/frames` | Full 10-min timeline frames |
| `GET` | `/api/v1/predictions/{scenario}` | Risk grid, summary stats, top vulnerable zones |
| `GET` | `/api/v1/evaluations/{scenario}` | Baseline vs Optimized metrics, timeline, unit metrics |
| `POST` | `/api/v1/simulations/run` | Execute paired Baseline (`nearest`) vs Optimized (`adaptive` + frozen ML/OOD) run |

## 4. Full Interactive Simulation, ML & Benchmark Endpoints (`/api/*`)

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Service health & active data origin |
| `GET` | `/api/config` | Geometry, strategies, provenance |
| `GET` | `/api/grid` | Full `64×64` matrices (`states`, `intensity`, `fuel`, `elevation_m`, `moisture`, `suppression`, `traversable`) |
| `GET` | `/api/risk` | `64×64` forecast risk scores + source metadata |
| `GET` | `/api/agents` | All agents (position, path, target, resources, cooldown, status) |
| `GET` | `/api/metrics` | Burned area, containment, `region_counts`, travel, resource use, runtime |
| `GET` | `/api/adaptation/events?after_id=-1&limit=100` | Paginated adaptive replanning events |
| `GET` | `/api/explanations/risk/{row}/{col}` | Factor breakdown for one cell's risk score |
| `GET` | `/api/explanations/decisions` | Assignment utilities, routes, reasons, diagnostics |
| `GET` | `/api/ml/status` | Trained model availability, `fallback_active`, validation metrics, feature importance, 4 task statuses |
| `POST` | `/api/simulation/start` | Initialize & start session |
| `POST` | `/api/simulation/step` | Advance `1..100` steps (`expected_revision` supported) |
| `POST` | `/api/simulation/pause` / `resume` / `reset` | Lifecycle controls |
| `POST` | `/api/weather` | Update live weather & recompute forecast |
| `POST` | `/api/resources` | Update agent resources/failure/speed/cooldown |
| `POST` | `/api/adaptation/config` | Toggle adaptation, horizon, hysteresis |
| `POST` | `/api/compare` | Isolated paired A/B/C/D benchmark |
| `GET` | `/api/stress/scenarios` / `{scenario_id}` | Validated 12-scenario stress catalog |
| `POST` | `/api/stress/scenarios/{scenario_id}/load` | Load & start stress scenario |
| `POST` | `/api/stress/benchmarks` | Run isolated A–D stress benchmark |
| `GET` | `/api/stress/benchmarks` / `{benchmark_id}` | Retrieve persisted local benchmarks |
| `WS` | `/ws/simulation` | Real-time JSON snapshot stream (`{"type": "snapshot", ...}`) |

## 5. Bonus Mission Endpoints — THE BLACKOUT (`/api/blackout/*`)

All BLACKOUT forecasts enforce **strict causality** (`available_step <= cutoff_step`) on the official `PS1_THE_BLACKOUT_Wind_Shift_Datasets.zip` dataset.

| Method | Path | Response |
|---|---|---|
| `GET` | `/api/blackout/status` | High-level summary, `cal01_loco_roc_auc`, `pr_auc`, `brier`, `f1`, blind forecast row count (`40,960`) |
| `GET` | `/api/blackout/audit` | Complete data-quality audit (dedupes, unit conversions, `-999` fuel sentinels, invalid wind directions, packet artifacts) |
| `GET` | `/api/blackout/calibration` | Full Leave-One-Checkpoint-Out CV metrics on `CAL01` across all 4 targets & per-source reliability |
| `GET` | `/api/blackout/scenarios` | `CAL01`, `BLIND01`, `BLIND02` metadata, checkpoints (`18, 30, 42, 54, 66`), and `U1..U6` resources |
| `GET` | `/api/blackout/checkpoint/{scenario_id}/{cutoff_step}` | `64×64` matrices: `p_burning_now`, `p_affected_now`, `p_new_30m`, `p_new_60m`, `uncertainty`, causal `wind_estimate`, `sensor_conflicts_detected`, and `dispatch_plan` |
| `GET` | `/api/blackout/dispatch/{scenario_id}/{cutoff_step}` | Focused uncertainty-aware containment dispatch plan for `U1..U6` (target cell, ETA, capacity, cooldown, priority score) |

### Frontend Hook Suggestion for Bonus Mission
1. Fetch `GET /api/blackout/scenarios` to populate scenario selector (`CAL01`, `BLIND01`, `BLIND02`) and checkpoint slider (`18, 30, 42, 54, 66`).
2. On selection, call `GET /api/blackout/checkpoint/{scenario_id}/{cutoff_step}` and render the chosen `64×64` probability heatmap (`p_burning_now`, `p_affected_now`, `p_new_30m`, `p_new_60m`, or `uncertainty`).
3. Overlay `dispatch_plan` targets for `U1..U6` and display `wind_estimate`, `sensor_conflicts_detected`, and `cal01_loco_roc_auc` from `/api/blackout/status`.
