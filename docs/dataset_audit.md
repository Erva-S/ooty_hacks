> Current update: PS1_1.pdf is now present and has been read (both pages). Its constraints agree with the master prompt. References below to the missing statement describe the earlier inspection. Core datasets remain unavailable. See runtime_delivery.md for current implementation.

# Dataset and repository audit

Inspection date: 2026-12-19, Asia/Calcutta.

## Inventory and evidence

The workspace was empty, including hidden files; no Git metadata, frontend, backend, AGENTS.md, data archives, source code or documentation was present. No applicable ancestor AGENTS.md was found. The only task-supplied attachment was the implementation brief. Other attachment names were enumerated for discovery but their unrelated contents were not treated as task inputs. No official problem-statement file or core dataset was provided.

| Requested property | Finding |
|---|---|
| Formats, schemas, sizes, record counts | Unknown for real data |
| Units, CRS, extent, grid origin, orientation | Unknown |
| Timestamp range, timezone, cadence | Unknown |
| Terrain, vegetation, weather relationships | Unknown |
| Ignition or propagation targets | No labels available to inspect |
| Missing values, duplicates, outliers | Cannot measure without data |
| Spatial/temporal mismatch | Cannot evaluate without metadata |
| Supported real features | None verified |
| Predictive task eligibility | Blocked; neither ignition nor propagation supervision established |

Do not interpret unknown as zero missingness or no defects.

## Environment

Python 3.13.14, PowerShell. Imports verified: NumPy 2.5.4, Pandas 2.2.3, Pydantic 2.13.5, Pytest 9.1.1.
Installed package inventory also includes FastAPI 0.142.2, Uvicorn 0.54.0, Matplotlib 3.9.2 and HTTPX 0.28.1; these were not exercised for this phase.
SciPy, scikit-learn, XGBoost, Joblib, Rasterio, GeoPandas and River were not listed. They are unnecessary for the scoped fallback and were not installed. Existing Python is compatible with tested code; no environment was replaced.

## Delivered development data

backend/data/fixtures/synthetic_grid.csv is generated deterministically from seed 2026 and has 4096 cells, five columns, invented elevation/fuel/moisture, no geographic CRS, no weather, no timestamp and no fire labels. The accompanying .spec.json defines only an internal development contract. It does not describe missing competition datasets.

The audit checks schema, strict numeric parsing, finite values, bounds, missing counts, duplicate rows/keys/cells, explicit-offset timestamps and per-snapshot grid coverage. Reports retain source and contract fingerprints and disclose parsing. Any validation error prevents loading partial records. Missingness is not imputed, duplicates are not removed, and units are not guessed.

## Leakage risks to review once data arrives

Spatially adjacent samples and repeated locations can leak between random splits. Future weather, post-event burn scars, future fire-front distance, revised observations and labels joined without event-time restrictions can leak outcomes. Establish forecast origin and horizon before selecting features. Split by time/event/geographic group first, fit transformations only on training partitions, and keep final test data separate from model selection/calibration/online updates.

## Required next input

Provide the official statement, all mandatory datasets and data dictionary/license, units, CRS, coverage and timestamp semantics. Establish how any target was observed and when it becomes available. Then measure actual quality and write source-specific adapters. No real-data cleaning, integration, feature engineering or training has been completed.
