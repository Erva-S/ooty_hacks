# BLACKOUT_COMPLIANCE.md — Deep Audit of Bonus Mission Requirements (V2)

Audited post-remediation against [PS1_THE_BLACKOUT_Participant_Release.pdf](file:///C:/Users/thumm/.gemini/antigravity/brain/fc702ef5-b00e-4775-befb-fbf2e607e963/.user_uploaded/media_1798112787499_42068103.pdf) and verified via `backend/tests/` + Chromium checks.

---

## 1. Strict Causality & Blind Isolation (`available_step <= cutoff_step`)

| Layer | Enforcement Location | Verification Evidence | Verdict |
|---|---|---|---|
| **Weather Reconstruction** | [engine.py](file:///d:/fireline/backend/blackout/engine.py#L130-L167) (`available_step <= cutoff_step`) | Verified on live `BLIND02` & full `run.py` pass (`available_step <= cutoff_step`). | **PASS** |
| **Thermal Feature Builder** | [engine.py](file:///d:/fireline/backend/blackout/engine.py#L225-L315) | `test_blackout_strict_causality_and_invariants` mutates future `available_step > 30` packets and asserts bit-for-bit equality across all probability matrices. | **PASS** |
| **Fold-Isolated Reliability** | [engine.py](file:///d:/fireline/backend/blackout/engine.py#L78-L98), [run.py](file:///d:/fireline/backend/blackout/run.py#L50-L75) | `_calibrate_source_reliability(allowed_cutoff_steps=train_cps)` ensures source weights never inspect held-out LOCO checkpoint truth. | **PASS** |
| **REST & Cell Evidence Trail** | [analytics_service.py](file:///d:/fireline/backend/app/services/analytics_service.py#L75-L135) | Lazy `observationsByCell(?cell_id=Cxxxx)` filters strictly `(scenario_id) & (available_step <= cutoff_step)`. | **PASS** |
| **Blind Ground-Truth Guard** | [data_service.py](file:///d:/fireline/backend/app/services/data_service.py#L167-L170), [analytics_service.py](file:///d:/fireline/backend/app/services/analytics_service.py#L240-L280) | `BLIND01`/`BLIND02` truth vectors strictly `None` on API and disabled behind toggle on `/blackout`. | **PASS** |

---

## 2. Partial, Delayed, Conflicting & Unreliable Observations (Fixed)

1. **Decoupled Epistemic vs Aleatoric Uncertainty**: [engine.py](file:///d:/fireline/backend/blackout/engine.py) combines Bernoulli variance `4*pb*(1-pb)` with causal sensor presence (`has_thermal_obs`), recency score, 5×5 neighborhood sensor density, and multi-source conflict magnification (`>= 0.85`). Unobserved burnable blackout sectors stay visibly high-uncertainty (`BLIND02 Step 30`: **`1,465` explicit `unknown` cells**, `mean_epistemic_gap = 0.4797`, `mean_uncertainty = 0.4773`), while known rock barriers are masked clean without inflating false ignorance.
2. **Weather Sentinel Cleaning Fixed**: [data.py](file:///d:/fireline/backend/blackout/data.py) now nulls `48` out-of-range/`-999` `temp_c` readings and `129` out-of-range/`-999`/`>100` `humidity_pct` readings, confirmed clean (`weather_packet_has_sentinel: false`) in live `/api/observations`.
3. **Stateful Resource Dispatch Fixed**: [engine.py](file:///d:/fireline/backend/blackout/engine.py) tracks sequential checkpoint state across `[18, 30, 42, 54, 66]` using `speed_m_per_min`, `capacity_cells`, and `cooldown_min` from `core_reference/resources.csv` (`U4` drops `6 -> 4 -> 2 -> 0 DEPLETED` at Step 54).
4. **Confidence Lens & Evidence Trail Polished**: Confidence Lens highlights unobserved grey (`#66716B`), conflicts red (`#DC493A`), and high-uncertainty amber (`#EAB54D`) across both Panels B and C; Cell Inspector labels `OBSERVED`, `CONFLICTING`, or `INSUFFICIENT DATA`.
