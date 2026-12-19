# FIRELINE / FireGuard AI — Project Walkthrough

## How the Application Works

```
React + Vite Frontend (frontend/)
  ├── MapLibre 2D GridMap (64×64, 100 m/cell)
  ├── Three.js 3D Terrain Mesh
  ├── Recharts AnalyticsView (Baseline vs Optimized)
  └── Data Observatory (real UCI + registry inventory)
          │
          │  HTTP REST (VITE_API_BASE_URL=http://127.0.0.1:8000)
          ▼
FastAPI Backend (backend/main.py)
  ├── /api/v1/*  (backend/api/v1.py — live adapter for FireGuard UI)
  ├── /api/*     (full interactive session, stress scenarios, explanations, ML status)
  └── /ws/simulation (real-time WebSocket snapshot stream)
          │
          ├── Physics CA Engine (64×64, 100 m, 600 s steps, deterministic seed)
          ├── A* Pathfinding & Exact DP Resource Allocation (backend/agents/)
          ├── Adaptive Replanning Controller (wind/failure/depletion/unsafe route)
          └── Hybrid ML Layer (frozen algerian_ignition_weather_v2 + OOD physics fallback)
```

## User-Facing Walkthrough

1. **Open the Landing Page** (`http://localhost:5173/`): displays the cinematic FireGuard AI hero and mission navigation.
2. **Enter Command Centre** (`/dashboard`): fetches live `/api/v1/*` data from FastAPI; header badge displays **`FASTAPI LIVE` / `64×64 LIVE`**.
3. **Inspect the 64×64 Grid** (2D / 3D / Split view): click any cell to inspect elevation, slope, moisture, fuel label, risk score, and cell state (`UNBURNED`, `BURNING`, `CONTAINED`, `BURNED`).
4. **Run a Custom Simulation** (`/simulation`): adjust temperature, humidity, wind speed/direction, pick an ignition cell on the map, and run. The backend executes **both** Baseline (`nearest`) and Optimized (`adaptive` + `HybridEstimator` with OOD safety check) runs over identical initial conditions.
5. **Play the 10-Minute Timeline**: use Play/Pause/Step/Speed controls to animate fire progression, containment lines, and firefighting unit dispatch frame by frame.
6. **Review Impact & Performance** (`/analytics`): inspect actual baseline vs optimized burned area, containment percentages, unit travel distances, and final `64×64` footprints.
7. **Inspect Data Observatory** (`/datasets`): view the live inventory covering the synthetic `64×64` terrain fixture, **UCI #547 Algerian Forest Fires (243 rows)**, **UCI #162 Portugal Forest Fires (513 rows)**, and the **3 registered local ML models**.

## Quick Start (Windows PowerShell)

Terminal 1 (Backend):
```powershell
cd E:\OneDrive\Desktop\ooty_hacks
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Terminal 2 (Frontend):
```powershell
cd E:\OneDrive\Desktop\ooty_hacks\frontend
npm run dev
```

Open `http://localhost:5173` (or `http://127.0.0.1:5173` — both are enabled in default CORS).
