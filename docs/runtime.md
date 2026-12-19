# Executable runtime 0.2

## Equations and assumptions

Each cell is 100 m square (1 hectare), with a synchronous 600 s step and eight-neighbour fire interactions. Spread hazard from source i to target j is:
lambda_ij = base_rate_m_s / distance_m * source_intensity * exp(clip(0.12 * wind_speed_m_s * alignment + 3 * elevation_gradient, -4, 4)).
Axial distance is 100 m and diagonal distance is sqrt(2)*100 m. Wind is meteorological FROM degrees clockwise from north; rows increase southward.

Sum hazards and multiply by exp(clip(0.015*(temperature_c-20),-2,2)), humidity dryness (1-RH/100), vegetation factor, remaining fuel fraction, squared moisture dryness and (1-suppression). Ignition score is 1-exp(-600*hazard). Rate has units 1/s; modifiers are dimensionless (empirical coefficients carry corresponding inverse units).

Fuel consumption is a configured fraction per second. Intensity is a dimensionless fuel/moisture/suppression proxy, not kW/m. Suppression decays each timestep. All coefficients are illustrative and uncalibrated. The model is physics-informed, not a validated operational wildfire solver.

Random inputs are indexed by seed, timestep and cell. Forecasts operate on deep copies, including physics/weather; the returned multi-step score is an aggregation along one sampled forecast trajectory, not a trained or calibrated probability. Non-burnable cells never ignite; suppressed cells may reignite when suppression decays.

## Agents and allocation

Four-direction A* avoids burning cells. Travel cost per edge is 100 m plus absolute elevation change in metres, so terrain limits movement. A step budgets speed*600; complete edges only (very slow units can stall if no edge fits). API paths give future cell endpoints. Suppression acts from an adjacent safe cell, consumes at most one resource unit, and obeys capacity and cooldown. There is no refill depot model; depleted units become unavailable. Failure removes availability.

The nearest strategy greedily assigns the shortest feasible approach route. Optimized assignment greedily maximizes intensity/risk/local-threat benefit discounted by travel and remaining resources. Candidates are capped at 24, including at most 12 forecast targets; this bounds repeated A* work. Assignments are unique and infeasible routes are excluded. This is a deterministic constrained heuristic, not a globally optimal Hungarian solution. Agent ordering can affect outcomes.

Adaptive mode replans each step with a configurable incumbent-target preference (default 20%). Events record weather/reversal, front, moisture, depletion, failure, unsafe-route and assignment changes. Non-adaptive optimized mode fixes initial targets; both modes retain safety/resource checks and experience identical physical weather changes. No online model training is implemented.

## Frontend integration

Start backend on port 8000, then:
1. GET /health and /api/config.
2. POST /api/simulation/start with {"seed":2026,"strategy":"optimized","adaptation_enabled":true,"units":3,"budget":10,"ignitions":[{"row":32,"col":32}]}.
3. Connect ws://127.0.0.1:8000/ws/simulation. Receive initial and subsequent full snapshots.
4. POST /api/simulation/step with {"steps":1,"expected_revision":<latest revision>}.
5. Render grid.states/intensity/fuel and risk.values as [row][col] matrices; render agents and events from backend responses.
6. Pause/resume/reset with JSON {} or expected_revision. Start returns 409 while running. Reset recreates initial configuration and returns idle.

All planned route paths are implemented. GET grid/risk/agents/metrics include revision. Events use after_id (default -1) and bounded limit. Snapshots are coherent; mutations are serialized with an asyncio lock. expected_revision rejects stale requests with 409. Manual stepping only; no automatic clock. WebSocket queues retain only the latest pending snapshot; reconnect obtains a fresh snapshot, and events can be paged separately.

Weather POST accepts temperature_c, relative_humidity_pct, wind_speed_m_s, wind_from_degrees; omitted fields use schema defaults. Resource POST accepts agent_id and optional resources, failed, speed_m_s, capability, cooldown_steps. Values exceeding capacity are rejected. Adaptation POST accepts enabled, horizon_steps and reassignment_threshold. Physics rate/consumption/decay/horizon are configurable in start.physics.

POST /api/compare takes seeds, scenarios, horizon_steps; it uses isolated sessions and cannot mutate the interactive simulation. Comparative resource efficiency is avoided hectares per consumed unit relative to scenario A; negative values are retained. The live-session metrics cannot estimate counterfactual area avoided.

Errors follow FastAPI's detail response, not the earlier proposed error envelope. Current executable schemas are authoritative at /openapi.json. Set FIRELINE_CORS_ORIGINS to a comma-separated allowlist (defaults localhost:3000 and localhost:5173). API has no authentication and is intended for local development. Use one worker, no multi-process shared state.

## Evaluation limits

A/B/C/D share seeds, initial cells, budgets, schedules and horizons. A has the same unit inventory but never executes interventions. Containment is no active burning cells, censored if not achieved by horizon; scheduled future ignition must be accounted for by the scenario runner. Burned area counts ever-ignited cells, including subsequently suppressed cells.

Synthetic benchmark outputs contain individual runs, mean/sample standard deviation, censoring counts and paired improvements. Prediction Brier is scored against simulated next-step outcomes, not real observations. Event response latency is zero simulated steps because replanning happens at the observation boundary; wall-clock runtime is separately measured.

Real-data preprocessing, trained numerical wildfire models and scientific calibration remain blocked. Model interfaces and eligibility guards are implemented; source-specific training/validation deliberately fail until those requirements are available. Joblib loading is explicitly trusted-only and requires an observed-label/schema manifest; no joblib model is bundled.
