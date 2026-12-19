# Fireline computational backend

Executable synthetic-development backend: physics-informed CA, isolated forecasts, finite-resource agents, allocation, adaptive replanning, benchmarks and FastAPI/WebSocket integration. No real-world prediction accuracy is claimed. Mandatory core data and observed labels remain unavailable.

Run from the repository root using Python 3.13 (tested):

```powershell
python -m pip install -r backend/requirements.txt
python -m pytest backend/tests -q
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/docs for executable OpenAPI documentation.
Use one Uvicorn worker: the service has one in-memory simulation session. Data is not persisted across server restarts.

```powershell
python -m backend.evaluation.smoke
python -m backend.evaluation.benchmark --steps 20 --seeds 1 2 3 --scenarios steady wind_reversal wind_increase drying unit_failure depletion multiple_ignitions high_moisture_low_fuel rapid_expansion unsafe_routes insufficient_resources
```

The benchmark writes reports/benchmark/results.json and results.csv. Live HTTP smoke captures actual API responses in reports/api/ and stops its temporary server. These commands need no external service; package installation may require cached wheels or internet.

See [runtime details](docs/runtime.md), [current delivery status](docs/runtime_delivery.md), [Adaption proposal](docs/adaption_integration.md) and [data audit](docs/dataset_audit.md). Earlier Phase 0/1 documents describe the historical starting point.

No official datasets are bundled. The fixture is explicitly synthetic. No Adaption job has been launched; the estimate for 100 supplementary synthetic scenario proposals is 10 credits and awaits approval.

See [modular input and scenario delivery](docs/input_and_scenario_delivery.md) for the latest implementation, commands and measured results.

## Adaption pilot and offline stress API

See [implemented workflow](docs/adaption_integration.md). Current regression: 64 tests passed. A 50-row Invent pilot is estimated at 5 credits and awaits approval. The default stress catalog has twelve locally authored synthetic cases.

```powershell
python -m backend.evaluation.generated_scenarios --input backend/data/fixtures/stress_catalog.json --output artifacts/adaption/local_validation --run
```

New routes: GET /api/stress/scenarios, POST /api/stress/scenarios/{scenario_id}/load, POST /api/stress/benchmarks, GET /api/stress/benchmarks/{benchmark_id}. Existing simulation and WebSocket routes remain available.
