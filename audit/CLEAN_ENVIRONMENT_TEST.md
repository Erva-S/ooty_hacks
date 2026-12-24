# Clean environment test

Status: UNVERIFIED. The existing local virtual environment was used. No fresh environment was created, and dependency installation was not repeated. The README documents Python 3.11+, while the active backend virtual environment is Python 3.14.2. The checkout includes large local artifacts and an official Blackout archive, but a clean-machine transfer test has not been run.

Observed local commands and outcomes are in `TEST_RESULTS.json`. Absolute local paths are not required by the backend's default data path, which resolves relative to `backend/blackout/data.py`; this still needs verification from a fresh checkout.
