# FIRELINE AI — Autonomous Wildfire Simulation & Containment Intelligence Platform

Full-stack scientific wildfire monitoring, causal sensor reconstruction (**THE BLACKOUT**), cellular-automata containment simulation, and explainable risk intelligence platform built with **React 19, TypeScript, Tailwind CSS v4, TanStack Query, MapLibre GL, FastAPI, NumPy, Pandas, and SQLAlchemy**.

---

## 1. Project Overview & Problem Statement

Emergency incident teams and wildfire researchers rarely operate with complete telemetry. During active wildfire events (*THE BLACKOUT* problem statement extension):

- Aerial drone sweeps (`DRONE_A`, `DRONE_B`), ground sensors (`GROUND_A`), and satellite passes (`SAT_A`) arrive asynchronously with latency gaps (`event_step` vs `available_step`).
- Thermal channels may miss cells completely (blackout sectors), contradict neighboring sensors, or report noisy/mixed units (`Kelvin`, `Celsius`, `m/min`, `km/hr`, `ft`).
- Containment capacity (`U1`–`U6` suppression resources) is strictly bounded and subject to cooldown and travel latency.

**FIRELINE AI** enforces strict causal boundaries (`available_step <= cutoff_step`), separates **Measured**, **Model-estimated**, **Retrospectively evaluated**, **Demonstration-only**, and **Unavailable** evidence across every UI surface, and never labels missing observations as zero risk.

---

## 2. System Architecture

```mermaid
flowchart LR
  CSV["Official & Synthetic CSV Datasets\n(terrain, thermal_packets, weather_packets,\ncalibration_truth, resources, checkpoints)"] --> VAL["Data Validation & Cleaning Layer\n(backend/blackout/data.py + app/services/data_service.py)"]
  VAL --> DB["SQLAlchemy + SQLite (Offline)\nOptional PostgreSQL via DATABASE_URL\n(13 relational entities)"]
  VAL --> MDL["Scientific Engine & ML Adapters\n(backend/blackout/engine.py,\nbackend/models/predict.py & explain.py,\nbackend/simulation/engine.py)"]
  DB --> API["FastAPI REST + WebSocket API\n(/api/*, /api/blackout/*, /api/v1/*, /ws/simulation)"]
  MDL --> API
  API --> UI["React + Vite + TypeScript UI\n11 Lazy-Loaded Analytical Workspaces\n(Canvas 64x64 Grid, Recharts, WebGL/MapLibre)"]
```

### Clean Separation of Responsibilities

| Layer | Directory | Purpose |
|---|---|---|
| **ORM & Database** | `backend/app/database.py`, `models_db.py`, `seed.py` | 13 relational entities (`datasets`, `dataset_versions`, `scenarios`, `terrain_metadata`, `observation_records`, `model_metadata`, `model_results`, `resource_records`, `saved_comparisons`, `evaluation_results`, `reports`, `user_preferences`, `activity_logs`) |
| **Data Validation** | `backend/app/services/data_service.py`, `backend/blackout/data.py` | Deduplication, unit normalization, sentinel cleaning, safe `<= 2 MB` CSV upload ingestion, strict causal filtering |
| **Scientific Models** | `backend/blackout/engine.py`, `backend/models/predict.py`, `explain.py` | Physics-informed wildfire CA, CAL01 LOCO-CV logistic estimators, exact additive log-odds feature attribution |
| **Analytics & Reporting** | `backend/app/services/analytics_service.py` | Replay timeline, paired A/B/C/D comparisons, reliability calibration bins, JSON/CSV report generation |
| **Frontend Workspace** | `src/pages/*`, `src/components/layout/*`, `src/stores/*` | Persistent collapsible `AppShell`, `Ctrl+K` Command Palette, 7-step Judge Demo Mode, Offline Fallback Fixtures |

---

## 3. Technology Stack

### Frontend
- **React 19**, **Vite 8**, **TypeScript**, **React Router**
- **Tailwind CSS v4** (`@tailwindcss/vite`) + custom semantic design tokens (`#0B100D`, `#111914`, `#17211A`, `#F3F1E7`, `#477A5C`, `#A8D5BA`, `#F97316`, `#DC493A`, `#EAB54D`, `#66716B`)
- **Typography**: Locally bundled `@fontsource/instrument-serif`, `@fontsource/inter`, and `@fontsource/jetbrains-mono` (zero external CDN calls offline)
- **State & Networking**: **TanStack Query**, **Axios**, **Zustand** (with `localStorage` preference persistence)
- **Visualisation & Motion**: HTML5 **Canvas** (`TerrainCanvas`, `DifferenceSliderCanvas`), **MapLibre GL**, **Three.js**, **Recharts**, **GSAP**, **Framer Motion**, **Lucide React**

### Backend & Database
- **Python 3.11+**, **FastAPI**, **Pydantic v2**, **SQLAlchemy 2**, **NumPy**, **Pandas**, **Pytest**, **WebSockets**
- **Database**: **SQLite** by default (`backend/data/fireline.db`, or `/tmp/fireline.db` in serverless Vercel deployments), configurable to **PostgreSQL** via `DATABASE_URL` environment variable.

---

## 4. Installation & Startup Instructions

### Prerequisites
- Node.js `18+` & npm
- Python `3.11+`

### 4.1 Backend Setup & Run
```powershell
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
backend\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```
- Interactive Swagger / OpenAPI docs: `http://127.0.0.1:8000/docs`
- Optional PostgreSQL override: copy `backend/.env.example` to `backend/.env` and set `DATABASE_URL=postgresql+psycopg2://...`

### 4.2 Frontend Setup & Run
Ensure `.env.local` sets `VITE_API_BASE_URL=http://127.0.0.1:8000` (or rely on the Vite `/api` proxy):
```powershell
npm install
npm run dev -- --port 5180
```
Open `http://127.0.0.1:5180/` in your browser.

---

## 5. Offline Demonstration Mode

Every core workspace renders without internet connectivity:
- Terrain elevation, vegetation fuel, and fuel moisture render natively onto local `64 × 64` HTML5 Canvas tiles (`100 m` cartesian resolution, `10-minute` intervals) using `core_reference/terrain.csv`.
- **Zero external font or tile CDN required**: `@fontsource` webfont binaries, imagery, and hero MP4 video (`public/assets/`) bundle directly into `dist/assets/`. MapLibre's optional online ESRI satellite toggle stays dormant offline.
- Toggle **Force Offline Demonstration Mode** anytime in **Settings (`/settings`)** or launch Vite/Vitest without an active backend to run deterministically from bundled scientific fixtures.

---

## 6. Eleven Application Routes (`/`)

| Route | Page | Core Capabilities |
|---|---|---|
| `/` | **Cinematic Landing Page** | Autoplay wildfire mountain video (`fireguard-home.mp4`), GSAP left editorial entrance, mute/reduced-motion toggle, narrative & architecture showcase |
| `/dashboard` | **01. Mission Overview** | Map-first 64×64 grid, 8 KPI telemetry cards, 8 switchable layers, unit markers, historical checkpoint playback bar |
| `/simulation` | **02. Wildfire Digital Twin** | Scientific Canvas viewport + toggle to interactive 3D Twin & weather controls, **Temporal Intelligence Lens** across checkpoints `[18, 30, 42, 54, 66]` |
| `/intelligence` | **03. AI Risk Intelligence** | Calibrated `NOW`, `+30m`, `+60m` forecasts, discrete Low/Moderate/High/Critical/**UNKNOWN** bands, and **Why This Prediction?** additive log-odds feature attribution |
| `/blackout` | **04. Blackout Intelligence** | `CAL01`/`BLIND01`/`BLIND02` checkpoints, **Three-Panel Workspace** (Observed, Estimated, Uncertainty), **Confidence Lens**, causal packet table, **Evidence Trail**, and **Reality Gap** |
| `/resources` | **05. Resource Management** | `U1`–`U6` inventory, map locations & targets, cooldown/capacity stats, activity log, and SQLite-backed **Human Review Workflow** |
| `/scenarios` | **06. Scenario Comparison** | Paired A/B/C/D strategy runner under identical seeds, draggable **Difference Lens** split slider, saved comparison library, JSON export |
| `/analytics` | **07. Performance Analytics** | CAL01 LOCO-CV ROC-AUC/PR-AUC/Brier charts, reliability calibration curve, sensor reliability weights, confusion matrix table, **Scientific Integrity Ledger** |
| `/data-lab` (`/datasets`) | **08. Dataset & Model Lab** | Discovery of all 10 official CSV tables, causal packet preview, schema & anomaly audit, `<= 2 MB` CSV upload, 5-stage pipeline, **Data Provenance Explorer** |
| `/reports` | **09. Incident Reports** | 6 structured report templates synced to current checkpoint/scenario with warnings/limitations, exported via PDF Print, CSV, and JSON |
| `/settings` | **10. Settings** | Dark/Light theme, reduced-motion, terrain grid overlay, default scenario, playback speed, offline mode, model status & reset |

Global shortcuts & overlays available across all dashboard views:
- **`Ctrl + K`**: Global Command Palette (jump to pages, switch scenario/checkpoint, toggle Confidence Lens, start Judge Demo).
- **Judge Demo Mode**: Guided 7-step hackathon walkthrough bar with Next, Previous, and Exit controls.

---

## 7. Datasets & Causality Enforcement

Mandatory supplied dataset files discovered under `backend/data/raw/official/extracted/`:
- `core_reference/terrain.csv` (4,186 rows -> cleaned 4,096 cells; mixed m/km normalized)
- `core_reference/weather.csv` (1,571 rows)
- `core_reference/resources.csv` (6 units: `U1`–`U6`)
- `core_reference/historical_transitions.csv` (12,120 rows)
- `sensor_sources.csv` (4 sensors: `DRONE_A`, `DRONE_B`, `GROUND_A`, `SAT_A`)
- `thermal_packets.csv` (60,533 rows; causal gate `available_step <= cutoff_step`)
- `weather_packets.csv` (4,087 rows; causal gate `available_step <= cutoff_step`)
- `checkpoints.csv` (15 scenario/step gates: `[18, 30, 42, 54, 66]`)
- `calibration_truth.csv` (20,480 rows — `CAL01` only; strictly withheld for `BLIND01` & `BLIND02`)
- `scenario_catalog.csv` (3 scenarios: `CAL01`, `BLIND01`, `BLIND02`)

---

## 8. REST & WebSocket API Reference

### Platform REST Endpoints (`/api/*`)
- `GET /api/health` — System health, SQLite/PostgreSQL status (`db_ready`)
- `GET /api/scenarios` · `GET /api/scenarios/{scenario_id}` — Official Blackout + synthetic scenarios
- `GET /api/datasets` · `POST /api/datasets/upload` · `GET /api/datasets/{id}/preview` · `GET /api/datasets/{id}/validation`
- `GET /api/terrain` — Local 64×64 cartesian terrain arrays (`100 m` resolution)
- `GET /api/observations` · `GET /api/observations/checkpoints` — Strictly causal thermal & weather packets (`available_step <= cutoff_step`)
- `GET /api/simulation/{scenario_id}/timeline` · `GET /api/simulation/{scenario_id}/state`
- `GET /api/intelligence/predictions` · `GET /api/intelligence/uncertainty` — Discrete risk classes & additive log-odds explanations
- `GET /api/resources` · `GET /api/resources/history` · `POST /api/resources/review`
- `GET /api/analytics` — CAL01 LOCO-CV evaluation, reliability bins, scientific integrity ledger
- `GET /api/comparisons` · `POST /api/comparisons` · `PATCH /api/comparisons/{id}`
- `GET /api/models` — Registered models with training/eval metadata and limitations
- `GET /api/reports` · `POST /api/reports` · `GET /api/reports/{id}?format=json|csv`
- `GET /api/settings` · `PUT /api/settings`

### Legacy Engine & Real-Time Stream
- `/api/v1/*`, `/api/blackout/*`, `/api/compare`, `/api/ml/status`
- `WS /ws/simulation` — Connected via `src/hooks/useSimulationSocket.ts` (Vite `/ws` proxy) to stream simulation snapshots cleanly without mislabeling historical playback as live field telemetry.
- **Security & Data Hygiene**: CSV exports escape formula-injection prefixes (`=`, `+`, `-`, `@`, `\t`, `\r`); weather packets strip `-999` / out-of-range temperature and humidity sentinels before API delivery; CORS restricts access cleanly to local and configured deployment domains.

---

## 9. Testing & Quality Verification

```powershell
# Backend tests (data validation, causal leakage checks, REST APIs, SQLAlchemy persistence)
d:\fireline\backend\.venv\Scripts\python.exe -m pytest backend/tests -q

# Frontend tests (offline contracts, AppShell Ctrl+K & Judge Demo, all 11 workspaces)
npm test

# Production TypeScript typecheck & Vite build
npm run build
```

---

## 10. Scientific Validation Methodology & Known Limitations

- **Validation Scheme**: `CAL01` uses Leave-One-Checkpoint-Out Cross-Validation (`LOCO-CV`) across checkpoints `[18, 30, 42, 54, 66]` (`n = 20,480` cell-steps). `BLIND01` and `BLIND02` ground-truth labels are unavailable and never exposed or synthesized.
- **Coordinate System**: All maps render in **local terrain cartesian coordinates (`64 × 64` cells, `100 m` resolution, `6,400 m × 6,400 m`)** unless metadata specifies geographic projection.
- **Decision-Support Boundary**: Model predictions, uncertainty estimates, and `U1`–`U6` dispatch suggestions are experimental research outputs requiring human verification and are not certified emergency instructions.

---

Production Deployment (Vercel): `https://fireguard-fireline.vercel.app` via `api/index.py` and `vercel.json`.
