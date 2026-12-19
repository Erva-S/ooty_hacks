# Runtime delivery

This supersedes historical Phase 0/1 status documents. Implementation is on erva; no commit/push was performed. No frontend was modified. PS1_1.pdf appeared during final inspection and both pages were read. It confirms the fixed geometry/timestep, offline core, limited resources, mandatory core data, predictive AI and baseline comparisons. Actual core-data use and trained predictive-model validation remain unmet.

## Delivered

- NumPy 64x64 eight-neighbour synchronous CA, 100m/600s constants, states, fuel/intensity/history, terrain/wind/weather/moisture/vegetation/suppression modifiers, indexed random replay and isolated forecasts.
- Terrain-aware four-direction A*, finite budgets, safe adjacent suppression, cooldown/failure states, travel and resource accounting.
- Nearest baseline and constrained greedy risk allocation with unique assignments, infeasibility handling, preventive targets and incumbent preference.
- Adaptive replanning with structured environment/operational events; disabled mode retains the same physical changes and safety checks.
- A-D benchmark runner across eleven reproducible stress scenarios and multiple seeds; JSON/CSV outputs and aggregate statistics.
- All proposed HTTP/WebSocket route paths; manual lifecycle, revision conflicts, serialized commands, configurable CORS, weather/resources/physics and planning parameters.
- Offline feature/prediction/model-loading interfaces, label eligibility guards, lineage export checks and a strict schema for future invented scenarios.
- Read-only Adaption Invent estimate: 100 synthetic scenario proposals cost an estimated 10 credits. No remote data or training job was created.

## Files

New executable modules:
backend/simulation/engine.py; backend/agents/units.py; backend/runtime.py;
backend/evaluation/benchmark.py, scenario_schema.py, smoke.py;
backend/api/schemas.py; backend/main.py;
backend/models/predict.py, train.py, validate.py;
backend/preprocessing/lineage.py; package initializers;
backend/tests/test_engine.py and test_api.py.

Updated dependency requirements and README. Added docs/runtime.md and this report, plus actual docs/adaption_invent_estimate.json. Existing documentation receives symbol corrections and supersession notices. Existing preprocessing implementation/tests and fixture data are preserved.

## Verification

Final regression after the scoring correction: 44 tests passed in 2.27s. The suite includes previous 26 cases plus physics, forecast isolation, direction/moisture/fuel effects, exhaustion/suppression, pathfinding/movement/resources/cooldown/failure, adaptation triggers, duplicate assignments, lineage, fairness, offline execution and HTTP/WebSocket lifecycle.

One dependency warning: installed Starlette deprecates HTTPX TestClient support. Tests pass; no dependency migration was attempted.

Live Uvicorn HTTP smoke passed. Actual generated outputs:
- reports/api/health.json
- reports/api/snapshot.json
- reports/api/openapi.json
- reports/benchmark/results.json and results.csv (132 runs: 11 scenarios x 3 seeds x 4 strategies).

Commands:
python -m pytest backend/tests -q
python -m backend.evaluation.smoke
python -m backend.evaluation.benchmark --steps 20 --seeds 1 2 3 --scenarios steady wind_reversal wind_increase drying unit_failure depletion multiple_ignitions high_moisture_low_fuel rapid_expansion unsafe_routes insufficient_resources
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

## Actual synthetic results

Across all 33 scenario/seed combinations, mean unique burned hectares:
A none: 5.5455; B nearest: 1.2121; C optimized fixed: 1.6364; D optimized adaptive: 1.2121.
Mean resource use: A 0; B 1.2121; C 1.0909; D 1.2424.
This pooled summary is descriptive, not an uncertainty estimate across independent real-world events. Per-scenario means/sample standard deviations are in the JSON.

Rapid-expansion scenario: A burned 44.0 +/- 51.8845 hectares (sample SD across 3 seeds); B/C/D each 1.0 +/- 0 hectares. Several other scenarios barely spread under the synthetic defaults. These experiments do not establish real-world prediction accuracy or general optimizer superiority.

D matches B on aggregate area but uses slightly more resource. C sacrifices containment effectiveness while using less resource. Reported actual outcomes must not be replaced with guarantees.

## API and frontend

All master-prompt route paths are active. See docs/runtime.md and live /docs for request schemas and response details. Start, step and connect WebSocket; the frontend only renders backend state. CORS defaults cover localhost ports 3000 and 5173. Use a single backend worker. Expected revision supports stale-command rejection. GET events defaults after_id=-1 so event zero is included. The API uses FastAPI detail errors, superseding the original draft custom envelope.

## Remaining limitations and estimate

Approximately 60% of the full backend scope is implemented as a synthetic-development system (engineering estimate, not measured coverage). Real-data cleaning/integration/features, supervised numerical training/calibration, actual Adaption processing and scientific validation remain incomplete. Training/validation entry points deliberately raise clear errors; they are not a completed training pipeline.

The optimizer is constrained greedy rather than globally optimal Hungarian; candidate caps and agent ordering can affect performance. Agents traverse whole edges each step; speeds too low to cover one edge can stall. No refill/depot model or online learning is claimed. Runtime state is in-memory and single-session. Prediction scores are physics-informed, not calibrated ML probabilities. Numerical coefficients remain uncalibrated. Current stress defaults do not demonstrate a universal benefit from adaptation.

Manual inputs required: mandatory source datasets/dictionaries, units/CRS/time semantics, observed labels and permission for any chosen external upload. No configuration edit is required for local startup.

## Adaption approval proposal

Approve at most 10 credits for generate_dataset with rows=100, estimate=false and the exact scenario-only specification recorded in adaption_invent_estimate.json. This would create supplementary stress-case proposals without uploading competition data. Validate each output through SyntheticScenario, reject malformed/out-of-bounds cases, then run accepted configurations locally and report numerical outcomes. Generated cases remain synthetic and cannot supply historical wildfire labels. Approval has not been given and no launch occurred.
