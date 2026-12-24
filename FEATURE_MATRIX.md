# Feature matrix

| Brief requirement | Implementation | Integration status |
|---|---|---|
| Landing narrative and direct launch | `/` editorial hero, five chapter summaries | Implemented |
| FastAPI backend & API contract | `backend/app/main.py`, `schemas.py`, `gis.py`, `simulation.py` | Live endpoints on `:8000`; strict error surface when configured |
| 64 × 64 spatial grid (100m/cell) | 4,096-cell elevation, slope, moisture, fuel, and risk layers | Implemented in both FastAPI & offline fixtures |
| Satellite imagery (offline-capable) | Bundled terrain-aligned 1024×1024 ortho & DEM hillshade PNGs + optional online ESRI tile toggle | Offline-first; optional online overlay when connected |
| Interactive 2D/3D grid map & heatmaps | MapLibre GL 64×64 GeoJSON grid (`GridMap.tsx`) + Three.js 3D mesh (`Terrain.tsx`) with split view | Implemented with synchronized cell inspection & hover tooltips |
| Simulation controls & multi-agent units | Temp, humidity, wind speed/dir, map ignition picker, 10-min timeline (`Play/Pause/Step/Speed`), unit capacity & cooldowns | Wired to `POST /api/v1/simulations/run` and offline simulator |
| Baseline vs. optimised comparison | `/analytics` (`AnalyticsView.tsx`) with Recharts progression charts, unit metrics, and 64×64 footprints | Computed from identical initial conditions |
| Data preprocessing & observatory | `/datasets` (`ObservatoryView.tsx`) showing core & supplementary datasets with missing/duplicate QA counts | Implemented for Sector 07 synthetic/demonstration datasets |
| Integration testing | `backend/tests/test_api.py` (`pytest`) and `tests/integration.test.tsx` (`vitest`) | Implemented |
| Assumptions & limitations | Sector 07 terrain and weather values are deterministic/synthetic demonstration inputs; ML model weights from Member 1 can replace `compute_risk_grid` / `run_simulation` kernels cleanly | Documented |
