# Fireline API Integration Guide

This document reflects the **live, executable FastAPI + WebSocket backend** implemented in `backend/main.py` (version `0.2`).
Interactive OpenAPI documentation is available at `http://127.0.0.1:8000/docs` while the server is running.

> **Important**: Run with **one Uvicorn worker** (`--workers 1`, the default). The server holds a single in-memory simulation session. State is not persisted across restarts.

## Base URL & CORS

- Default base URL: `http://127.0.0.1:8000`
- WebSocket URL: `ws://127.0.0.1:8000/ws/simulation`
- Default allowed CORS origins: `http://localhost:3000,http://localhost:5173` (override via `FIRELINE_CORS_ORIGINS`).

## Core Conventions

- **Grid**: Fixed `64 × 64` matrix indexed `[row][col]`, zero-based (`0..63`).
- **Spatial resolution**: `100` metres per cell.
- **Timestep**: `600` seconds (10 minutes) per step.
- **Fire cell states** (`grid.states[r][c]`):
  - `0`: `unburned`
  - `1`: `burning`
  - `2`: `burned`
  - `3`: `suppressed`
  - `4`: `nonburnable`
- **Weather units**: `temperature_c` (°C), `relative_humidity_pct` (`0..100`), `wind_speed_m_s` (m/s), `wind_from_degrees` (`0 <= x < 360`, meteorological clockwise from north).
- **Optimistic concurrency**: Most mutation endpoints accept an optional `expected_revision` (integer). Passing a stale revision returns `409 Conflict` (`{"detail": "Revision conflict"}`).

## Lifecycle State Machine

```
idle --(POST /api/simulation/start)--> running
idle --(POST /api/stress/scenarios/{id}/load)--> running
running --(POST /api/simulation/step)--> running (or completed when scenario horizon reached)
running --(POST /api/simulation/pause)--> paused
paused --(POST /api/simulation/resume)--> running
any --(POST /api/simulation/reset)--> idle
```

Calling `start` or `load` while `running` returns `409`. Calling `step` while not `running` returns `409`.

## Endpoints

### Read Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Service status, active data origin (`synthetic` / `observed`), `trained_model_ready` (`false` until official labels are trained). |
| `GET` | `/api/config` | Fixed geometry (`64`, `64`, `100`, `600`), strategies (`["none","nearest","optimized"]`), input provenance. |
| `GET` | `/api/grid` | `revision`, `timestep`, `states`, `intensity`, `fuel`, `elevation_m`, `moisture`, `suppression`, `traversable`. |
| `GET` | `/api/risk` | `revision`, `timestep`, `kind` (`physics_informed_score`), `provenance`, `input_provenance`, `values` (`64×64` floats in `[0,1]`). |
| `GET` | `/api/agents` | `revision`, list of agent objects (`id`, `position`, `speed_m_s`, `capacity`, `resources`, `capability`, `cooldown_steps`, `cooldown`, `target`, `path`, `status`, `travel_m`, `consumed`, `failed`). |
| `GET` | `/api/metrics` | `revision`, `burned_area_ha`, `burned_area_km2`, `containment_time_s`, `contained`, `active_burning_cells`, `region_counts`, `peak_fire_intensity`, `resource_consumption`, `travel_distance_m`, `reassignments`, `adaptation_response_latency_steps`, `execution_time_s`, `simulated_prediction_brier`, `provenance`. |
| `GET` | `/api/adaptation/events?after_id=-1&limit=100` | Ordered adaptation events (`1 <= limit <= 1000`) with `next_cursor`. |
| `GET` | `/api/explanations/risk/{row}/{col}` | Numerical factor breakdown for a cell's one-step and forecast risk scores. |
| `GET` | `/api/explanations/decisions` | Current planner config, per-agent utility assignments, routes/reasons, last 20 adaptation events, operational diagnostics. |
| `GET` | `/api/ml/status` | ML model availability, `fallback_active`, `prediction_source`, `model_id`/`version`, `confidence_summary`, status of all 4 predictive tasks (`ignition_probability`, `propagation_risk`, `regional_vulnerability`, `fire_front_forecast`), `available_algorithms`, and registered models count. |
| `GET` | `/api/stress/scenarios` | Validated offline stress-scenario catalog. |
| `GET` | `/api/stress/scenarios/{scenario_id}` | Full configuration for one stress scenario. |
| `GET` | `/api/stress/benchmarks` | List of persisted local benchmark IDs. |
| `GET` | `/api/stress/benchmarks/{benchmark_id}` | Full persisted A–D benchmark JSON for one run. |

### Mutation & Execution Endpoints

#### `POST /api/simulation/start`
```json
{
  "seed": 2026,
  "strategy": "optimized",
  "adaptation_enabled": true,
  "units": 3,
  "budget": 10.0,
  "ignitions": [{"row": 32, "col": 32}],
  "physics": {
    "base_rate_m_s": 0.06,
    "fuel_consumption_per_s": 0.00015,
    "suppression_decay": 0.85,
    "horizon": 3
  }
}
```
Returns `Snapshot`.

#### `POST /api/simulation/step`
```json
{"steps": 1, "expected_revision": 1}
```
Returns `Snapshot` (`1 <= steps <= 100`).

#### `POST /api/simulation/pause` / `resume` / `reset`
```json
{"expected_revision": 2}
```
(`expected_revision` is optional.) Returns `Snapshot`.

#### `POST /api/weather`
```json
{
  "expected_revision": 2,
  "temperature_c": 35,
  "relative_humidity_pct": 18,
  "wind_speed_m_s": 12,
  "wind_from_degrees": 90
}
```
Returns `Snapshot` with updated forecast risk.

#### `POST /api/resources`
```json
{
  "expected_revision": 2,
  "agent_id": 0,
  "resources": 5.0,
  "failed": false,
  "speed_m_s": 1.0,
  "capability": 0.9,
  "cooldown_steps": 1
}
```
Setting `failed: true` or `resources: 0` immediately updates `agent.status = "unavailable"` and clears `agent.target` and `agent.path`. Returns `Snapshot`.

#### `POST /api/adaptation/config`
```json
{
  "expected_revision": 2,
  "enabled": true,
  "horizon_steps": 3,
  "reassignment_threshold": 0.2
}
```
Returns `Snapshot`.

#### `POST /api/compare`
Runs isolated paired A/B/C/D comparisons without mutating the interactive session.
```json
{
  "seeds": [1, 2],
  "scenarios": ["steady", "wind_reversal"],
  "horizon_steps": 20
}
```

#### `POST /api/stress/scenarios/{scenario_id}/load`
```json
{"strategy": "D", "expected_revision": 3}
```
Loads and starts a validated stress scenario (`A`=none, `B`=nearest, `C`=optimized fixed, `D`=optimized adaptive). Returns `Snapshot`.

#### `POST /api/stress/benchmarks`
```json
{"scenario_ids": ["local-wind_reversal"]}
```
Executes isolated A–D evaluation across selected scenarios, persists results under `FIRELINE_BENCHMARK_DIR`, and returns the report with `local_benchmark_id` (`platform_job_id` is `null`).

## WebSocket Stream

Connect to `ws://127.0.0.1:8000/ws/simulation`.

- Immediately upon connect, the server sends the latest `Snapshot` wrapped with `"type": "snapshot"`.
- Every mutation (`start`, `step`, `pause`, `resume`, `reset`, `weather`, `resources`, `adaptation/config`, `load`) pushes a new snapshot message.
- Each client uses a bounded queue (`maxsize=1`); if the frontend falls behind, stale snapshots are dropped in favour of the latest state so computation never blocks.
- On reconnect, the frontend immediately receives the current snapshot and can fetch missed adaptation events via `GET /api/adaptation/events?after_id=<last_seen_id>`.

Example envelope:
```json
{
  "type": "snapshot",
  "revision": 2,
  "timestep": 1,
  "simulation_time_s": 600,
  "status": "running",
  "provenance": "synthetic_development",
  "input_metadata": { "source_id": "synthetic-grid-v1", "origin": "synthetic", "cell_size_m": 100, "shape": [64, 64] },
  "grid": { "states": [[...]], "intensity": [[...]], "fuel": [[...]], "elevation_m": [[...]], "moisture": [[...]], "suppression": [[...]], "traversable": [[...]] },
  "risk": { "kind": "physics_informed_score", "provenance": "physics_simulation", "values": [[...]] },
  "weather": { "temperature_c": 30.0, "relative_humidity_pct": 35.0, "wind_speed_m_s": 4.0, "wind_from_degrees": 270.0 },
  "agents": [
    { "id": 0, "position": [30, 29], "speed_m_s": 1.0, "capacity": 10.0, "resources": 10.0, "capability": 0.9, "cooldown_steps": 1, "cooldown": 0, "target": [32, 32], "path": [[31, 29]], "status": "moving", "travel_m": 100.0, "consumed": 0.0, "failed": false }
  ],
  "metrics": {
    "burned_area_ha": 1,
    "burned_area_km2": 0.01,
    "containment_time_s": null,
    "contained": false,
    "active_burning_cells": 1,
    "region_counts": { "unburned": 4095, "burning": 1, "burned": 0, "suppressed": 0, "nonburnable": 0 },
    "peak_fire_intensity": 0.72,
    "resource_consumption": 0.0,
    "travel_distance_m": 100.0,
    "reassignments": 0,
    "adaptation_response_latency_steps": null,
    "execution_time_s": 0.012,
    "simulated_prediction_brier": 0.0,
    "provenance": "synthetic_development"
  }
}
```

## Error Responses

FastAPI returns JSON errors with `{"detail": "..."}`:

- `404 Not Found`: Unknown `agent_id`, `scenario_id`, or `benchmark_id`.
- `409 Conflict`: Revision mismatch, invalid lifecycle transition (`start` while running, `step` while not running, `pause` while not running, `resume` while not paused), or stepping beyond a scenario horizon.
- `422 Unprocessable Entity`: Invalid payload schema, out-of-range coordinates/weather/resources, `resources > agent.capacity`, duplicate `scenario_ids`, or invalid query limits.
- `503 Service Unavailable`: Configured stress catalog file is missing or invalid.

## Frontend Teammate Integration Checklist

1. Start the backend locally: `python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000`
2. Ensure your frontend origin is listed in `FIRELINE_CORS_ORIGINS` (defaults: `http://localhost:3000`, `http://localhost:5173`).
3. Render the `64×64` grid from `grid.states` and overlay `risk.values` (note: display it as **physics-informed risk forecast**, not trained ML probability).
4. Use `metrics.region_counts` for live counters (`unburned`, `burning`, `burned`, `suppressed`, `nonburnable`).
5. Render each agent at `agent.position` and its planned route along `agent.path`; show `agent.status`, `agent.resources / agent.capacity`, and `agent.cooldown`.
6. Track `revision` from every response/WebSocket message and pass `expected_revision` on control buttons (`step`, `pause`, `resume`, `reset`, `weather`, `resources`).
7. On WebSocket disconnect, reconnect to `ws://127.0.0.1:8000/ws/simulation` and sync missed adaptation events with `GET /api/adaptation/events?after_id=<last_id>`.
8. Do not fabricate metrics or hide `provenance: "synthetic_development"` labels in the UI.
