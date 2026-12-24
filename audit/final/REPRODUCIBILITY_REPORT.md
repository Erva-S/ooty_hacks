# Reproducibility report

- Commit: `b7bb845b9a4ecbdc96d3cbf000bf96099b59e9d6`.
- Python used by this audit: `3.14.2` on `Windows-11-10.0.26300-SP0`.
- Official Blackout archive SHA-256: `ecc1ed79b0552878ba48b84152e3237c7b8b811c6aa6060655dc225bc7123e08`. Extracted CSV bytes match archive members: `True`. User Downloads copy hash matches: `True`.
- Benchmark command: `python -m backend.blackout.run`; two identical runs were compared. Numerical summary identical: `True`; forecast CSV SHA-256 identical: `True`; rerun elapsed `44.7` seconds.
- The model uses deterministic seed `2026` in the native logistic regression fit. Summary JSON has a generated timestamp, so whole-file hashes vary even when numerical outputs agree.

Clean-environment dependency installation and fresh-checkout execution remain unverified.
