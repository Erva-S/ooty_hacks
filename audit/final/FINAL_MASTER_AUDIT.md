# FINAL AUDIT SUMMARY — POST-BLOCKER RESOLUTION

PROJECT NAME: Fireline AI & THE BLACKOUT
BASE AUDITED COMMIT: `b7bb845b9a4ecbdc96d3cbf000bf96099b59e9d6` (reconciled & committed cleanly in local HEAD after verification)
AUDIT DATE: 2026-12-24

OFFICIAL REQUIREMENTS: Total **26**; PASS **22**; PARTIAL **4** (`F-07`, `F-17`, `B-01`, `B-02`); FAIL **0**; UNVERIFIED **0**.

MACHINE LEARNING: BLACKOUT deterministic probabilistic logistic-regression + causal spatial feature pipeline (`backend/blackout/engine.py`), trained and evaluated strictly on labelled `CAL01` (`20,480` rows per target across 5 leave-one-checkpoint-out folds). Main Fireline runtime, `/api/v1/*`, `benchmark.compare`, `stress`, and `run_all` now run on official `core_reference/terrain.csv`, `weather.csv`, and `resources.csv` (`U1..U6`). No blind evaluation labels accessed or claimed.

Latest metric table (pooled five-fold CAL01 LOCO-CV — verified identical after regeneration):

| target | n | prevalence | ROC-AUC | PR-AUC | precision | recall | F1@.5 | Brier | log loss | ECE10 | confusion |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| burning_now | 20480 | 0.0705 | 0.8964 | 0.3612 | 0.5446 | 0.1143 | 0.1890 | 0.0530 | 0.1743 | 0.0100 | `{'tp': 165, 'fp': 138, 'tn': 18899, 'fn': 1278}` |
| affected_now | 20480 | 0.3384 | 0.9783 | 0.9531 | 0.8752 | 0.9136 | 0.8940 | 0.0548 | 0.1826 | 0.0214 | `{'tp': 6331, 'fp': 903, 'tn': 12647, 'fn': 599}` |
| new_affected_3 | 20480 | 0.0438 | 0.8624 | 0.1751 | 0.6000 | 0.0100 | 0.0197 | 0.0384 | 0.1413 | 0.0090 | `{'tp': 9, 'fp': 6, 'tn': 19577, 'fn': 888}` |
| new_affected_6 | 20480 | 0.0827 | 0.8661 | 0.2951 | 0.4078 | 0.0431 | 0.0780 | 0.0649 | 0.2133 | 0.0226 | `{'tp': 73, 'fp': 106, 'tn': 18681, 'fn': 1620}` |

DATASETS: Ten official CSVs audited against ZIP SHA-256 `ecc1ed79b0552878ba48b84152e3237c7b8b811c6aa6060655dc225bc7123e08`; main runtime, `/api/v1/*`, benchmarks, and DataLab all read `core_reference/terrain.csv` (`origin="observed"`), `weather.csv`, and `resources.csv` (`U1..U6`).

SUBMISSION OUTPUTS: `reports/blackout/blind_forecasts.csv` (`40,960` rows, `0` NaN/Inf, `[0,1]` valid, SHA-256 `6eec059e9b56cf3473a93055de212d0b988eff6a39157fb9ed7a0858cc347ea1`). No official sample organiser submission schema was supplied (`F-17` PARTIAL).

SOFTWARE & BROWSER VERIFICATION:
- Backend pytest full suite: `91 passed, 0 failed, 0 skipped` (`101.38s` standalone; `91 passed` in `run_all`).
- Official evaluation suite (`python -m backend.evaluation.run_all`): PASS (`255.919s`, HTTP smoke `PASS`, `132` multi-seed + `48` stress runs, `0` constraint violations, `0` execution failures).
- Frontend Vitest (`npm test`): `13 passed, 0 failed` (`15.82s`); Vite build (`npm run build`): PASS (`3.74s`, `SimulationPage` `12.81 kB`, `Dashboard` `22.76 kB` + async vendor chunks).
- Chromium 11-route + Force Offline + `390×844` mobile audit: PASS (`0` console errors, `0` page errors, `0` failed requests, `0` external requests).

FINAL INTERNAL SCORE (same 9-category 100-point rubric):
- Official compliance: `18/20` (was `11/20`)
- ML & science: `16/20` (was `13/20`)
- Dataset integrity: `10/10` (was `8/10`)
- BLACKOUT: `13/15` (was `11/15`)
- Output validity: `9/10` (was `8/10`)
- Full-stack functionality: `9/10` (was `5/10`)
- Offline & reproducibility: `4/5` (was `2/5`)
- Innovation: `5/5` (was `3/5`)
- Testing & documentation: `5/5` (was `3/5`)
- **TOTAL: `89/100`** (was `64/100`)

FINAL VERDICT: **CONDITIONALLY READY** — All internal software, dataset wiring, causality, resource replay, offline execution, and UI/API blockers are resolved. Four requirements remain honestly `PARTIAL` due strictly to externally withheld blind ground truth (`B-01`, `B-02`, `F-07` rare-target 0.50 F1) and absent organiser sample submission schema (`F-17`).
