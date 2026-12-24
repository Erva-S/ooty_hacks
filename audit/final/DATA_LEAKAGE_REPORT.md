# Data leakage audit

## Findings

- Source reliability is calibrated independently within each CAL01 leave-one-checkpoint-out fold: `backend/blackout/run.py` passes only that fold's training cutoffs to `_calibrate_source_reliability`, then builds validation features with the fold-specific reliability map.
- The model's packet, weather, wind reconstruction and sensor feature paths filter on `available_step <= cutoff_step`; `event_step` is used for observation age and association.
- Regression coverage mutates future BLIND01 packet values and requires bit-identical predictions at step 30. This audit adds a test that mutates held-out CAL01 labels and requires fold reliability to stay identical.
- No blind scenario truth is loaded by the inference path or included in the forecast CSV. The archive contains calibration truth, checkpoints, sensor inputs and core reference tables.

## Remaining limits

This is a source and local-regression audit, not an independent evaluator certification. The full backend test result is recorded in `TEST_RESULTS.json`. Preprocessing leakage outside the Blackout module, clean-room isolation, and offline operation remain incompletely tested.

Additional independent limits: full backend suite was not completed, so source inspection and focused regression evidence do not certify all API/preprocessing paths. No restricted blind truth was accessed.
