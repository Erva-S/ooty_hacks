# MODEL_VALIDATION.md — Scientific Model Verification & Calibration Audit (V2.1 · `bayes-2.0.0`)

Verified directly from regenerated `CAL01` fold-isolated Leave-One-Checkpoint-Out Cross-Validation (`n = 20,480` cell-steps across `[18, 30, 42, 54, 66]`) using [blackout/run.py](file:///d:/fireline/backend/blackout/run.py) and [cal01_evaluation.json](file:///d:/fireline/reports/blackout/cal01_evaluation.json).

---

## 1. Scientific Upgrades Verified (`blackout-causal-bayes-2.0.0`)
- **Fixed North-Up Wind Coordinate Sign Bug (`backend/blackout/engine.py`)**: Aligned `_edge_probs` `w_vec` with `core_reference/terrain.csv` (`C0000 -> y_m=0`, `C4032 -> y_m=6300`, i.e., `[+cos(to_rad), +sin(to_rad)]`), reversing a prior North-South inversion that degraded Step 66 `burning_now` ROC-AUC to `0.4631`.
- **Outlier-Filtered Weather Estimation**: `estimate_wind` filters station speed glitches around the causal median before circular recency weighting (`max_age = 2.0`).
- **Causal Fire-State Assimilation & 42-Feature Representation**: Expanded `CHECKPOINT_FEATURE_NAMES` to `42` domain features incorporating short-horizon recency (`therm_vrec`), cooling-drop detection (`therm_cool_signal`, `confirmed_burned_out` separating dead interiors from active flames), high-confidence recent flame masks (`therm_high_conf_burn`), assimilated `+30m/+60m` CA rollouts, and 1-hop downwind propagation exposure (`upwind_active_exposure`, `upwind_frontier_hazard`).
- **Bayes Conditional Probability Decomposition + Nesterov Optimization**: Fits $P(\text{burning} \mid \text{affected}=1)$ and $P(\text{new}_h \mid \text{affected}=0)$ separately using Nesterov-accelerated L2 cross-entropy minimization (`optimizer="nesterov"`), preserving $P(\text{burning}) \le P(\text{affected})$ and avoiding wasted capacity on burned-out cells.
- **Leakage-Free LOCO-CV & Epistemic Blackout Isolation**: `_calibrate_source_reliability(allowed_cutoff_steps=train_cps)` fits strictly inside training checkpoints per fold, while epistemic blackout gaps (`1,465` burnable unobserved cells on `BLIND02 Step 30`) remain tagged `unknown`.

---

## 2. Quantitative Comparison: Old Baseline vs Upgraded `bayes-2.0.0` (`CAL01` LOCO-CV, $n = 20{,}480$)

| Target | Prevalence | Previous ROC / PR-AUC | **Updated ROC-AUC** | **Updated PR-AUC** | **Brier** | **Log Loss** | **10-Bin ECE** | **F1 @0.50** | **Best F1 (@Threshold)** |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **`affected_now`** | `33.84%` | `0.9689` / `0.9395` | **0.9783** | **0.9531** | **0.0548** | **0.1826** | **0.0214** | **0.8940** | `0.8940` (`@0.50`, `P=0.875 R=0.914`) |
| **`burning_now`** | `7.05%` | `0.7706` / `0.1779` | **0.8964** | **0.3612** | **0.0530** | **0.1743** | **0.0100** | **0.1890** | `0.4101` (`@0.20`, `P=0.298 R=0.656`) |
| **`new_affected_3`** | `4.38%` | `0.7493` / `0.0821` | **0.8624** | **0.1751** | **0.0384** | **0.1413** | **0.0090** | **0.0197** | `0.2573` (`@0.10`, `P=0.164 R=0.603`) |
| **`new_affected_6`** | `8.27%` | `0.7770` / `0.1674` | **0.8661** | **0.2951** | **0.0649** | **0.2133** | **0.0226** | **0.0780** | `0.3886` (`@0.15`, `P=0.270 R=0.694`) |

### Step 66 Wind-Shift Recovery
- `burning_now` Step 66 `ROC-AUC`: `0.4631` → **`0.8283`** (`PR-AUC 0.1084 → 0.3200`)
- `new_affected_3` Step 66 `ROC-AUC`: `0.4810` → **`0.8083`** (`PR-AUC 0.0514 → 0.1899`)
- `new_affected_6` Step 66 `ROC-AUC`: `0.6396` → **`0.8522`** (`PR-AUC 0.1302 → 0.3227`)

### Confusion Matrices (`threshold = 0.50` / Overall Binary Accuracy @ `0.50`)
- `affected_now @ 0.50`: `TP=6,331`, `FP=903`, `TN=12,647`, `FN=599` (**`92.67%` accuracy**)
- `burning_now @ 0.50`: `TP=165`, `FP=138`, `TN=18,899`, `FN=1,278` (`93.09%` accuracy; `@0.20`: `TP=946, FP=2,225, TN=16,812, FN=497`)
- `new_affected_3 @ 0.50`: `TP=9`, `FP=6`, `TN=19,577`, `FN=888` (`95.64%` accuracy; `@0.10`: `TP=541, FP=2,767, TN=16,816, FN=356`)
- `new_affected_6 @ 0.50`: `TP=73`, `FP=106`, `TN=18,681`, `FN=1,620` (`91.57%` accuracy; `@0.15`: `TP=1,175, FP=3,179, TN=15,608, FN=518`)

---

## 3. Why Literal "100% Accuracy" Is Mathematically Impossible Under THE BLACKOUT
Reporting `100%` accuracy on causal blackout forecasting would be scientifically false unless future evaluation truth were leaked or overfit. Three hard physical/information limits bound achievable causal accuracy:
1. **Unobserved Sensor Blackouts**: Across `CAL01` checkpoints, **`15.8%–33.9%`** of actively burning cells and **`15.7%–35.5%`** of `+30m` new ignitions have **zero causal thermal observations (`available_step <= cutoff_step`)** at decision time (`66.1%` coverage at Step 66).
2. **Noisy Cross-Sensor Measurements & Stochastic CA Ignition**: Thermal readings on actively burning vs recently burned vs unburned cells overlap probabilistically (`aff=0` mean `0.204 ± 0.229` vs `burn=1` mean `0.763 ± 0.217`), and wildfire CA cell-to-cell spread includes stochastic ignition draws.
3. **Unforeseen Future Wind Shifts**: By official causal rules (`available_step <= cutoff_step`), future meteorological shifts occurring *after* `cutoff_step` (over the next `30–60` minutes) cannot be observed before they happen (`Step 54–66`).
