# Fireline backend

Phase 0 and the missing-data Phase 1 fallback only. No real data, model, wildfire simulator or API server is included yet.

From the repository root, using Python 3.13 (tested):

```powershell
python -m pip install -r backend/requirements.txt
python -m backend.data.fixtures.generate
python -m backend.preprocessing --data backend/data/fixtures/synthetic_grid.csv --spec backend/data/fixtures/synthetic_grid.spec.json --report reports/synthetic/dataset_audit.json
python -m pytest backend/tests -q
```

The inspected environment already contains these dependencies; installation is optional there. Fixture generation, audit and tests run offline. Installation in a clean environment requires cached packages or network access.

Audit CLI exit codes: 0 valid, 1 invalid dataset with JSON report, 2 bad arguments/contract or unreadable input. Numeric types and timezone-aware timestamps are parsed; no imputation, unit conversion, reprojection, training or feature computation is performed.

Read [phase status](docs/phase_status.md), [dataset audit](docs/dataset_audit.md), [requirements traceability](docs/requirements_traceability.md), [architecture](docs/architecture.md), [implementation plan](docs/implementation_plan.md), [API draft](docs/api_contract.md) and [assumptions](docs/assumptions.md).

Provide the official competition statement and mandatory datasets/metadata before real-data preprocessing. Approval is required before Phase 2 under the supplied instructions.
