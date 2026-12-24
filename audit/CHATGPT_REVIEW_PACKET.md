# Independent review packet

## Scope and provenance

The packet checks supplied `PS1_1.pdf` and the THE BLACKOUT participant release, the repository at commit `b7bb845b9a4ecbdc96d3cbf000bf96099b59e9d6`, the official Blackout dataset archive, generated Blackout reports and code. The local checklist does not emulate or claim knowledge of the organisers' AI evaluator.

## Architecture and route inventory

FastAPI backend + React/Vite frontend. Eleven lazy page components in `src/App.tsx`: landing, dashboard, simulation, intelligence, blackout, resources, scenarios, analytics, data lab, reports, and settings. `/datasets` is an alias for data lab. The core `/api/v1/*` runtime uses a synthetic fixture; `/api/blackout/*` reads the supplied Blackout archive.

## Deployed site

The supplied URL (https://fireguard-fireline.vercel.app) could not be opened by the available inspection tool. This packet does not certify the deployed build or its backend configuration.

## Dataset and output evidence

- The official Blackout zip matches the downloaded source file by SHA-256; all extracted archive CSVs are byte-identical to the archived members. See `DATASET_INTEGRITY.json`.
- Forecast rows: `40960` (expected `40960`), all five probability outputs finite and in range, no duplicate scenario/checkpoint/cell keys. See `OUTPUT_SCHEMA_VALIDATION.json`.
- No sample submission schema was supplied; formal schema compliance remains UNVERIFIED.
- Synthetic benchmark calibration only: see `SCIENTIFIC_METRICS.json`; no BLIND01/BLIND02 truth metrics are claimed.

## Leakage and resources

Fold-isolated source reliability is implemented in the tracked root LOCO calculation; a regression test now mutates the held-out labels to guard the boundary. Causal packet cutoff checks are present. See `DATA_LEAKAGE_REPORT.md`. Dispatch resource checks and remaining constraints are documented in `RESOURCE_COMPLIANCE.json`.

## Runtime, tests and limitations

Frontend: `npm test` 13/13 passed; `npm run build` passed with a 1.98 MB Dashboard chunk warning. Backend suite status is in `TEST_RESULTS.json`. Clean environment and network-disabled checks are not complete. The current local Python env is 3.14.2; the README documents Python 3.11+ but no clean-environment install was performed. The main simulator remains on a synthetic fixture, unlike the Blackout pipeline.

## Exact benchmark commands

```powershell
python -m backend.blackout.run
python -m pytest backend/tests -q
cd frontend; npm test; npm run build
```

## Recommendation

Do not describe this as fully verified or fully compliant yet. Resolve core Fireline dataset wiring, complete resource-constraint validation, finish backend tests, and perform clean-environment/offline tests before claiming submission readiness.
