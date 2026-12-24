# FIREGUARD AI — Technical Methodology, Assumptions & Limitations

**Mission 01 — The Fireline** (`OOTY HACKS 2026`) implements an offline-capable `64 × 64` spatial grid (`100 m` resolution, `10 min` timestep) autonomous wildfire simulation, predictive risk modeling, and multi-agent containment platform.

---

## 1. Data Preprocessing & Feature Engineering (`backend/app/preprocessing.py`)

Multi-source heterogeneous raw inputs under `backend/data/raw/` are ingested into a unified spatial-temporal grid (`backend/data/processed/sector07_features.npz` + `preprocessing_report.json`):

- **Heterogeneous Formats:**
  - `dem_elevation_raw.csv` (`CSV`): elevation observations containing missing cells, duplicate `(row, col)` records, out-of-range spikes (`-999`, `9999`), and mixed units (`ft` vs `m`).
  - `vegetation_fuel_raw.tsv` (`TSV`): canopy density, fuel class aliases (`conifer`, `mixed`, `meadow`, `dry scrub`), and mixed moisture representations (`0.38`, `38%`, `38.0`, missing).
  - `weather_stations.json` (`JSON`): 10-minute temporal weather observations with mixed units (`°F` vs `°C`, `mph` vs `km/h`), duplicate timestamps, and missing humidity readings.
  - `historical_wildfires.csv` (`CSV`): 420+ historical ignition/burn records with duplicate IDs, out-of-bounds coordinates, and missing values.
- **Cleaning & Imputation:**
  - Unit standardization (`ft → m`, `°F → °C`, `mph → km/h`, fractional moisture `→ %`, fuel alias mapping).
  - Deterministic key deduplication and range filtering.
  - Spatial 3×3 neighborhood mean interpolation for missing grid cells and median fill for weather gaps.
- **Feature Engineering:**
  - `slopeDeg` and `aspectRad` via finite differences (`np.gradient` across 100 m spacing).
  - `solarExposure`: aspect-derived solar heating factor (`0.5 + 0.5·sin(aspect - π/4)`).
  - `topographicWetness`: valley convergence and elevation inverse proxy (`0.05..1.0`).
  - `fuelDrynessIndex`: moisture-deficit weighted by fuel combustibility class.
  - `historicalIgnitionPrior`: spatial burn susceptibility prior fused from cleaned historical records.

---

## 2. Predictive Intelligence (`backend/app/ml_model.py`)

- **Model:** L2-regularized Logistic Ignition-Risk Ensemble trained in NumPy over 8 standardized spatial-temporal features (`Fuel Dryness Index`, `Terrain Slope`, `Vegetation Density`, `Moisture Deficit`, `Ambient Temperature`, `Humidity Deficit`, `Wind Speed`, `Historical Scar Prior`).
- **Validation Protocol:** Deterministic `75% / 25%` split (`315` train / `105` held-out validation samples). Persisted to `backend/data/processed/predictive_model.json` with `ROC-AUC`, `PR-AUC`, `Accuracy`, `Precision`, `Recall`, `F1-Score`, `Brier Score`, confusion matrix, and normalized feature importances.
- **Spatial Risk Output:** Combines calibrated cell ignition probabilities with downwind propagation corridor geometry from the active ignition origin (`(ignitionRow, ignitionCol)`) and solar exposure (`0..100` risk grid + top 5 distinct vulnerable zones).

---

## 3. Physics-Based Wildfire Simulation (`backend/app/simulation.py`)

- **Spatial-Temporal Discretization:** `64 × 64` cells (`100 m × 100 m = 1.0 hectare/cell`), `10`-minute intervals (`T+00:00` through `T+120:00` by default).
- **Heat-Flux Propagation Kernel:** Each active `BURNING` cell transfers heat flux to 8 neighbors weighted by:
  - **Wind alignment:** vector dot product between spread vector and push vector (`windDirection`, `windKph`).
  - **Terrain slope:** upslope acceleration (`(elev_neighbor - elev_src) / dist`).
  - **Fuel & moisture:** combustibility multiplier (`Riparian 0.48`, `Mixed Woodland 0.88`, `Dry Ridge Scrub 1.14`, `Dense Conifer 1.24`), moisture damping, solar exposure, ambient temperature, and relative humidity.
  - **Dynamic weather adaptability:** optional `dynamicWeather` mode shifts temperature, humidity, wind speed, and wind direction mid-forecast using the processed weather schedule.

---

## 4. Multi-Agent Coordination & Resource Optimisation (`backend/app/simulation.py`)

- **Heterogeneous Fleet (`4` units):** `TANKER-01` (Aerial tanker), `ENGINE-04` (Ground engine), `ENGINE-07` (Hotshot crew), and `DRONE-02` (Thermal recon drone).
- **Operational Constraints:**
  - **Movement constraints:** aerial units move unhindered (`9–11` cells/step), while ground units incur a terrain-slope speed penalty (`0.78×`) on steep slopes (`> 18°`).
  - **Capacity & cooldowns:** suppression drops consume unit capacity (`12–18%` per action); depleting below `15%` triggers a `COOLDOWN` refill cycle (`20 min`) before returning `READY`.
- **Containment Strategy:** Frontline perimeter cells adjacent to active fire are ranked by predicted risk, downwind alignment, and fuel combustibility. Units claim non-overlapping targets using distance-penalized utility and convert frontline cells into `CONTAINED` firebreaks that halt spread.

---

## 5. GIS & Offline Architecture

- **2D & 3D Synchronization:** MapLibre GL (`GridMap.tsx`) and Three.js (`Terrain.tsx`) render identical `64 × 64` DEM coordinates centered on Sector 07 (`34.98° N, 84.17° W`), synchronized via Zustand (`src/store/mission.ts`).
- **Offline Operation:** Terrain-locked `1024 × 1024` orthophoto (`satellite_ortho.png`) and DEM hillshade (`dem_hillshade.png`) are bundled locally under `public/assets/` and served by FastAPI `/api/v1/gis/raster/`. Optional online ESRI imagery is disabled by default.

---

## 6. Assumptions & Limitations

1. **Demonstration Data & Calibration:** Sector 07 terrain, vegetation, and historical sample records are synthetic/demonstration datasets structured to mirror Southern Appalachian relief and Problem Statement constraints; production deployment requires calibrating fuel coefficients and training on real historical perimeters (e.g., MTBS/VIIRS).
2. **Discrete Cellular Approximation:** `100 m` cells and `10 min` steps abstract sub-grid micro-meteorology, long-range ember spotting across wide firebreaks, and explicit road-network routing (`A*` over forest roads).
3. **Deterministic Dynamics:** Predictions and simulation transitions are deterministic for reproducibility and side-by-side baseline vs. optimised comparison under identical initial conditions.
4. **Media Assets:** The landing hero video (`fireguard-home.mp4`) and scroll-story reference photo (`mountain-reference.png`) are illustrative presentation media; `mountain-reference.png` includes a stock preview watermark and is explicitly labelled as non-geo-registered.
