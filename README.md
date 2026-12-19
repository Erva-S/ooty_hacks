# Fireline computational backend

Executable synthetic-development backend: physics-informed CA (`64 × 64` grid, `100 m` cells, `600 s` timesteps), isolated forecasts, finite-resource agents, A* pathfinding, exact DP assignment, adaptive replanning, benchmarks, official-dataset ingestion interfaces, and FastAPI/WebSocket integration. No real-world prediction accuracy is claimed. Mandatory official datasets and observed labels remain unavailable.

Run from the repository root using Python 3.13 (tested):

```powershell
python -m pip install -r backend/requirements.txt
python -m pytest backend/tests -q
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/docs` for executable OpenAPI documentation.
Use one Uvicorn worker: the service has one in-memory simulation session. State is not persisted across server restarts.
See [API integration guide](docs/api_integration.md) for frontend integration details and `.env.example` for environment configuration.

## Single-command reproducible evaluation

Runs synthetic dataset audit, pytest suite, live HTTP smoke test, multi-seed A–D benchmark, 12-scenario stress catalog validation/benchmark, and read-only Adaption evidence check, writing `reports/evaluation_summary.json`:

```powershell
python -m backend.evaluation.run_all
```

Individual commands:

```powershell
python -m backend.evaluation.smoke
python -m backend.evaluation.benchmark --steps 20 --seeds 1 2 3 --scenarios steady wind_reversal wind_increase drying unit_failure depletion multiple_ignitions high_moisture_low_fuel rapid_expansion unsafe_routes insufficient_resources
python -m backend.evaluation.generated_scenarios --input backend/data/fixtures/stress_catalog.json --output artifacts/adaption/local_validation --run
```

These commands run completely offline without external services.

## Documentation & provenance

- [API integration guide](docs/api_integration.md)
- [Runtime details](docs/runtime.md)
- [Current delivery status](docs/runtime_delivery.md)
- [Adaption integration & pilot evidence](docs/adaption_integration.md)
- [Data audit](docs/dataset_audit.md)

No official datasets are bundled. The fixture is explicitly synthetic. No Adaption generation job has been launched; the 50-row Invent pilot is estimated at 5 credits and awaits user approval.
