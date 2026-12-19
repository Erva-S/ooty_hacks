> Updated runtime: see [runtime delivery](runtime_delivery.md) and [executable API guidance](runtime.md). Phase 0/1 implementation-status claims below are historical; current executable schemas are available at /docs.

# Phase 0 / Phase 1 delivery status

## Phase 0 - completed against the available implementation brief

Inspected the initially empty workspace, applicable ancestor instruction locations, task attachment and installed Python environment before creating implementation code. No existing code or teammate frontend required preservation. Delivered requirements, dataset audit, architecture, implementation plan, assumptions, traceability and a proposed API contract.

Limitation: the referenced official competition statement was not attached. Its requirements cannot be verified, and no real dataset inventory can be performed.

## Phase 1 - limited fallback completed and tested

Implemented explicit Pydantic CSV contracts and read-only loading/audit infrastructure. The validator checks exact columns, required/missing fields, finite numeric values and configured bounds, integral indices, keys/duplicates, timezone-aware timestamps and optional 4096-cell coverage per snapshot. Invalid records prevent loading the entire dataset. Reports preserve byte/schema fingerprints, provenance, missing/duplicate counts, errors, warnings and parsing disclosures. Raw files are never cleaned or overwritten by the audit.

A deterministic, explicitly synthetic fixture and generator exercise the fixed grid. Synthetic input requires an opt-in through the loader. Synthetic reports remain outside real processed data.

Not implemented: actual-source adapters, cleaning/imputation/deduplication policies, unit conversion, reprojection, spatial/temporal alignment, integrated real datasets or feature engineering. These depend on real data specifications. No model, simulation, optimiser, resource agent, endpoint or WebSocket has been implemented.

## Files created

- README.md, backend/README.md, .gitignore, pytest.ini.
- docs/requirements.md, dataset_audit.md, architecture.md, implementation_plan.md, api_contract.md, assumptions.md, requirements_traceability.md and this phase_status.md.
- backend/__init__.py, config.py, requirements.txt.
- backend/preprocessing/__init__.py, contracts.py, audit.py, __main__.py.
- backend/data/raw/README.md and backend/data/processed/README.md.
- backend/data/fixtures/README.md, generate.py, synthetic_grid.csv, synthetic_grid.spec.json.
- backend/tests/conftest.py and test_preprocessing.py.
- Generated, ignored reports/synthetic/dataset_audit.json and reports/test-scratch/ test inputs.

## Decisions and justification

Only currently needed dependencies are declared. The installed Python 3.13.14 runs the code successfully. CSV provides a minimal explicit loading interface without guessing source formats. No imputation or record deletion occurs because a defensible policy requires source context. Source units/CRS are declarations, not verified transformations. Planned modules stay documented instead of appearing as empty implementations. The future API contract is explicitly non-executable.

Tests use normal workspace-local temporary directories and disable Pytest caching because the initial default temporary-directory setup failed with Windows permission errors. Scratch data is retained under ignored reports/test-scratch/ for inspection. Two inaccessible pytest-cache-files-* directories from the initial failed run remain ignored in the workspace; they are not implementation artifacts. This changes storage handling, not assertions.

## Exact commands and observed results

Run from the repository root:

```powershell
python -m backend.data.fixtures.generate
python -m backend.preprocessing --data backend/data/fixtures/synthetic_grid.csv --spec backend/data/fixtures/synthetic_grid.spec.json --report reports/synthetic/dataset_audit.json
python -m pytest backend/tests -q
```

On 2026-12-19:
- Fixture generation: exit 0.
- Audit: exit 0, valid=true, rows=4096; all missing counts zero, duplicate rows=0, duplicate keys=0, errors=[].
- Final tests: **26 passed in 0.92s**, exit 0.
- Initial tests before the temporary-directory adjustment: 1 passed and 25 setup errors due to filesystem permissions; corrected and fully rerun.

Tests cover deterministic fixture bytes, fixed geometry, synthetic opt-in, source preservation, contract fingerprint changes, invalid/NaN/infinite/out-of-range numbers, schema/row width errors, duplicates, malformed CSV/encoding, nullable values, timezone normalization and duplicate instants, grid bounds/coverage per snapshot, contract errors, CLI exit codes and refusal to overwrite inputs. These are infrastructure tests, not measured predictive or wildfire performance.

If dependencies are absent in another environment:

```powershell
python -m pip install -r backend/requirements.txt
```

Installation can require network or cached wheels; generation, audit and tests require no network. Manually inspect reports/synthetic/dataset_audit.json and the SYNTHETIC warning to verify provenance.

## Required user inputs and next phase

Supply the official problem statement, mandatory datasets, metadata/data dictionary, units, CRS/extent, timestamps/timezones, licenses and any observed fire labels. No manual source-code edits are required to run current verification.

Next implementation work is real-data Phase 1 once those inputs are available, followed by Phase 2 (grid and physics-informed simulation) only with approval. Stopped here as required by brief section 17. Full-project reproducible evaluation remains a Phase 9 deliverable.

## Adaption integration planning follow-up

Phase remains the Phase 1 fallback. Configured MCP list_datasets, list_training_models and search_docs succeeded: zero datasets and 17 model entries. Added integration design/evidence; updated architecture, plan and traceability. Regression tests: 26 passed in 0.98s. No code, frontend, dataset or dependency changes. No processing/training launched. Real-data suitability and budget approval remain blockers.
