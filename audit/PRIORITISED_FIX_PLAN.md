# PRIORITISED_FIX_PLAN.md — Remediation Closure Log

All critical **P0/P1** and high-priority **P2** items identified in the initial audit have now been executed, regression-tested, and verified cleanly in Chromium and Python test suites.

---

## Status of Audited Work Items

| ID | Priority | Item | Final Status | Verified Outcome |
|---|---|---|---|---|
| `P1-01` | P1 | Decouple Epistemic Uncertainty & Fix `UNKNOWN` Classification | **CLOSED (`PASS`)** | `BLIND02 Step 30` marks `1,465` unobserved burnable pixels `unknown` (`mean_epistemic_gap 0.4797`); Panel C & Confidence Lens shade silent blackout regions prominently in amber/slate. |
| `P1-02` | P1 | Fix Global Topbar Scenario Selection `"steady"` HTTP 422 Desync | **CLOSED (`PASS`)** | Replaced `Literal` guards with `_validate_scenario_id`; all 6 routes (`/observations`, `/resources`, `/resources/history`, `/intelligence/*`, `/simulation/*/state`, `/datasets/*/preview`) return `200 OK`; unknown IDs return `404`. |
| `P1-03` | P1 | Bundle Fonts Locally (`@fontsource`) & Remove Google Fonts CDN | **CLOSED (`PASS`)** | Removed CDN `<link>` tags from `index.html`; installed & imported `@fontsource/instrument-serif`, `@fontsource/inter`, and `@fontsource/jetbrains-mono`; observed `0` external HTTP requests in Chromium. |
| `P1-04` | P1 | Address Rare-Class Thresholds, Metrics & Wind Recency / Fold Purity | **CLOSED (`PASS`)** | Added `log_loss`, `ece_10bin`, `best_f1_summary`, fold-isolated reliability calibration inside LOCO-CV, `has_thermal_obs`, `max_age=2.5` forecast wind, and UI base-rate watch banner. |
| `P1-05` | P1 | Stateful Multi-Checkpoint Capacity & Cooldown in BLACKOUT Dispatch | **CLOSED (`PASS`)** | Tracks `current_cell`, `remaining_capacity`, and `cooldown_remaining_min` across `[18,30,42,54,66]`; `U4` reaches `DEPLETED (0/6)` by Step 54. |
| `P1-06` | P1 | Integrate `core_reference/terrain.csv` into CA Simulations & Comparisons | **CLOSED (`PASS`)** | Added `OfficialTerrainLoader` (`origin="observed"`) + `core_reference/weather.csv` baseline; defaulted paired comparisons & `"steady"` timelines to `core_reference/terrain.csv`. |
| `P2-01` | P2 | Connect Frontend WebSocket Client (`WS /ws/simulation`) | **CLOSED (`PASS`)** | Added `useSimulationSocket.ts`, `/ws` Vite proxy, and installed `websockets-17.4` in `backend/.venv`; verified **`WEBSOCKET Connected`** live on `/settings`. |
| `P2-02` | P2 | Lazy-Split `SimulationPage` (`2.14 MB`) Tab Bundle | **CLOSED (`PASS`)** | Lazy-loaded 3D/MapLibre `Dashboard.tsx`; `SimulationPage` route chunk shrunk from `2,137.16 kB` down to `12.65 kB` (`-99.4%`). |
| `P2-03` | P2 | OWASP CSV Injection Escaping, Tight CORS, `-999` Weather Cleaning | **CLOSED (`PASS`)** | Escaped `= + - @ \t \r` in backend `report_to_csv` & frontend `csvSafeCell`; restricted CORS regex; nulled `48 temp_c` + `129 humidity` artifacts. |
| `P2-04` | P2 | Lazy Cell Evidence Trail (`?cell_id`) & Live Provenance Explorer | **CLOSED (`PASS`)** | Added per-cell `/api/observations?cell_id=` query on cell click; replaced static/misstated provenance strings in `DataLabPage` with live `/api/datasets` & `/validation` metadata. |
| `P2-05` | P2 | Repository & Test Scratch Cleanup + Read-Only Settings Clarify | **CLOSED (`PASS`)** | Cleaned `reports/test-scratch/` with fixture teardown; marked `/settings` `dataDirectory` input cleanly read-only with security explanation. |
| `P3-01` | P3 | Direct `.pdf` binary generation vs Print-to-PDF layout | **OPEN (`LOW`)** | Print-to-PDF layout (`window.print()`) retained intentionally cleanly alongside direct CSV/JSON file exports. |
