> Updated runtime: see [runtime delivery](runtime_delivery.md) and [executable API guidance](runtime.md). Phase 0/1 implementation-status claims below are historical; current executable schemas are available at /docs.

# Implementation plan

| Phase | Deliverable and exit gate | Current state |
|---|---|---|
| 0 | Repository/environment audit, source limitations, architecture, traceability, API draft | Complete for supplied brief; official statement review blocked |
| 1 fallback | Explicit loaders, validation, synthetic fixture, passing tests | Implemented; see phase_status.md |
| 1 real data | Inspect actual schema; preserve raw; clean, normalise, spatial/temporal align; features and reports | Blocked on data and specifications |
| 2 | Synchronous physics-informed CA; units, boundaries, fuel and deterministic seeds tested | Not started; requires approval |
| 3 | Label eligibility, train-only preprocessing, baseline/RF/XGBoost selection, held-out metrics/artifacts | Not started; labels required for supervision |
| 4 | Finite-resource agent FSM, terrain paths, movement and suppression constraints | Not started |
| 5 | Nearest-target baseline and forecast-informed feasible constrained assignment | Not started |
| 6 | Adaptive controller, hysteresis, event history and outcome feedback; guarded optional online updates | Not started |
| 7 | A-D paired benchmarks, stress scenarios, uncertainty and JSON/CSV exports | Not started |
| 8 | FastAPI, schemas, WebSocket and teammate examples | Contract drafted only |
| 9 | Offline evaluation runner, full tests, final traceability and documentation | Not started |

## Real-data Phase 1 sequence

1. Inventory all required files, licenses and metadata; audit units, timestamps, CRS, extent, labels and join keys.
2. Preserve checksums and originals; define source-specific schemas and reject unsupported versions.
3. Report missingness/duplicates/invalid values. Approve documented domain policies for conversion, exclusion and imputation; never invent environmental observations.
4. Define projected metric grid origin and row orientation. Reproject real coordinates, select appropriate raster resampling (categorical versus continuous), report out-of-domain records and coverage.
5. Define temporal availability and 600-second snapshot alignment. Avoid future joins and undocumented interpolation.
6. Produce aligned fields plus lineage/quality masks. Derive slope/aspect with metric spacing and edge rules, cyclic wind, past-only changes and observable fire-state features where supported.
7. Establish target semantics, split boundaries and train-only transformations before model work.
8. Verify source-specific fixtures and integration tests, record actual audit results and revise the architecture.

## Verification commands (repository root)

python -m backend.data.fixtures.generate
python -m backend.preprocessing --data backend/data/fixtures/synthetic_grid.csv --spec backend/data/fixtures/synthetic_grid.spec.json --report reports/synthetic/dataset_audit.json
python -m pytest backend/tests -q

These verify current infrastructure, not simulation performance. A single complete-project evaluation command will be supplied in Phase 9; no placeholder command claims that capability now.

## Additional mandatory Adaption Labs work

Continue current Phase 1: real-data audit, suitability gate, frozen splits and approval for a concrete training-only pilot. Extend Phase 3 with paired original/processed training on untouched validation; Phase 7 with separate data-variant and A-D adaptation ablations; Phase 9 with lineage and disconnected-runtime checks. See [integration methodology](adaption_integration.md). Connection verified; no remote datasets or jobs; estimates blocked on eligible data. Existing phase gates remain.
