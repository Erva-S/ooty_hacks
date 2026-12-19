# Adaption Invent stress-test integration (implemented local workflow)

## Current status

The simulation, agents, constrained allocation, adaptive controller and API are executable on canonical synthetic inputs. Initial regression: 54 passed. Final regression: 64 passed in 5.03s. Live Uvicorn smoke, including the new scenario and benchmark endpoints, passed. An installed Starlette/HTTPX TestClient deprecation warning remains.

Independent gaps fixed here: inaccessible terrain is represented by a separate traversability mask (it does not stop fire); agents avoid blocked cells and become unavailable if overrun; full front positions trigger change detection; generated-scenario schedules run identically in CLI and interactive API; benchmark invariant violations and execution failures are retained. Allocation remains an order-dependent constrained greedy heuristic, and its quality remains a known limitation.

## Actual platform evidence and proposed pilot

Actual mcp__adaption list_datasets returned an empty list. search_docs returned current Invent capabilities. generate_dataset with estimate=true, rows=50 returned estimated_credits=5 and available_credits=1250. IDs/status were null. No generation, upload, training or credit-consuming operation was launched.

Non-sensitive evidence is in artifacts/adaption/pilot50/evidence.json. It contains the exact request/estimate, connection result, documentation references and explicitly null dataset/job IDs. Exports remain absent until an approved operation completes; artifacts/adaption/exports/README.md explains this. Local fixture benchmarks are labelled separately under local_validation and local_benchmarks.

Proposed operation: generate_dataset, instruction_dataset, 50 rows, science/environmental_science, no translation/localization. Request roughly four scenarios per each of twelve categories plus two combined cases. Actual count and coverage must be inspected; prompting does not guarantee category quotas or valid JSON. Approval requested for the quoted 5-credit pilot; re-estimate if configuration or price changes.

## Supported output, not assumed arbitrary tables

Invent produces instruction prompt/completion examples, with documented export columns enhanced_prompt and enhanced_completion. JSON is requested INSIDE the completion. There is no dedicated strict JSON Schema parameter in the exposed generate_dataset tool. The parser therefore treats completions as untrusted text and rejects invalid data.

Downloads support CSV, JSON, JSONL and a tar.gz archive containing Parquet. This local parser supports CSV, JSON and JSONL, preferring enhanced_completion and accepting legacy completion or an explicit --completion-column. Parquet archives are not directly supported. No archive extraction is performed.

The documented minimum is one row; 50 is below the published Free tier maximum of 5000. Estimate calls do not themselves validate plan launch caps. Documentation differs on whether final row count can exceed the request, so always inspect actual row_count; do not promise exactly 50.

Sources inspected through MCP:
https://docs.adaptionlabs.ai/adaptive-data/invent-a-dataset/
https://docs.adaptionlabs.ai/api/resources/datasets/methods/invent/

## Structured completion and validation

Fields: scenario_id, name, category, origin=adaption_invent_synthetic, seed, ignitions, horizon_steps, units, budget_per_unit, measurement_units, weather, weather_events, failures, environment, agent_settings, expected_invariants.

Categories: wind_reversal, extreme_wind, humidity_drop, dense_vegetation, dry_fuel, multiple_ignitions, limited_resources, unit_failure, resource_depletion, inaccessible_terrain, rapid_expansion, combined.

Units explicitly declare metres, seconds, degC, m/s, percent relative humidity and fraction moisture/fuel. Coordinates are integer 0..63; timestep is integer and events must occur before horizon (1..100 steps). Environmental bounds are conservative simulation envelopes, not a claim of geographic realism. Fuel/moisture are [0,1], vegetation factor [0,5], wind [0,60] m/s; the pilot asks narrower temperature/wind limits. No expected performance values are accepted.

Validation checks strict types, finite numbers, units, bounds, duplicate ignitions, forbidden agent-start overlap, unique time-ordered weather events, existing agent IDs, duplicate failures and blocked cells. IDs/names/configuration duplicates are rejected; configuration fingerprints canonicalize cell order and ignore seed to detect renamed repeats. Missing category coverage is reported.

All rows receive acceptance/rejection accounting and row-indexed reasons. Default behavior refuses execution of any invalid batch. --allow-partial explicitly allows execution of accepted rows while retaining rejection records. JSON is parsed, never executed. A schema is exported from Pydantic. Numerical admissibility is not scientific validation.

## Offline execution and evidence

Each accepted scenario creates fresh A/B/C/D sessions with identical arrays, weather/failure schedules, ignition locations, resources and indexed seed/time/cell randomness. Initial fingerprints are recorded to verify equality. C disables adaptive replanning only; physical changes and safety checks remain active.

Metrics include unique burned hectares/km2, containment (null if uncontained), peak intensity, resource use, travel, execution time, paired absolute/percentage changes versus B, and counted constraint violations. Scheduled weather/failure response latency is measured from event timestep to logged adaptive decision; absent responses remain null and are counted. Zero baseline denominators yield null improvements. Uncontained runs, constraint failures and exceptions are explicitly reported.

Constraint checks run each step: finite grid, nonnegative fuel, resource bounds, travel limit, unique targets, safe traversal and no suppression during cooldown/failure. Expected invariants contain only rule names, never generated numerical results.

After approved generation: record returned IDs/configuration; poll status; download original JSONL under artifacts/adaption/exports; preserve bytes/checksum; validate to a separate output directory; inspect actual accepted/rejected/category counts; then run A-D offline. No official competition dataset is involved or uploaded. Generated scenarios never become observed wildfire labels.

## Commands

python -m pytest backend/tests -q
python -m backend.evaluation.smoke
python -m backend.evaluation.generated_scenarios --input backend/data/fixtures/stress_catalog.json --output artifacts/adaption/local_validation --run
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

For future downloaded output:
python -m backend.evaluation.generated_scenarios --input artifacts/adaption/exports/pilot50.jsonl --output artifacts/adaption/pilot50/validation
Add --run only after inspecting validation; --allow-partial explicitly permits accepted subsets.

Outputs: validation.json, accepted.json, rejected.json, scenario.schema.json; execution adds results.json/results.csv with individual runs and aggregate mean/sample SD. All reports are synthetic-labelled and fingerprinted.

## Frontend API additions (existing routes preserved)

GET /api/stress/scenarios: validated scenario catalog.
GET /api/stress/scenarios/{scenario_id}: complete selected configuration.
POST /api/stress/scenarios/{scenario_id}/load with {"strategy":"D"}: load and start scenario after pause/reset; optional expected_revision. Existing step/WebSocket routes execute its schedule. Horizon overrun returns 409; reset restores scenario inputs and schedules.
POST /api/stress/benchmarks with {"scenario_ids":["local-wind_reversal"]}: isolated A-D evaluation, returns results and local_benchmark_id.
GET /api/stress/benchmarks: persisted local benchmark IDs.
GET /api/stress/benchmarks/{local_benchmark_id}: persisted results.

Local benchmark IDs are local UUIDs, never Adaption job IDs; platform_job_id is null. Single-worker/in-memory interactive-session constraints remain. One benchmark request executes at a time. For expensive runs clients must allow an adequate HTTP timeout; there is no background-job API.

FIRELINE_SCENARIO_FILE selects an accepted local JSON/JSONL/CSV catalog; default is the twelve locally authored cases. FIRELINE_BENCHMARK_DIR selects persisted benchmark storage (default artifacts/adaption/local_benchmarks). No frontend code changes were made. Frontend clients only need to consume these added endpoints.

## Actual local results, not Invent outputs

12 locally authored scenarios, all twelve categories, 48 A-D runs; 12 accepted, 0 rejected. No execution failures or detected constraint violations.
Mean burned hectares across this deliberately heterogeneous catalog:
A 256.75; B 46.4167; C 210.9167; D 209.5.
Uncontained runs: A 12/12; B 4/12; C 9/12; D 9/12.

The current optimized heuristic is substantially worse than nearest-target allocation here. This is retained as a real negative result, not hidden or interpreted as improvement. One seed per case means these pooled summaries are diagnostic, not a controlled statistical efficacy claim. The existing multi-seed benchmark remains available separately.

## Changed files and remaining work

New: evaluation/stress.py, evaluation/catalog.py, tests/test_stress_workflow.py, data/fixtures/make_stress_catalog.py and stress_catalog.json; artifacts/adaption evidence/reports.
Modified: evaluation/scenario_schema.py, generated_scenarios.py, smoke.py; simulation/inputs.py and engine.py; agents/units.py; runtime.py; main.py; api/schemas.py; documentation.

No manual changes are needed for local fixtures. Only Invent generation approval is pending for this pilot. Official-data preprocessing, real features, supervised training, scientific calibration and actual Adaption processing results remain unavailable. Algorithm-quality improvement, richer agent movement and production service hardening remain further engineering work; this is a functional experimental backend, not final scientific validation.
