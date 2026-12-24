# DEMO_SCRIPT.md — 5-Minute National Hackathon Judge Demonstration Guide

**Target Timing:** `5:00` total (`~30s` per beat) · **Pre-Flight Check:** Backend `:8000` + Frontend `:5180` running (`Force Offline Demonstration Mode` optional proof at minute `4:00`).

---

### `0:00 – 0:30` | 1. Cinematic Opening (`/` Landing Page)
- Open `http://localhost:5180/` in full-screen dark mode (`1440×900`).
- Point out the uncropped `1080p` wildfire mountain video, GSAP left entrance typography, zero external font/tile dependencies, and click **`Launch Command Centre`**.

### `0:30 – 1:10` | 2. Problem Statement & Operational Overview (`/dashboard`)
- Show top telemetry KPIs bound directly to the `64 × 64` grid (`100 m/cell`, `10-minute` intervals).
- Switch layers (`Model / Incident State` → `Environmental Observations` → `Prediction Uncertainty`) and scrub the bottom timeline across checkpoints `Step 18 → Step 42` (`180m → 420m`).
- Quickly toggle `SCENARIO` selector to `steady` to prove zero broken routes (`core_reference/terrain.csv` deterministic CA), then return cleanly to `BLIND02` step `30`.

### `1:10 – 1:55` | 3. Digital Twin & AI Explainability (`/simulation` & `/intelligence`)
- On `/simulation`, scrub **Temporal Intelligence Lens** on one cell across all checkpoints (`T+180m` to `T+660m`), noting fast initial load (`12.65 kB` split chunk; optional lazy 3D Twin tab if asked).
- On `/intelligence`, highlight **`UNKNOWN DATA` (`1,465` cells)** alongside calibrated `+30m / +60m` probabilities and **base-rate watch threshold (`>=5%`)**. Click an active cell to inspect exact additive log-odds feature contributions in **`Why This Prediction?`**.

### `1:55 – 2:55` | 4. Core Differentiator: THE BLACKOUT Lab (`/blackout`)
- Walk left-to-right across the Three Panels on `BLIND02 Step 30` (`available_step <= cutoff_step`):
  1. **Panel A (`Measured`)**: Only packets received by Step 30, flagging **`35` multi-sensor conflict cells** in Amber (`max - min > 0.40`).
  2. **Panel B (`Model-estimated`)**: Toggle **`Confidence Lens: ON`** — show how unobserved blackout zones shade slate grey (`#66716B`), sensor conflicts flag red (`#DC493A`), and low-confidence guesses stand out in amber (`#EAB54D`).
  3. **Panel C (`Uncertainty & Gap`)**: Show the high-uncertainty unmonitored outer blackout ring (`Mean 0.477`), proving silent dark regions are NEVER reported as "safe zero risk."
- Click a specific cell (e.g., `C2015` or `C1248`) to walk judges through **Evidence Trail** (`packet_id`, `source_id`, `event_step -> available_step`, validation status).
- Switch to `CAL01` and click **`Reveal CAL01 Truth Gap`** (`MAE 0.0954`, `RMSE 0.172`) to prove blind truth stayed locked on `BLIND01/02`.

### `2:55 – 3:45` | 5. Stateful Resource Constraints & Paired Strategy Comparison (`/resources`, `/scenarios`)
- On `/resources`, point out `U1–U6` from `core_reference/resources.csv` with **live remaining capacity (`U4` reaches `0/6 DEPLETED` by Step 54)**, cooldown timers, and mandatory **Human Review Workflow** approval (research advisory only).
- On `/scenarios`, highlight **`core_reference/terrain.csv`** common-seed simulation (`A` Baseline vs `D` Optimised) and drag the **Difference Lens Slider**.

### `3:45 – 4:30` | 6. Scientific Evaluation, Calibration & Offline Proof (`/analytics`, `/data-lab`, `/reports`, `/settings`)
- On `/analytics`, show `CAL01` **fold-isolated LOCO-CV (`n = 20,480`)**:
  - `affected_now ROC-AUC = 0.969`, `PR-AUC = 0.940`, `ECE = 0.039`
  - Honestly explain **why rare spread targets (`4.4–8.3%`) score `F1 = 0.00 @ 0.50` while remaining well-calibrated (`ECE 0.002–0.028`)**, showing tuned `@0.05–0.10` watch F1 (`0.15–0.29`) and late wind-shift decay limits.
- Show `/data-lab` **Data Provenance Explorer** (`SHA-256`, `48` `-999` temp & `129` humidity sentinels nulled) and `/settings` **`WEBSOCKET Connected`** + **`Force Offline Demonstration Mode`** proof.

### `4:30 – 5:00` | 7. Honest Closing & Takeaways
- Export a CSV report on `/reports` (highlighting formula-injection safety), summarize our `Scientific Integrity` guarantees (strict causality, no fabricated metrics, research-only boundary), and open floor for Judge Q&A.

---

### Backup Demonstration Recording Checklist
1. Record a `1920×1080` single-take screen capture (`OBS` or Windows Xbox Game Bar `Win+Alt+R`) following timestamps `0:00–5:00` above, toggling **Wi-Fi OFF** on `/settings` cleanly at minute `4:05` to demonstrate local `@fontsource` + SQLite offline execution.
2. Save backup `.mp4` locally outside repo build bundles before final pitch.
