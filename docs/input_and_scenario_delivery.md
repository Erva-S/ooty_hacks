# Modular input and scenario delivery

Engine now requires validated GridInput arrays and performs no file loading. SyntheticFixtureLoader owns fixture CSV mappings; ArrayLoader and the GridLoader protocol allow future official adapters without changing simulation logic. Arrays are shape/range/finite-checked and copied. Session resets preserve initial data and provenance.

SnapshotFeatures separates feature extraction from source schemas. Session accepts an injectable estimator and validates 64x64 finite scores. Physics forecasting remains the default; no historical labels or trained-model metrics were invented.

The scenario validator accepts structured JSON/JSONL with name, origin, seed, ignitions, horizon_steps, units, budget_per_unit, weather, weather_events and failures. It rejects invalid bounds, non-finite values, duplicate ignitions, invalid schedules and nonexistent agents. A bad row prevents the whole batch from executing. Inputs remain unchanged. Validation does not establish scientific realism.

Commands from the repository root:

```powershell
python -m pytest backend/tests -q
python -m backend.evaluation.smoke
python -m backend.evaluation.generated_scenarios --input backend/data/fixtures/stress_scenarios.json --output reports/scenarios_local --run
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Omit --run for validation only. Outputs include validation.json and scenario.schema.json; execution adds results.json and results.csv. The bundled stress scenarios are locally authored synthetic fixtures, not Adaption outputs.

Actual verification: 54 tests passed in 2.73 seconds; live Uvicorn smoke passed. One existing Starlette/HTTPX deprecation warning remains.

Actual synthetic burned hectares (A none / B nearest / C fixed optimized / D adaptive optimized):
- local_wind_reversal: 13 / 3 / 11 / 7; resources 0 / 3 / 6 / 6.
- local_failure_and_scarcity: 17 / 3 / 15 / 14; resources 0 / 2 / 2 / 1.

These eight fixed-seed integration runs are not a statistically powered study. The current greedy optimized strategy underperforms nearest-target allocation here; no general superiority is claimed.

A live Adaption generate_dataset estimate-only call returned 10 credits for 100 structured scenario proposals. Exact request/response is in adaption_scenarios_v2_estimate.json. No generation, upload or training launched. Proposed origin is adaption_invent_synthetic; outputs would pass local validation before A-D execution. Explicit approval is required before generation. No competition data would be uploaded for this proposal.

No manual code changes or extra dependencies are required to run the synthetic backend. Future official data needs a source adapter performing documented cleaning, unit normalization and spatial/temporal alignment into GridInput. Source schemas are not assumed. Numerical ML training, actual Adaption dataset processing and scientific validation remain pending actual data.

New files: simulation/inputs.py, preprocessing/grid_loader.py, preprocessing/features.py, evaluation/generated_scenarios.py, tests/test_inputs_scenarios.py, data/fixtures/stress_scenarios.json (paths under backend/). Updated: simulation/engine.py, runtime.py, models/predict.py, main.py, api/schemas.py, evaluation/scenario_schema.py and existing engine tests. Existing official-data directories and frontend are unchanged.
