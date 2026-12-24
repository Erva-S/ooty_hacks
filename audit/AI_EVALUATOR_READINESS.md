# Fireline AI & The Blackout — evaluator readiness

## Readiness assessments

- Official mandatory requirements: **PARTIAL**. The Blackout file and forecast requirements are substantially evidenced; the main Fireline runtime still loads a synthetic fixture instead of the supplied core datasets.
- Scientific and numerical output validity: **PARTIAL**. All 40,960 blind forecast rows pass finite/range/key/category checks. CAL01 validation shows useful ranking on all four targets, while the two rare new-area targets have low F1 at the fixed 0.50 threshold. No blind accuracy claim is made.
- Software reliability and package completeness: **UNVERIFIED** pending backend test completion, clean environment and offline checks. Frontend tests and production build passed.

## Critical findings

1. The tracked root pipeline already calibrates source reliability independently per LOCO training fold. This audit added a regression test that mutates held-out CAL01 labels and verifies the fold reliability is unchanged.
2. Core Fireline backend endpoints use `SyntheticFixtureLoader`; the supplied official core terrain/resources/weather tables are used by the separate Blackout pipeline only.
3. Dispatch tracks unit capacity, cooldown state, and ETA. This audit verifies emitted assignment flags and unique targets but does not replay every operational rule across all checkpoint transitions.
4. Frontend code has an external ArcGIS tile URL. Offline core execution was not tested with network disabled.
5. No official example submission-output schema appears in the supplied dataset archive or PDFs; schema compliance beyond the documented forecast categories is UNVERIFIED.

## Evidence context

The deployed URL supplied by the user is https://fireguard-fireline.vercel.app. Direct inspection was unavailable through the web tool, so deployed content and network behavior remain UNVERIFIED.

- Commit: `b7bb845b9a4ecbdc96d3cbf000bf96099b59e9d6`
- Blackout archive SHA-256: `ecc1ed79b0552878ba48b84152e3237c7b8b811c6aa6060655dc225bc7123e08`
- Required blind rows from supplied checkpoint list: `40960`; actual: `40960`.
- Current CAL01 LOCO ROC-AUC: `{'burning_now': 0.896366, 'affected_now': 0.978329, 'new_affected_3': 0.862375, 'new_affected_6': 0.866145}`.
- Current CAL01 LOCO PR-AUC: `{'burning_now': 0.36123, 'affected_now': 0.953076, 'new_affected_3': 0.17514, 'new_affected_6': 0.295054}`.
- Current CAL01 LOCO Brier: `{'burning_now': 0.053044, 'affected_now': 0.054831, 'new_affected_3': 0.03839, 'new_affected_6': 0.064878}`.
- Current CAL01 LOCO F1 at 0.50: `{'burning_now': 0.189003, 'affected_now': 0.893957, 'new_affected_3': 0.019737, 'new_affected_6': 0.077991}`.

See the JSON files in this directory for machine-readable checks, dataset details, leakage analysis, output validation, metrics, test results, environment evidence, performance, resource status and manifest.
