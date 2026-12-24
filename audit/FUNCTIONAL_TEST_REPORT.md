# FUNCTIONAL_TEST_REPORT.md — Post-Fix Test, Robustness & Browser Verification (V2)

---

## 1. Automated Test Suite Results (Observed After All Code Edits)

| Suite | Command | Passed | Failed | Skipped | Duration | Scope Covered |
|---|---|---:|---:|---:|---:|---|
| **Backend Pytest** | `d:\fireline\backend\.venv\Scripts\python.exe -m pytest backend/tests -q` | **88** | 0 | 0 | 18.47s | All 87 original suites + new `test_audit_phase1_to_phase8_regressions` (`OfficialTerrainLoader`, epistemic `UNKNOWN` counts `>500`, `-999` weather sentinel nulling, stateful `U4` capacity depletion, `"steady"` HTTP `200` on 7 routes, OWASP CSV formula neutralization, narrowed CORS regex). |
| **Frontend Vitest** | `npm test` | **13** | 0 | 0 | 7.24s | API offline fallbacks & error handling, `AppShell` navigation/`Ctrl+K`/Judge Demo/`steady` checkpoint switching, all 11 route pages, `csvSafeCell` OWASP injection tests, and legacy view backwards compatibility. |
| **TypeScript & Vite Build** | `npm run build` | **PASS** | 0 | 0 | 1.63s | Strict `tsc -b` + Vite production bundling (`SimulationPage` split to `12.65 kB` + lazy `Dashboard` chunk + bundled `@fontsource` `.woff2` fonts). |

---

## 2. Live 11-Route Browser Verification (`1440×900` Desktop & `390×844` Mobile)

Verified end-to-end on `http://localhost:5180/` backed by local FastAPI (`http://127.0.0.1:8000` with `websockets-17.4`):
- **External Requests / Console / HTTP Failures**: **`0` external CDN requests** (`fonts.googleapis.com` / `fonts.gstatic.com` / `services.arcgisonline.com` = 0), **`0` console errors**, **`0` failed HTTP requests** across all 11 routes & mode transitions.
- **`/` Landing**: Hero video `/assets/fireguard-home.mp4` loads cleanly, navigates to `/dashboard`.
- **`/dashboard`**: `BACKEND LIVE`; switching Global Scenario Selector cleanly from `BLIND01` → **`steady`** (`T+120m`) → `BLIND02` throws **zero 422s** (`OBS AFFECTED 503 ha`, `EST AFFECTED 614.9 ha`).
- **`/simulation`**: `SCIENTIFIC CANVAS VIEWPORT` + `Temporal Intelligence Lens` render on `12.65 kB` route chunk; clicking `3D TWIN & WEATHER CONTROLS` loads the split `Simulation lab.` tab cleanly on demand.
- **`/intelligence`**: `BLIND02 Step 30` shows **`UNKNOWN DATA: 1,465`**, watch threshold banner (`>=5% · 1,108 elevated frontier cells`), and additive log-odds `Why This Prediction?` (`OBSERVED_CAUSAL`).
- **`/blackout`**: `BLIND02 Step 30 Confidence Lens: ON` shades missing/low-confidence cells (`Mean uncertainty 0.477`, `Missing 1,541` total missing obs pixels / `1,465` burnable unknown, `Conflicts 35`); lazy Evidence Trail loads packets for any cell (`C2015`, `C1248`); `CAL01 Reveal CAL01 Truth Gap` displays `MAE 0.0954 / RMSE 0.172` and comparison grid.
- **`/resources`**: Displays live `POS / START`, `CAPACITY LEFT` (`remaining/capacity`), `COOLDOWN`, and `U1–U6` human review persistence.
- **`/scenarios`**: Runs paired comparison displaying `ACTIVE TERRAIN: core_reference/terrain.csv` and interactive `Difference Lens Slider`.
- **`/analytics`**: Renders `CAL01 Calibration & Threshold Breakdown` (`ECE 0.008–0.039`, `F1@0.5` alongside `TUNED F1 0.226 @0.1` / `0.86 @0.4`) and rare-event explanation cleanly.
- **`/data-lab`**: `Data Provenance Explorer` (`weather_packets`) displays live SHA-256 `038e5ea616394e53…`, row count `4,087`, and `-999` sentinel cleaning audit.
- **`/reports` & `/settings`**: Generates report `rpt-cd9b31ac33`; **`/settings` shows `WEBSOCKET Connected`** and read-only pinned `dataDirectory`.
- **`Force Offline Demonstration Mode` & Mobile `390×844`**: Clean offline rendering with local `.woff2` fonts (`0` external requests, `0` console errors) and zero horizontal overflow at `390px` width (`375.2px <= 390`).
