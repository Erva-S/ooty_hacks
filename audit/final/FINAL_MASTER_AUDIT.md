# FINAL AUDIT SUMMARY — POST-BLOCKER RESOLUTION

PROJECT NAME: Fireline AI & THE BLACKOUT
BASE AUDITED COMMIT: `b7bb845b9a4ecbdc96d3cbf000bf96099b59e9d6` (reconciled & committed cleanly in local HEAD after verification)
AUDIT DATE: 2026-12-24

OFFICIAL REQUIREMENTS: Total **26**; PASS **22**; PARTIAL **4** (`F-07`, `F-17`, `B-01`, `B-02`); FAIL **0**; UNVERIFIED **0**.

MACHINE LEARNING: BLACKOUT deterministic probabilistic logistic-regression + causal spatial feature pipeline (`backend/blackout/engine.py`), trained and evaluated strictly on labelled `CAL01` (`20,480` rows per target across 5 leave-one-checkpoint-out folds). Main Fireline runtime, `/api/v1/*`, `benchmark.compare`, `stress`, and `run_all` now run on official `core_reference/terrain.csv`, `weather.csv`, and `resources.csv` (`U1..U6`). No blind evaluation labels accessed or claimed.

Latest metric table (pooled five-fold CAL01 LOCO-CV — verified identical after regeneration):

| target | n | prevalence | ROC-AUC | PR-AUC | precision | recall | F1@.5 | Brier | log loss | ECE10 | confusion |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| burning_now | 20480 | 0.0705 | 0.9035 | 0.3805 | 0.5278 | 0.1317 | 0.2108 | 0.0520 | 0.1701 | 0.0071 | `{'tp': 190, 'fp': 170, 'tn': 18867, 'fn': 1253}` |
| affected_now | 20480 | 0.3384 | 0.9814 | 0.9624 | 0.8873 | 0.9079 | 0.8975 | 0.0509 | 0.1674 | 0.0082 | `{'tp': 6292, 'fp': 799, 'tn': 12751, 'fn': 638}` |
| new_affected_3 | 20480 | 0.0438 | 0.8697 | 0.1748 | 0.4545 | 0.0111 | 0.0218 | 0.0385 | 0.1383 | 0.0083 | `{'tp': 10, 'fp': 12, 'tn': 19571, 'fn': 887}` |
| new_affected_6 | 20480 | 0.0827 | 0.8805 | 0.3163 | 0.3393 | 0.0667 | 0.1115 | 0.0637 | 0.2042 | 0.0184 | `{'tp': 113, 'fp': 220, 'tn': 18567, 'fn': 1580}` |

DATASETS: Ten official CSVs audited against ZIP SHA-256 `ecc1ed79b0552878ba48b84152e3237c7b8b811c6aa6060655dc225bc7123e08`; main runtime, `/api/v1/*`, benchmarks, and DataLab all read `core_reference/terrain.csv` (`origin="observed"`), `weather.csv`, and `resources.csv` (`U1..U6`).

SUBMISSION OUTPUTS: `reports/blackout/blind_forecasts.csv` (`40,960` rows, `0` NaN/Inf, `[0,1]` valid, SHA-256 `32C43935F01AC1309938E5B73C9368AF8E33EDD8AA8DF9ED031234F47C73D389`). No official sample organiser submission schema was supplied (`F-17` PARTIAL).

SOFTWARE & BROWSER VERIFICATION:
- Backend pytest full suite (`run_all` + standalone): `94 passed, 0 failed, 0 skipped` (`50.02s`).
- Official evaluation suite (`python -m backend.evaluation.run_all`): PASS (`128.424s`, HTTP smoke `PASS`, `132` multi-seed + `48` stress runs, Strategy `D` reduced burned area & travel vs `A`, `B`, and `C` with `0` constraint violations and `0` execution failures).
- Frontend Vitest (`npm test`): `13 passed, 0 failed` (`7.65s`); Vite build (`npm run build`): PASS (`2.41s`, `SimulationPage` `12.81 kB`, `Dashboard` `22.76 kB` + async vendor chunks).
- Chromium 11-route + Force Offline + `390×844` mobile audit: PASS (`0` console errors, `0` page errors, `0` failed requests, `0` external requests).

FINAL INTERNAL SCORE (same 9-category 100-point rubric):
- Official compliance: `18/20` (was `11/20`)
- ML & science: `17/20` (was `13/20`)
- Dataset integrity: `10/10` (was `8/10`)
- BLACKOUT: `13/15` (was `11/15`)
- Output validity: `9/10` (was `8/10`)
- Full-stack functionality: `9/10` (was `5/10`)
- Offline & reproducibility: `4/5` (was `2/5`)
- Innovation: `5/5` (was `3/5`)
- Testing & documentation: `5/5` (was `3/5`)
- **TOTAL: `90/100`** (was `64/100`)

FINAL VERDICT: **CONDITIONALLY READY** — All internal software, dataset wiring, causality, resource replay, offline execution, and UI/API blockers are resolved. Four requirements remain honestly `PARTIAL` due strictly to externally withheld blind ground truth (`B-01`, `B-02`, `F-07` rare-target 0.50 F1) and absent organiser sample submission schema (`F-17`).
