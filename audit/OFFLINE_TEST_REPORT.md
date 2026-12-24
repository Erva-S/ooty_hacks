# OFFLINE_TEST_REPORT.md — Air-Gapped & No-Internet Execution Audit (V2)

---

## 1. Subsystem Offline Readiness Matrix (Post-Fix)

| Subsystem | Offline Execution Status | Verified Mechanism | Notes / Residual Limitation |
|---|---|---|---|
| **Backend FastAPI & SQLite** | **PASS (100% Offline)** | Loads local CSVs under `backend/data/raw/official/extracted/` (`core_reference/terrain.csv`, `weather.csv`, etc.), persists SQLite to `backend/data/fireline.db`, verified with `socket.socket.connect` blocked (`test_engine.py`, `test_stress_workflow.py`). | Optional Postgres only if `DATABASE_URL` configured. |
| **Web Fonts (`Instrument Serif`, `Inter`, `JetBrains Mono`)** | **PASS (Bundled Locally)** | `@fontsource/instrument-serif`, `@fontsource/inter`, and `@fontsource/jetbrains-mono` `.woff2`/`.woff` binaries compiled directly into `dist/assets/`; Google Fonts `<link>` CDN tags completely removed from [index.html](file:///d:/fireline/index.html). | Browser trace confirmed `0` requests to `fonts.googleapis.com` or `fonts.gstatic.com`. |
| **Frontend Static Assets & Map Canvas** | **PASS (100% Offline)** | Hero video (`fireguard-home.mp4`), poster, ortho/DEM PNGs in `public/assets/`, and 64×64 Canvas renderer run locally without remote tiles. | Opt-in `'esri-sat'` MapLibre source in [GridMap.tsx](file:///d:/fireline/src/components/GridMap.tsx) is omitted from map style whenever offline (`navigator.onLine === false` or toggle OFF). |
| **Offline Mode & Vitest Suites** | **PASS** | `13 passed` Vitest specs run cleanly under `VITEST=1`; `Force Offline Demonstration Mode` tested cleanly across `/`, `/dashboard`, and `/blackout`. | Headless Chromium webview harness lacks CDP `setOffline(true)` / external route interception controls — perform one manual Wi-Fi-off rehearsal on laptop before presentation. |
