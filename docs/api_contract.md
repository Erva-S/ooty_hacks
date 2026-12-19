> Updated runtime: see [runtime delivery](runtime_delivery.md) and [executable API guidance](runtime.md). Phase 0/1 implementation-status claims below are historical; current executable schemas are available at /docs.

# Proposed API contract ? NOT IMPLEMENTED

Version draft-0.1. For teammate planning only. FastAPI/OpenAPI and executable schemas arrive in Phase 8; no current endpoint or server command is available.

## Shared conventions

JSON, /api namespace, one simulation session per backend process initially. Fixed grid shape [64][64], indexed [row][col], zero-based. cell_size_m=100 and step_seconds=600 are immutable and not request overrides. Revision and timestep accompany responses so the frontend can reject stale data. Spatial orientation/CRS will be supplied in grid metadata once real georeferencing exists.

Fire state encoding: 0 unburned, 1 burning, 2 burned, 3 suppressed, 4 non-burnable. Float matrices must be finite; unavailable prediction/metrics use null with a reason, never fabricated zeroes. Weather uses temperature_c, relative_humidity_pct, wind_speed_m_s and wind_from_degrees (meteorological, clockwise from north). Moisture representation awaits actual data. Agent/resource units must be explicitly included, not assumed.

Common errors: 422 invalid request, 409 invalid lifecycle transition or revision conflict, 503 missing required dataset/model. Planned error body: {"error":{"code":"DATA_UNAVAILABLE","message":"Core data is not loaded","details":{}}}. Serialize state mutations to avoid concurrent step/reset races.

| Endpoint | Request / response intent |
|---|---|
| GET /health | Service status, version, data/model readiness separately |
| GET /api/config | Fixed geometry, supported strategies, resource limits, provenance |
| GET /api/grid | Revision, timestep, metadata, state/fuel/intensity/suppression/burn-history matrices |
| GET /api/risk | Revision, forecast origin/horizon, kind (trained_probability / physics_forecast / heuristic_score), model version, provenance, 64 x 64 values or unavailable reason |
| GET /api/agents | Units: ID, position, speed, capacity, capability, remaining resources, cooldown, target, path, FSM state, travel/consumption totals |
| GET /api/metrics | Burned hectares/km^2, containment/censoring, intensity, resources, travel, prediction scores with provenance, timings |
| GET /api/adaptation/events?after_id=0&limit=100 | Ordered bounded event page and next cursor |
| POST /api/simulation/start | seed, strategy, adaptation_enabled, ignition coordinates, dataset_id; initialise fresh idle session |
| POST /api/simulation/step | steps (1-100), expected_revision; advance explicitly while running |
| POST /api/simulation/pause | expected_revision; running -> paused |
| POST /api/simulation/resume | expected_revision; paused -> running |
| POST /api/simulation/reset | expected_revision; recreate initial snapshot and seed, return idle |
| POST /api/weather | expected_revision and weather fields; apply at next boundary, log change |
| POST /api/resources | expected_revision and bounded per-unit availability/resource updates; log budget changes |
| POST /api/adaptation/config | expected_revision, enabled, horizon_steps, reassignment_threshold; validate limits |
| POST /api/compare | seeds, scenario names, horizon_steps, shared resource configuration; isolated A-D results |
| WS /ws/simulation | Server snapshot/event stream; same revision/timestep as REST |

Start does not imply an automatic simulation clock. The frontend explicitly requests steps; pause prevents stepping. Reset clears metrics and events. Start on a running session returns 409. Weather/resource changes are atomic at boundaries. Comparison never mutates the interactive session; benchmark budgets cannot be changed mid-comparison except predeclared identical stress events.

## Example request bodies

POST /api/simulation/start:
{"seed":2026,"strategy":"optimized","adaptation_enabled":true,"dataset_id":"core-aligned-v1","ignitions":[{"row":32,"col":32}]}

POST /api/simulation/step:
{"steps":1,"expected_revision":0}

POST /api/weather:
{"expected_revision":1,"temperature_c":30,"relative_humidity_pct":35,"wind_speed_m_s":6,"wind_from_degrees":270}

POST /api/compare:
{"seeds":[1,2,3],"scenarios":["wind_reversal"],"horizon_steps":60,"strategies":["none","nearest","optimized_fixed","optimized_adaptive"]}

Identifiers and weather values above are illustrative; no such dataset currently exists.

## Planned response shapes

Snapshot envelope: {"type":"snapshot","revision":1,"timestep":1,"simulation_time_s":600,"provenance":"real","grid":{},"risk":{},"agents":[],"weather":{},"metrics":{}}. Empty objects here denote documented payload slots, not valid runtime grid payloads.

Adaptation event fields: event_id, timestep, trigger, previous_environment, updated_environment, affected_predictions, previous_assignments, new_assignments, rationale, measured_outcome (nullable until observed), outcome_provenance. Trigger examples: wind_reversal, route_unsafe, depleted_resource, unit_failure.

Comparison result fields: configuration, source fingerprints, seeds, individual runs, aggregate mean/std, paired baseline differences, censored containment counts, elapsed time, warnings. Percent improvement is null with a reason when the baseline denominator is zero.

WebSocket sends coherent full snapshots and adaptation events with monotonically increasing revision/event IDs. Bounded queues discard stale snapshots rather than block computation; reconnect uses REST snapshot plus event cursor. Configure development CORS origins explicitly with the teammate in Phase 8. No frontend changes are part of this project scope.
