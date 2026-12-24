# MODEL_VALIDATION.md — Scientific Model Verification & Calibration Audit (V2)

Verified directly from updated `CAL01` fold-isolated Leave-One-Checkpoint-Out Cross-Validation (`n = 20,480` cell-steps across `[18, 30, 42, 54, 66]`) using [blackout/run.py](file:///d:/fireline/backend/blackout/run.py) and [cal01_evaluation.json](file:///d:/fireline/reports/blackout/cal01_evaluation.json).

---

## 1. Model Upgrades Verified
- Added explicit binary missingness indicator (`has_thermal_obs`) to `CHECKPOINT_FEATURE_NAMES` (`21` features) alongside continuous recent/historical thermal and physics rollout planes (*Josse et al. 2019/2024*, *Rubin 1976*).
- Lowered forward rollout wind recency decay (`max_age=2.5`) inside `_physics_prior` to weight the newest arrived causal wind packets more accurately during wind shifts.
- Isolated `_calibrate_source_reliability(allowed_cutoff_steps=train_cps)` inside every LOCO training fold (`cal_cps \ {hold_step}`) to eliminate residual pooled correlation leakage.
- Decoupled epistemic blackout uncertainty (`unobs_gap`, conflict override `>= 0.85`) from aleatoric `4p(1-p)` variance.

---

## 2. Quantitative Validation Results (`CAL01` Fold-Isolated LOCO-CV, $n = 20{,}480$)

| Target | Prevalence | Mean Prob | Max Prob | ROC-AUC | PR-AUC | Brier | Log Loss | 10-Bin ECE | F1 @0.50 | Best F1 (@Threshold) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **`affected_now`** | `33.84%` | `0.3345` | `1.0000` | **0.9689** | **0.9395** | `0.0694` | `0.2323` | `0.0393` | **0.8518** | `0.8598` (`@0.40`, `P=0.817 R=0.908`) |
| **`burning_now`** | `7.05%` | `0.0726` | `0.3081` | `0.7706` | `0.1779` | `0.0614` | `0.2202` | **0.0081** | `0.0000` | `0.2261` (`@0.10`, `P=0.136 R=0.678`) |
| **`new_affected_3`** | `4.38%` | `0.0448` | `0.1601` | `0.7493` | `0.0821` | `0.0408` | `0.1640` | **0.0023** | `0.0000` | `0.1541` (`@0.05`, `P=0.085 R=0.866`) |
| **`new_affected_6`** | `8.27%` | `0.0822` | `0.3800` | `0.7770` | `0.1674` | `0.0717` | `0.2513` | `0.0283` | `0.0000` | `0.2898` (`@0.10`, `P=0.184 R=0.676`) |

### Confusion Matrices (`threshold = 0.50` vs Best F1 Operating Point)
- `affected_now @ 0.50`: `TP=5,853`, `FP=959`, `TN=12,591`, `FN=1,077` (`@0.40`: `TP=6,290, FP=1,411, TN=12,139, FN=640`)
- `burning_now @ 0.50`: `TP=0`, `FP=0`, `TN=19,037`, `FN=1,443` (`@0.10`: `TP=978, FP=6,229, TN=12,808, FN=465`)
- `new_affected_3 @ 0.50`: `TP=0`, `FP=0`, `TN=19,583`, `FN=897` (`@0.05`: `TP=777, FP=8,413, TN=11,170, FN=120`)
- `new_affected_6 @ 0.50`: `TP=0`, `FP=0`, `TN=18,787`, `FN=1,693` (`@0.10`: `TP=1,144, FP=5,059, TN=13,728, FN=549`)

---

## 3. Clear Statistical Explanation for Technical Judges
Why are `burning_now`, `+30m`, and `+60m` `F1` equal to `0.000` at threshold `0.50` even though `ROC-AUC` is `0.75–0.78` and `ECE` is `< 3%`?
1. **Proper Probability Calibration**: Unweighted logistic regression minimizes cross-entropy (`Log Loss`), forcing average predicted risk to match the empirical rare base rate (`mean_pred = 0.0448 ≈ prevalence = 0.0438` on `+30m`). Because spread across any frontier annulus is diffuse under noisy observations, individual cells peak at `0.16–0.38`.
2. **Threshold Mismatch (`0.50`)**: Cutting well-calibrated rare probabilities (`max = 0.16`) at `0.50` predicts zero positives (`F1 = 0`).
3. **Honest Resolution**: Instead of inflating weights (`class_weight='balanced'`) to push rare scores falsely above `50%` (which ruins probability calibration / ECE), **FIRELINE AI reports BOTH raw calibrated scores (`ECE`, `Brier`, `Log Loss`) AND cost/F1-tuned watch thresholds (`@0.05–0.10`)** (`IntelligencePage` highlights `1,108` watch cells on `BLIND02 Step 30` alongside `PR-AUC` / `Tuned F1` on `/analytics`).
4. **Known Boundary**: Late `CAL01` wind shifts (Step 66) remain difficult for linear decision boundaries trained on only 5 `CAL01` snapshots; blind forecasts on `BLIND01`/`BLIND02` remain research estimates because ground truth is withheld.
