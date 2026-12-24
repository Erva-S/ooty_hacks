# JUDGE_QUESTIONS.md — Technical Judge Interrogation & Evidence-Backed Answers (V2)

Updated after Phases 1–14 remediation and verification against `backend/`, `src/`, `pytest backend/tests` (`88 passed`), `npm test` (`13 passed`), and Chromium verification. Remaining genuine architectural boundaries are disclosed honestly.

---

### A. Dataset Selection & Preprocessing

**Q1. Why are `terrain.csv` and `weather.csv` messy (`-999`, `ft`, `km/h`, duplicates), and prove your code cleans them rather than hardcoding clean inputs?**  
> **Answer:** [backend/blackout/data.py](file:///d:/fireline/backend/blackout/data.py) reads the raw CSVs directly at runtime: deduplicating `90` duplicate `cell_id`s in `terrain.csv`, multiplying `180` unique `'ft'` rows by `0.3048` into metres (`1482–2334 m`), imputing `70` `-999.0` fuel sentinels + `134` null moistures with medians, deduplicating `1,354` thermal and `171` weather packets, converting `27,778` `'pct'` thermal readings to `[0,1]`, and dropping `3,089` out-of-range thermal artifacts & `186` invalid wind bearings (`<0` or `>=360`).

**Q2. What happens to negative `-999.0` temperature and humidity artifacts in `weather_packets.csv`?**  
> **Answer (Fixed in V2):** Both `temp_c` (`< -60` or `> 65`, `48` rows) and `humidity_pct` (`< 0` or `> 100`, `129` rows) sentinels are now explicitly nulled across [blackout/data.py](file:///d:/fireline/backend/blackout/data.py), `seed.py`, `data_service.py`, and guarded again in [analytics_service.py](file:///d:/fireline/backend/app/services/analytics_service.py). `/api/observations` returns `"weather_packet_has_sentinel": false` (`"temp_c_sentinel_nulled": 48`), verified by regression test and live probe.

**Q3. Are your maps representing real California/Georgia terrain coordinates?**  
> **Answer:** No on all core FIRELINE/BLACKOUT operations: `/dashboard`, `/blackout`, `/simulation`, `/scenarios`, and `/api/terrain` operate on local Cartesian coordinates (`64 × 64` cells, `0–6,300 m` at `100 m/cell`) backed by `OfficialTerrainLoader` (`core_reference/terrain.csv`). The optional MapLibre satellite preview inside the legacy 3D Twin tab requires explicit online toggle (`onlineTiles && navigator.onLine`) and does not represent verified geographic ground truth.

---

### B. BLACKOUT Causality, Missing Data & Data Leakage

**Q4. How do you prove mathematically that `BLIND01`/`BLIND02` predictions at step 30 never peek at packets from step 31?**  
> **Answer:** Every feature extraction (`build_features`) and weather query (`estimate_wind`, `_causal_wind_schedule`) filters strictly on `available_step <= cutoff_step`, and `test_blackout_strict_causality_and_invariants` ([test_blackout.py](file:///d:/fireline/backend/tests/test_blackout.py)) corrupts ALL future thermal (`0.999`) and weather (`55 m/s`) records with `available_step > 30` and asserts bit-for-bit equality (`np.array_equal`) across all 4 output probability matrices.

**Q5. Why distinguish `event_step` from `available_step`?**  
> **Answer:** `event_step` is when a physical reading occurred; `available_step` is when the packet actually arrived after transmission latency. Filtering on `available_step <= cutoff_step` enforces zero future-data leakage under delayed arrivals, while `event_step` controls exponential recency decay once arrived.

**Q6. What happened when a user checked `/api/datasets/calibration_truth/preview?scenario_id=BLIND01`?**  
> **Answer:** [data_service.py](file:///d:/fireline/backend/app/services/data_service.py) hard-locks `calibration_truth` filtering to `(scenario_id == "CAL01")`, and `/api/simulation/BLIND01/state` returns `cal01_truth_burning: null`. Blind ground truth is never bundled or accessible.

**Q7. How do you detect conflicting vs unreliable sensors?**  
> **Answer:** Sensor reliability is calibrated strictly within training folds on `CAL01`, and spatial/temporal conflicts are flagged wherever `>= 2` causal packets at the same `(cell_idx, event_step)` diverge significantly (`conflict_mask >= 0.85`), rendered in `#DC493A` on the Confidence Lens and cell inspector.

---

### C. Model Validity, Calibration & Uncertainty

**Q8. Why is `burning_now` / `+30m` / `+60m` precision-recall (`PR-AUC 0.175–0.361`) lower than `affected_now` (`PR-AUC 0.953`), and why isn't the model `100%` accurate?**  
> **Answer (Bayes Conditional Calibration & Irreducible Blackout Entropy):** `burning_now` (`7.05%`), `+30m` (`4.38%`), and `+60m` (`8.27%`) are rare frontier classes under partial blackout. With fixed North-up wind vectors (`[+cos, +sin]`), causal data assimilation, and Bayes conditional heads (`P(burn | aff=1)`, `P(new_h | aff=0)`), **`blackout-causal-bayes-2.0.0`** reaches **`ROC-AUC = 0.9783` (`F1@0.50 = 0.8940`)** on `affected_now`, **`0.8964` (`PR-AUC 0.3612`, `2×` baseline)** on `burning_now`, and **`0.862–0.866`** on `+30m/+60m` with low calibration error (`ECE = 0.0090–0.0226`). Literal `100%` accuracy is mathematically impossible without target leakage because **`15.8%–33.9%` of burning cells sit inside unmonitored blackout zones**, sensor feeds overlap noisily (`std ~ 0.22`), and post-cutoff wind shifts cannot be seen before arrival.

**Q9. Why did Step 54 & 66 drop previously (`ROC-AUC 0.463`), and how did you fix it?**  
> **Answer (Real Coordinate Bug & Assimilation Fix):** Auditing `CAL01` thermal and ground-truth centroids uncovered an inverted North-South wind vector sign (`-np.cos(to_rad)` vs North-up `row = y_m / 100 -> +np.cos(to_rad)`) in [blackout/engine.py](file:///d:/fireline/backend/blackout/engine.py) plus unassimilated open-loop drift and weather station speed outliers. Fixing the wind axis, filtering station glitches, tracking thermal cooling drops, and rolling `+30m/+60m` spread from assimilated state raised Step 66 `burning_now` `ROC-AUC` from **`0.4631` → `0.8283`** (`new_affected_3`: `0.4810` → **`0.8083`**) under strict fold-isolated LOCO-CV.

**Q10. Look at Panel C (`Uncertainty`) vs `IntelligencePage` (`UNKNOWN DATA`). Doesn't your model treat unobserved dark zones as `"safe / low risk"`?**  
> **Answer (Fixed in V2):** Previously `engine.py` relied on Bernoulli aleatoric variance `4p(1-p)`, leaving only `3` `unknown` cells on `BLIND02 Step 30`. We decoupled epistemic observation uncertainty (`obs_present`, observation recency, 5×5 local coverage, and conflict indicators, excluding non-burnable rock barriers). On `BLIND02 Step 30`, **`1,465` burnable unobserved cells** now register cleanly as `unknown` (`mean_epistemic_gap = 0.4797`, `mean_uncertainty = 0.4773`), rendered in `#66716B` on Canvas & Confidence Lens.

**Q11. Did `_calibrate_source_reliability` leak across `CAL01` LOCO folds?**  
> **Answer (Fixed in V2):** No longer — `_calibrate_source_reliability(allowed_cutoff_steps=train_cps)` in [blackout/engine.py](file:///d:/fireline/backend/blackout/engine.py) & [run.py](file:///d:/fireline/backend/blackout/run.py) now fits reliability strictly inside the `4` training checkpoints (`cal_cps \ {hold_step}`) per LOCO fold, completely isolating every held-out validation step.

**Q12. Does the synthetic simulator share anything with UCI Forest Fires (`Portugal #162`)?**  
> **Answer:** No; `Portugal #162` Ridge Regression failed signal validation (`EVALUATED (WEAK SIGNAL)`), and `UCI Algerian` ignition models are isolated reference baselines never mixed into `BLIND01`/`BLIND02` or the CA simulator.

---

### D. Resource Optimization & System Architecture

**Q13. Do your dispatch plans satisfy unit movement speed, capacity, and cooldown constraints?**  
> **Answer (Fixed in V2):** Yes across both planners: `backend/agents/planner.py` enforces Dijkstra terrain cost (`100 + |d_elev|`), arrival bounds, and cooldowns, and [blackout/engine.py](file:///d:/fireline/backend/blackout/engine.py) now simulates stateful sequential dispatch across checkpoints `[18→66]` tracking `current_cell`, `remaining_capacity`, and `cooldown_remaining_min` (e.g., `U4` drops `6 -> 0 DEPLETED` by Step 54, verified in pytest & [ResourcesPage.tsx](file:///d:/fireline/src/pages/Resources/ResourcesPage.tsx)).

**Q14. What happens if I select `steady` in the top navigation bar across pages?**  
> **Answer (Fixed in V2):** All 6 scenario-scoped endpoints now use `_validate_scenario_id` (`HTTP 200` on `"steady"` using CA state/risk/agents backed by `core_reference/terrain.csv`, `HTTP 404` on unknown IDs), and `AppShell`/`DashboardPage`/`SimulationPage` restrict timeline steps dynamically (`[0..18]` vs `[18..66]`), yielding zero 422s.

**Q15. Are the Strategy `A/B/C/D` comparison gains genuine or cherry-picked seeds?**  
> **Answer:** Paired runs in [analytics_service.py](file:///d:/fireline/backend/app/services/analytics_service.py) and [evaluation/benchmark.py](file:///d:/fireline/backend/evaluation/benchmark.py) execute baseline (`A/B`) and adaptive (`C/D`) strategies using identical `core_reference/terrain.csv` geometry and identical per-(cell, timestep) `SeedSequence([seed, timestep])` draws — zero seed cherry-picking, tagged `Demonstration-only`.

**Q16. Why did `SimulationPage` bundle weigh `2.14 MB`?**  
> **Answer (Fixed in V2):** `SimulationPage.tsx` now lazy-loads the optional `Dashboard.tsx` 3D/MapLibre tab via `React.lazy`, cutting the initial `SimulationPage` route chunk by **`-99.4%`** from `2,137.16 kB` (`581.46 kB` gzip) down to **`12.65 kB` (`4.25 kB` gzip)**.

**Q17. Can the entire platform run with Wi-Fi turned completely off?**  
> **Answer (Fixed in V2):** Google Fonts CDN `<link>`s were removed from `index.html`; `Instrument Serif`, `Inter`, and `JetBrains Mono` are bundled locally via `@fontsource` in `src/main.tsx`, and optional `esri-sat` tiles are gated behind `layers.onlineTiles && navigator.onLine`. Chromium across all 11 routes recorded **`0` external network requests** and **`0` failed HTTP requests**.

**Q18. Why was your WebSocket indicator stuck on `Standby` in Settings?**  
> **Answer (Fixed in V2):** Installed `websockets-17.4` in the FastAPI `.venv` (`backend/requirements.txt`), added `/ws` proxying in `vite.config.ts`, and wired `useSimulationSocket` inside `AppShell.tsx`. `/settings` now shows **`WEBSOCKET Connected`** live in Chromium.

**Q19–Q28 (Additional Rapid Judge Probes):**
- **Q19 (Why linear logistic regression instead of CNN/UNet on 64×64 grids?):** With only `5` training snapshots (`CAL01`), a deep UNet overfits `4,096`-cell correlations; L2 logistic regression gives mathematically exact additive log-odds XAI, low ECE calibration (`0.0023–0.0393`), and sub-`2s` training CPU-only.
- **Q20 (What if an attacker uploads a 500 MB file or path-traversal CSV?):** Rejected cleanly (`413` above `2 MB`, `422` non-`.csv`/malformed/duplicate columns, `Path(name).name` + regex sanitization).
- **Q21 (What about CSV formula injection in reports?):** Fixed — both backend `_csv_safe` (`analytics_service.py`) and frontend `csvSafeCell` (`src/lib/utils.ts` + `ReportsPage.tsx`) escape leading `= + - @ \t \r` characters with `'`, verified by pytest & vitest.
- **Q22 (Why are `BLIND01` and `BLIND02` similar early before diverging?):** Both initialize at `C2015` on identical terrain/resource layout; causal weather packets diverge sharply at step 30, shifting spatial spread and unit `U1` routing.
- **Q23 (What happens on Vercel when two users submit resource reviews simultaneously?):** Serverless Hobby instances use ephemeral `/tmp/fireline.db`; cross-instance persistence requires setting an external PostgreSQL `DATABASE_URL` (**documented boundary**).
- **Q24 (Why is `data_directory` in Settings read-only?):** Backend intentionally pins `_OFFICIAL_DIR` to prevent arbitrary local-file-read vulnerabilities; `/settings` now explicitly locks the input read-only with a security explanation.
- **Q25 (How fast is checkpoint reconstruction?):** `0.122s` cold compute + sub-`50 ms` warm HTTP response, fitting well within the 10-minute operational cadence.
- **Q26 (Does `Engine._advance` use `core_reference/terrain.csv`?):** Yes by default (`"terrain_source": "core_reference/terrain.csv"`) via `OfficialTerrainLoader` (`origin="observed"`) and `load_official_weather_baseline`, while preserving `synthetic_grid.csv` strictly as an optional selectable fixture.
- **Q27 (Is this safe for live wildfire dispatch?):** Strictly **NO** — every forecast/allocation badge explicitly disclaims `Model-estimated` / research prototype boundaries per NIST AI RMF (`Endsley 1995`, `NIST AI 100-1`).
- **Q28 (How do I verify predictions trace back to raw records?):** Click any cell on `/blackout` (lazy `?cell_id=Cxxxx` Evidence Trail showing `packet_id`, `source_file`, `event_step -> available_step`, validation status), `/intelligence` (`contributions` exact log-odds sum), or `/data-lab` live `/api/datasets` `SHA-256` & transform provenance.
