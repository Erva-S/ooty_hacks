# FIREGUARD AI — Mission 01 (THE FIRELINE & THE BLACKOUT)

Full-stack React, TypeScript, MapLibre GL, Three.js, and FastAPI platform for autonomous wildfire simulation, 64×64 GIS risk visualisation, multi-agent containment optimisation, and strictly causal sensor fusion under partial observability (`THE BLACKOUT`).

## Run Full Stack (Frontend + FastAPI)

1. Start the FastAPI backend (`http://127.0.0.1:8000`, Swagger at `http://127.0.0.1:8000/docs`):

```sh
d:\fireline\backend\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

2. Ensure `.env.local` sets `VITE_API_BASE_URL=http://127.0.0.1:8000` (or rely on Vite's `/api` proxy), then start the frontend:

```sh
npm install
npm run dev -- --port 5180
```

## Tests & Reproducible Pipeline

```sh
# Generate / refresh CAL01 LOCO CV evaluation & BLIND01/BLIND02 causal forecasts
d:\fireline\backend\.venv\Scripts\python.exe -m backend.blackout.run

# Full backend test suite (including THE BLACKOUT & /api/v1 integration)
d:\fireline\backend\.venv\Scripts\python.exe -m pytest backend/tests -v

# Frontend integration tests & production build
npm test
npm run build
```

## Routes & API Endpoints

- `/` — landing hero & mission navigation
- `/dashboard` — 2D GIS grid map / 3D digital twin command centre
- `/simulation` — weather/wind/ignition simulation controls, stress presets & 10-minute playback
- `/blackout` — Bonus Mission **THE BLACKOUT**: `CAL01`, `BLIND01`, `BLIND02` checkpoints, multi-horizon probability maps, source reliability & U1–U6 dispatch
- `/intelligence` — 64×64 risk heatmap and top vulnerable zone inspection
- `/resources` — firefighting fleet telemetry, status, capacity, and paths
- `/analytics` — Recharts baseline vs optimised comparison, A/B/C/D multi-seed benchmark, and JSON export
- `/datasets` — preprocessed core & supplementary dataset inventory with expandable provenance
- FastAPI: `/api/v1/*`, `/api/blackout/*`, `/api/stress/*`, `/api/compare`, `/api/ml/status`, `/api/health`
- Vercel production deployment: `https://fireguard-fireline.vercel.app` via [api/index.py](./api/index.py) and [vercel.json](./vercel.json)
