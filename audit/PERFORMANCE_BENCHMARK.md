# PERFORMANCE_BENCHMARK.md — Reproducible Before & After Benchmarks (V2)

**Environment:** Windows PowerShell, Python `.venv`, Vite `v8.4.4`, Chromium `1440×900`. Post-fix backend stats collected via [audit_v2_verify.py](file:///C:/Users/thumm/.gemini/antigravity/brain/fc702ef5-b00e-4775-befb-fbf2e607e963/scratch/audit_v2_verify.py) (with active `tracemalloc` allocation tracing) and Vite production build telemetry (`dist/assets/`).

---

## 1. Frontend Bundle Size Before vs. After (Code-Splitting & Offline Font Bundling)

| Asset / Chunk | Before (`ee2ce2e9`) | After (`Phase 6 + Phase 9`) | Delta |
|---|---:|---:|---|
| **`SimulationPage` route entry JS** | **`2,137.16 kB`** (`581.46 kB` gzip) | **`12.65 kB`** (`4.25 kB` gzip) | **`-99.4%` (`-2,124.51 kB`)** |
| **Lazy `3D Twin & MapLibre` chunk (`Dashboard-*.js`)** | *(Eager inside SimulationPage)* | **`2,125.39 kB`** (`578.19 kB` gzip) | Only downloaded on-demand when switching tabs |
| Core shell `index-*.js` | `375.79 kB` (`119.40 kB` gzip) | `377.11 kB` (`119.97 kB` gzip) | `+1.32 kB` (added WS client + CSV guard) |
| Bundled offline fonts (`@fontsource/*.woff2/*.woff`) | `0` *(External Google CDN)* | `~518 kB` across 20 static cached files (`0` remote DNS/TLS requests) | 100% air-gapped typography |

---

## 2. Backend Computation & REST API Latencies (3-Run Median via `TestClient`, Post-Fix)

| Stage / Endpoint | Status | Median Latency / Duration | Notes |
|---|---:|---:|---|
| `load_blackout_bundle()` *(under `tracemalloc`)* | OK | `4.7187 s` (Peak `82.94 MB`) | Vectorized dedup + `-999` weather sentinel nulling across `60,533` + `4,087` packets |
| `fit_cal01_models()` (all 5 checkpoints × 4 heads) | OK | `2.0058 s` | Cached once per process (`_STATE`) |
| `reconstruct_and_forecast("BLIND02", 30)` *(stateful dispatch `[18->30]`)* | OK | `0.3275 s` | Evaluates epistemic gaps + stateful `U1..U6` capacity/cooldown across checkpoints |
| `GET /api/health` | `200` | **12.01 ms** | SQLite verified |
| `GET /api/resources?scenario_id=BLIND01&cutoff_step=54` | `200` | **12.14 ms** | Stateful resource plan (`U4` `DEPLETED`) |
| `GET /api/models` | `200` | **13.08 ms** | Registry metadata |
| `GET /api/scenarios` | `200` | **23.04 ms** | Unified BLACKOUT + stress catalog |
| `GET /api/analytics` | `200` | **24.96 ms** | LOCO-CV + `ECE` + tuned F1 + reliability curve |
| `GET /api/datasets` | `200` | **27.75 ms** | SHA-256 + updated anomaly counts |
| `GET /api/observations?scenario_id=BLIND01&cutoff_step=30` | `200` | **84.98 ms** | Causal thermal & cleaned weather feed |
| `GET /api/intelligence/uncertainty?scenario_id=BLIND02&cutoff_step=30` | `200` | **92.99 ms** | Epistemic uncertainty + missing mask (`1,465` unknown burnable) |
| `GET /api/terrain?source=blackout` | `200` | **97.29 ms** | Local cartesian `64×64` metric terrain (`core_reference/terrain.csv`) |
| `GET /api/intelligence/predictions?scenario_id=BLIND02&cutoff_step=30` | `200` | **125.38 ms** | Discrete bands + base-rate watch summary |
| `GET /api/simulation/BLIND01/state?step=30` | `200` | **163.24 ms** | Cached checkpoint grids + observed reality |
| `GET /api/simulation/CAL01/state?step=30` | `200` | **202.29 ms** | Includes Reality Gap `MAE`/`RMSE` vs `calibration_truth.csv` |
