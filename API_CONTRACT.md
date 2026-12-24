# FIREGUARD AI API Contract

Set `VITE_API_BASE_URL` to the FastAPI backend origin (e.g. `http://127.0.0.1:8000` in `.env.local`). When unset, the frontend uses deterministic 64×64 offline fixtures and shows **DEMO DATA**. When configured, failed backend requests surface an error banner with a retry button rather than silently falling back to fixtures.

All endpoints return JSON (except PNG rasters):

| Method / path | Response |
|---|---|
| `GET /api/v1/health` | `HealthResponse` (`status`, `version`, `gridSize: 64`, `cellResolutionM: 100`, `intervalMinutes: 10`, `offlineCapable`) |
| `GET /api/v1/environment` | `Environment` (weather, wind, ignition cell, sector bounds) |
| `POST /api/v1/simulations/run` | Recomputes baseline & optimised simulations for `{ temperatureC, humidityPct, windKph, windDirection, ignitionRow, ignitionCol, steps }` |
| `GET /api/v1/datasets` | `Dataset[]` (core & supplementary datasets + preprocessing QA counts) |
| `GET /api/v1/resources?scenario=...&frame=...` | `Resource[]` (unit status, capacity, travel distance, grid coords, lat/lon) |
| `GET /api/v1/simulations/{scenarioId}/frames` | `SimulationFrame[]` (`baseline` or `optimized`, 64×64 `stateGrid`, `riskGrid`, `intensityGrid`, units, events) |
| `GET /api/v1/predictions/{scenarioId}` | `PredictionResult` (64×64 risk grid + top 5 vulnerable zones) |
| `GET /api/v1/evaluations/{scenarioId}` | `Evaluation` (baseline vs. optimised burned area, containment time, timeline, unit metrics, final footprints) |
| `GET /api/v1/gis/grid` | `GisGridMetadata` (64×64 elevation, slope, moisture, vegetation, fuel labels, raster URLs) |
| `GET /api/v1/gis/cell/{row}/{col}` | `GridCell` detail for a specific 0..63 cell |
| `GET /api/v1/gis/raster/{filename}` | PNG raster (`satellite_ortho.png` or `dem_hillshade.png`) |
