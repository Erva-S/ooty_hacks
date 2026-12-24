# Data quality report

## Integrity and schema

The official archive is present at `backend/data/raw/official/PS1_THE_BLACKOUT_Wind_Shift_Datasets.zip`; SHA-256 and extracted member hashes are in `DATA_QUALITY_REPORT.json`. All ten extracted CSV members match their archive bytes. The complete observed column dictionary is copied to `audit/evaluation/DATA_DICTIONARY.md`; row/schema/null/duplicate and preprocessing summaries are in the linked JSON and `reports/blackout/data_audit.json`.

Terrain has 4,186 source rows and 4,096 unique cell IDs after 90 duplicates. Coordinates span 0–6300m by 100m over 64×64. Terrain contains mixed metre/foot elevation and fuel sentinels; preprocessing converts/imputes as recorded. Thermal and weather packet cleaning handles unit differences, duplicates, nulls and invalid/sentinel values. Missing observation must remain unknown evidence, not safe evidence.

## Runtime provenance finding

The earlier blanket claim that the main runtime defaults to the synthetic grid is too broad. `backend/runtime.py` attempts `OfficialTerrainLoader` when the official terrain file exists, and `backend/main.py` initial singleton enables official weather and resources. However, `/api/simulation/start` creates a new `Session` without those flags; terrain still auto-loads official, while weather/resources use request/default logic rather than the official baselines. Platform service fallback paths also need route-specific checking. Therefore core-data integration is PARTIAL, not a complete mismatch and not a universal PASS. Original files were not modified.

## Provenance and scientific limits

The Blackout official archive is a synthetic benchmark. External datasets in processed/external are isolated references and are not reported as Blackout training truth. Blind scenario truth was not used.
