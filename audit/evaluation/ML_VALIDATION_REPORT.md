# ML validation report

The local BLACKOUT pipeline uses `backend/blackout/engine.py` and `backend/blackout/run.py`. It uses native NumPy logistic regression (`backend/models/train.py`), a physics-prior transition head plus four CAL01 probabilistic target heads. Configuration is `lr=0.25`, `l2=1e-2`, `max_iter=500`, `class_weight=None`, seed `2026`; conditional heads estimate P(affected), P(burning|affected), and P(new horizon|not affected). The prior is fit on `historical_transitions.csv`; target heads are trained on CAL01 training folds. Feature names are in `CHECKPOINT_FEATURE_NAMES` in engine.py. No serialized fitted estimator was confirmed. The local BLACKOUT pipeline uses its reported evaluation is CAL01 leave-one-checkpoint-out, 5 checkpoints × 4096 cells = 20,480 examples per target. The pipeline performs source reliability calibration per training fold. The stored output was inspected; this follow-up did not rerun it. No blind truth was accessed. ROC-AUC is ranking discrimination, not classification accuracy.

| Target | n | prevalence | ROC-AUC | PR-AUC | precision@.5 | recall@.5 | F1@.5 | Brier | log loss | ECE10 | confusion TP/FP/TN/FN |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `burning_now` | 20480 | 0.0705 | 0.8964 | 0.3612 | 0.5446 | 0.1143 | 0.1890 | 0.0530 | 0.1743 | 0.0100 | {'tp': 165, 'fp': 138, 'tn': 18899, 'fn': 1278} |
| `affected_now` | 20480 | 0.3384 | 0.9783 | 0.9531 | 0.8752 | 0.9136 | 0.8940 | 0.0548 | 0.1826 | 0.0214 | {'tp': 6331, 'fp': 903, 'tn': 12647, 'fn': 599} |
| `new_affected_3` | 20480 | 0.0438 | 0.8624 | 0.1751 | 0.6000 | 0.0100 | 0.0197 | 0.0384 | 0.1413 | 0.0090 | {'tp': 9, 'fp': 6, 'tn': 19577, 'fn': 888} |
| `new_affected_6` | 20480 | 0.0827 | 0.8661 | 0.2951 | 0.4078 | 0.0431 | 0.0780 | 0.0649 | 0.2133 | 0.0226 | {'tp': 73, 'fp': 106, 'tn': 18681, 'fn': 1620} |

The +30m and +60m targets have low prevalence (4.38% and 8.27%) and very low fixed-threshold recall (1.00%, 4.31%). That explains much of their low F1 at 0.50, while also exposing an important operational weakness. Threshold-specific best-F1 values are not substitutes for the documented 0.50 evaluation. Existing source report and model artifact assumptions need fresh clean-environment reproduction.
