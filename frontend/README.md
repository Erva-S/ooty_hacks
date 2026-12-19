# FIREGUARD AI — Mission 01

React, TypeScript, MapLibre GL, Three.js, and FastAPI platform for autonomous wildfire simulation, 64×64 GIS risk visualisation, and multi-agent containment comparison.

## Run Full Stack (Frontend + FastAPI)

1. Start the FastAPI backend (`http://127.0.0.1:8000`):

```sh
d:\fireline\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir d:\fireline\backend --host 127.0.0.1 --port 8000
```

2. Ensure `.env.local` points to the backend (or copy `.env.example`), then start the React/Vite frontend:

```sh
npm install
npm run dev -- --port 5180
```

Leave `VITE_API_BASE_URL` unset to run in deterministic offline 64×64 fixture mode. When `VITE_API_BASE_URL` is configured and the backend is unreachable, requests surface explicit errors instead of silently falling back to fixtures.

## Tests & Build

```sh
# Backend FastAPI integration tests
d:\fireline\backend\.venv\Scripts\python.exe -m pytest -c d:\fireline\backend\pyproject.toml d:\fireline\backend\tests -v

# Frontend integration tests
npm test

# Production typecheck & bundle
npm run build
```

## Routes

- `/` — mission overview and intelligence cycle chapters
- `/dashboard` — 2D GIS grid map / 3D digital twin command centre
- `/simulation` — weather/wind/ignition simulation controls and 10-minute timeline playback
- `/intelligence` — 64×64 risk heatmap and top vulnerable zone inspection
- `/resources` — firefighting fleet telemetry, status, capacity, and paths
- `/analytics` — Recharts baseline vs. optimised comparison dashboard and 64×64 burn footprints
- `/datasets` — preprocessed core & supplementary spatial dataset inventory

See [FEATURE_MATRIX.md](./FEATURE_MATRIX.md), [API_CONTRACT.md](./API_CONTRACT.md), and [ASSET_SOURCES.md](./ASSET_SOURCES.md) for methodology, assumptions, and limitations.
