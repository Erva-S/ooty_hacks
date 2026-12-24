# Remaining issues

## Resolved P1 & P2 blockers (since commit `b7bb845b9a`)
- Main Fireline backend, `/api/v1/*`, `benchmark.py`, `stress.py`, and `run_all.py` now default to official `core_reference/terrain.csv`, `weather.csv`, and `resources.csv` (`U1..U6`).
- Full 91-test backend pytest suite (`91 passed, 0 failed`), HTTP smoke test (`smoke.py`), 132-run multi-seed benchmark, and 48-run stress benchmark all pass (`0` constraint violations, `0` execution failures).
- Removed the remote ArcGIS tile URL and `onlineTiles` option; verified zero external network requests across all 11 routes and Force Offline mode.
- Fixed cooldown double-subtraction in `backend/blackout/engine.py` (`cooldown_ready_min`) and verified full 5-checkpoint sequential replay across `BLIND01` and `BLIND02` (`COOLDOWN`, capacity, speed, burnable/unique target checks).
- Split heavy visualization chunks via `React.lazy` and Vite/Rolldown `manualChunks` (`SimulationPage` reduced to `12.81 kB`, `Dashboard` to `22.76 kB`).
- Completed full 11-route Chromium verification (`steady` scenario switch, Evidence Trail, Confidence Lens, Reality Gap, resources `U1..U6`, Difference Lens, Recharts analytics, CSV/JSON exports, settings persistence) plus clean-env reproduction and backend RSS/latency profiling.

## Remaining external / inherent issues
- **P1 — Official sample submission schema unavailable**: Neither `PS1_1.pdf`, `PS1_THE_BLACKOUT_Participant_Release.pdf`, nor `PS1_THE_BLACKOUT_Wind_Shift_Datasets.zip` supplies a required submission filename or column schema sample (`F-17` PARTIAL until confirmed by organisers).
- **Inherent competition limits (not bugs)**:
  - Hidden ground truth for `BLIND01` and `BLIND02` is intentionally withheld externally (`B-01`, `B-02` PARTIAL).
  - Under calibrated posterior probabilities and class imbalance (1.8%–10.3% rare spread horizons), fixed thresholding at `0.50` yields low binary F1 (`0.0197` for `new_affected_3`, `0.0780` for `new_affected_6`) even while probability calibration (`Brier 0.0384 / 0.0649`) and ranking (`ROC-AUC 0.8624 / 0.8661`) hold (`F-07` PARTIAL).
- **Minor UI/setup notes**:
  - Mobile `390×844` has `0 px` document overflow, though `/blackout` inner sensor table and `/scenarios` 420px canvas box scroll horizontally inside their containers.
  - Cold environment setup without internet requires pre-cached wheels for `backend/requirements.txt`; documented core vs optional dependencies (`matplotlib`, `scikit-learn`) for Python 3.11–3.14 compatibility.
