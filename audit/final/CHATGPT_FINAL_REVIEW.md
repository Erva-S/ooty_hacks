# CHATGPT FINAL REVIEW

PROJECT NAME: Fireline AI & THE BLACKOUT
CURRENT COMMIT HASH: `b7bb845b9a4ecbdc96d3cbf000bf96099b59e9d6` (working tree has uncommitted changes: True)
AUDIT DATE: 2026-12-19 (workspace date)

OFFICIAL REQUIREMENTS: Total 26; Passed 8; Failed 0; Partial 18; Unverified 0.

ORIGINAL 55-ITEM CHECKLIST: Previous 39/55 reported; current item-level mapping unavailable, so current total and percentage are UNVERIFIED.

MACHINE LEARNING: BLACKOUT deterministic probabilistic feature model, implemented in `backend/blackout/engine.py`; training CAL01; evaluation CAL01 leave-one-checkpoint-out (20,480 rows per target). The main Fireline runtime uses a synthetic fixture. No blind accuracy claim.

Latest metric table (pooled five-fold CAL01):

| target | n | prevalence | ROC-AUC | PR-AUC | precision | recall | F1@.5 | Brier | log loss | ECE10 | confusion |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| burning_now | 20480 | 0.0705 | 0.8964 | 0.3612 | 0.5446 | 0.1143 | 0.1890 | 0.0530 | 0.1743 | 0.0100 | {'tp': 165, 'fp': 138, 'tn': 18899, 'fn': 1278} |
| affected_now | 20480 | 0.3384 | 0.9783 | 0.9531 | 0.8752 | 0.9136 | 0.8940 | 0.0548 | 0.1826 | 0.0214 | {'tp': 6331, 'fp': 903, 'tn': 12647, 'fn': 599} |
| new_affected_3 | 20480 | 0.0438 | 0.8624 | 0.1751 | 0.6000 | 0.0100 | 0.0197 | 0.0384 | 0.1413 | 0.0090 | {'tp': 9, 'fp': 6, 'tn': 19577, 'fn': 888} |
| new_affected_6 | 20480 | 0.0827 | 0.8661 | 0.2951 | 0.4078 | 0.0431 | 0.0780 | 0.0649 | 0.2133 | 0.0226 | {'tp': 73, 'fp': 106, 'tn': 18681, 'fn': 1620} |

DATASETS: Ten official extracted CSVs available and hash-audited; ZIP SHA-256 `ecc1ed79b0552878ba48b84152e3237c7b8b811c6aa6060655dc225bc7123e08`. Duplicate and missing counts in `DATASET_AUDIT.json`; domain invalids in source data audit. Official terrain has 4,096 unique cells after duplicate handling. Main Fireline API still uses the synthetic fixture.

SUBMISSION OUTPUTS: `reports/blackout/blind_forecasts.csv`; expected/actual 40,960 rows; documented invariant validation PASS; official schema UNVERIFIED.

BLACKOUT: delayed availability filtered by available_step; conflict/unknown handling exists in source; full Evidence Trail browser verification incomplete.

SOFTWARE TESTS: Frontend 13 pass/0 fail; build passes. Focused backend 3 pass/0 fail/1 deselected. Full backend and long API test UNVERIFIED. Browser comprehensive tests not completed.

OFFLINE EXECUTION: UNVERIFIED; remote imagery URL exists.

PERFORMANCE: benchmark rerun 44.7 seconds (existing evidence); largest frontend chunk 1,980,230 bytes minified / 527,790 gzip. API latency, memory, map FPS, startup/load timings not measured.

RESOURCE COMPLIANCE: PARTIAL; six official units and unique targets checked; full transition replay not performed.

FINAL INTERNAL SCORE: Official compliance 11/20; ML/science 13/20; dataset 8/10; BLACKOUT 11/15; output 8/10; full-stack 5/10; offline/reproducibility 2/5; innovation 3/5; testing/docs 3/5. TOTAL 64/100.

PREVIOUS RUBRIC COMPARISON: Previous 76.5/100 reported; cannot independently recalculate or compare because category-level evidence is unavailable.

CRITICAL BLOCKERS: main runtime official-dataset integration incomplete; full backend/API suite incomplete; official submission schema unavailable; offline/clean-room/browser full audit unverified.

FINAL VERDICT: **NOT READY** under the requested rule that a critical requirement gap overrides numerical score.

This report is based on the local repository and prior recorded command evidence; it does not certify the live deployment or organisers' private evaluator. See neighboring audit files for details.

Research references and their narrow relevance are documented in ML_MODEL_AUDIT.md.
