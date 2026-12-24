# DATASET_AUDIT.md — Forensic Audit of Supplied & Project Datasets (V2 Post-Remediation)

Verified against [PS1_THE_BLACKOUT_Wind_Shift_Datasets.zip](file:///d:/fireline/backend/data/raw/official/PS1_THE_BLACKOUT_Wind_Shift_Datasets.zip) (`SHA-256: ecc1ed79b0552878ba48b84152e3237c7b8b811c6aa6060655dc225bc7123e08`) and post-remediation regression checks (`pytest backend/tests`, `audit_v2_verify.py`).

---

## 1. Archive & File Inventory Comparison

All 10 files inside `PS1_THE_BLACKOUT_Wind_Shift_Datasets.zip` match [backend/data/raw/official/extracted/](file:///d:/fireline/backend/data/raw/official/extracted) **byte-for-byte**.

| Dataset File | Role | Size (B) | Raw Rows | Cols | Exact Dups | Key / ID Dups | Null Counts, Anomalies & V2 Cleaning Verification |
|---|---|---:|---:|---:|---:|---:|---|
| `core_reference/terrain.csv` | Static 64×64 local terrain grid | 183,777 | 4,186 | 8 | 90 | `dup_cell_id = 90` | `186` raw (`180` unique) elevation in `ft` (`* 0.3048 -> m`, `1482–2334 m`); `71` raw (`70` unique) `fuel_density = -999.0` imputed; `134` null `fuel_moisture` imputed; `4` land covers (`forest 1906`, `grass 1038`, `shrub 1029`, `rock 213`). |
| `core_reference/weather.csv` | 64 surface stations (hours 0–23) | 70,857 | 1,571 | 9 | 35 | — | `815` speeds in `km/h`, `756` in `m/s`; `75` null `wind_speed`; ingested by `load_official_weather_baseline` for default `"steady"` simulation. |
| `core_reference/resources.csv` | 6 suppression unit specs (`U1`–`U6`) | 169 | 6 | 5 | 0 | 0 | Clean schema (`speed_m_per_min` 60–100, `capacity_cells` 6–14, `cooldown_min` 25–50). Sequential stateful depletion now tracked across `[18..66]` (`U4` reaches `0/6 DEPLETED` at Step 54). |
| `core_reference/historical_transitions.csv` | Historical cell ignition transitions | 422,732 | 12,120 | 7 | 120 | — | `303` null `moisture`; `19.69%` positive `ignited_next_step`; distances `100.0` (cardinal) and `141.42` (diagonal). |
| `sensor_sources.csv` | 4 observation source metadata definitions | 409 | 4 | 4 | 0 | 0 | `DRONE_A`, `DRONE_B` (mobile IR), `SAT_A` (remote IR), `GROUND_A` (fixed heat nodes). |
| `thermal_packets.csv` | Multi-source asynchronous thermal feed | 3,693,413 | 60,533 | 9 | 1,354 | `dup_packet_id = 1354` | `1,977` null `thermal_value` (`1,923` after dedup); `3,168` raw (`3,089` deduped) out-of-range values (`min -999.0`, `max 190.0`) dropped; `27,778` in `pct` converted to `fraction`; `0` causal violations (`available_step < event_step`). |
| `weather_packets.csv` | Asynchronous dynamic wind/weather packets | 298,769 | 4,087 | 12 | 171 | `dup_packet_id = 171` | `2,063` in `km/h`, `2,024` in `m/s`; `194` raw (`186` deduped) invalid bearings dropped; **`48` `temp_c` (`-999` / `< -60` or `> 65`) and `129` `humidity_pct` (`-999` / `< 0` or `> 100`) rows explicitly nulled in `blackout/data.py`, `seed.py`, `data_service.py`, and `analytics_service.py` (`weather_packet_has_sentinel: false`)**. |
| `scenario_catalog.csv` | Scenario manifest (`CAL01`, `BLIND01`, `BLIND02`) | 148 | 3 | 5 | 0 | 0 | `initial_step=0`, `last_truth_step=72`, all start at `C2015`. |
| `checkpoints.csv` | Official evaluation cutoffs | 363 | 15 | 5 | 0 | 0 | Steps `[18, 30, 42, 54, 66]` (`180..660 min`), horizon steps `3` (+30m) and `6` (+60m). |
| `calibration_truth.csv` | Ground truth labels (`CAL01` only) | 512,096 | 20,480 | 8 | 0 | 0 | `5 × 4,096` rows for `CAL01` only (`burning_now`, `affected_now`, `new_affected_3`, `new_affected_6`, `burnable`). Zero `BLIND01`/`BLIND02` rows present. |
| `backend/data/fixtures/synthetic_grid.csv` | Legacy synthetic terrain fixture | 116,653 | 4,096 | 5 | 0 | 0 | Elevation `100–289 m`; **no longer used as default for comparisons or `"steady"` simulation** (retained strictly as an explicitly selectable optional fixture `terrain_source="synthetic"`). |

---

## 2. End-to-End Frontend → Backend → Dataset Provenance Trace (V2)

1. **Official Grid Geometry (`64 × 64`, `0..6300 m`)**: `TerrainCanvas.tsx`, `DashboardPage.tsx`, `"steady"` simulation timeline, and `POST /api/comparisons` all default to `OfficialTerrainLoader` → `core_reference/terrain.csv` (`origin="observed"`, `ft * 0.3048 -> 1482–2334 m`, returning `"terrain_source": "core_reference/terrain.csv"`). `load_official_weather_baseline` provides matching wind baselines from `core_reference/weather.csv`.
2. **Observation Maps, Conflict Indicators & Epistemic Masking**: `BlackoutPage.tsx` Panel A/C & `DashboardPage.tsx` ← `GET /api/observations` (and lazy cell-specific `GET /api/observations?cell_id=Cxxxx`) ← `asvc.get_causal_observations` ← `thermal_clean[(scenario_id) & (available_step <= cutoff_step)]` & sentinel-free `weather_clean` (`weather_packet_has_sentinel: false`).
3. **Forecast Grids (`+30m` / `+60m` & `p_affected_now`)**: `IntelligencePage.tsx` & `BlackoutPage.tsx` Panel B ← `GET /api/intelligence/predictions` & `/api/simulation/{id}/state` ← fold-isolated `BlackoutModel.reconstruct_and_forecast` trained solely on `historical_transitions.csv` + `CAL01` training checkpoints.
4. **Live Analytics & Offline Fallback Boundaries**: `AnalyticsPage.tsx` reads live `/api/analytics` + `cal01_evaluation.json` when connected; in explicit `Force Offline Demonstration Mode` or `VITEST=1`, [platformApi.ts](file:///d:/fireline/src/services/platformApi.ts) uses bundled local fixtures transparently flagged `Demonstration-only`.

---

## 3. Data Integrity Anomalies & Relationship Summary

- **Foreign Keys**: `cell_id` (`C0000`–`C4095`, row-major `row * 64 + col`) links `terrain.csv`, `resources.csv` (`start_cell`), `thermal_packets.csv`, `calibration_truth.csv`, and `scenario_catalog.csv` (`initial_ignition_cell`).
- **Thermal Coverage Gap in Raw Packets**: Only `4,031` unique `cell_id`s appear across all `60,533` rows of `thermal_packets.csv` (even across `t=0..72`, `65` cells never receive any packet at all across the entire incident, ensuring genuine persistent blackout sectors).
- **Weather Coverage Gap**: Only `8 × 8` stations (`x_m, y_m in {350, 1150, ..., 5950}`) exist (`64` unique `station_id`s `S01..S64`), spatially averaged globally per checkpoint via bounded exponential recency weighting (`max_age=2.5` steps).
- **External Supplementary Datasets (`backend/data/processed/external/`)**:
  - `algerian_forest_fires_clean.csv`: 243 clean rows (`1` malformed row skipped), `km/h -> m/s` converted, isolated reference only.
  - `forestfires_clean.csv`: 513 clean rows (`4` duplicates removed), logged in `training_report.json` (`EVALUATED (WEAK SIGNAL)`), never mixed into `CAL01` or `BLIND01`/`BLIND02`.
