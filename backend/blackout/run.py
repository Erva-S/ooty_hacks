"""Run complete THE BLACKOUT pipeline with honest Leave-One-Checkpoint-Out (LOCO) CV on CAL01
and strictly causal blind forecasts on BLIND01 & BLIND02 (40,960 rows).

Usage (from repository root):
    python -m backend.blackout.run
"""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from backend.blackout.data import load_blackout_bundle, rc_to_cell_id
from backend.blackout.engine import BlackoutModel
from backend.config import GRID_COLS, GRID_ROWS
from backend.models.train import NumpyLogisticRegression
from backend.models.validate import classification_metrics

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "reports" / "blackout"


def run_all(output_dir: Path = OUT_DIR) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    bundle = load_blackout_bundle()
    model = BlackoutModel(bundle)
    (output_dir / "data_audit.json").write_text(json.dumps(bundle.audit, indent=2) + "\n", encoding="utf-8")

    # 1. Run strict Leave-One-Checkpoint-Out CV with fold-isolated source reliability calibration
    truth_df = bundle.cal_truth
    cal_cps = sorted(bundle.checkpoints[bundle.checkpoints["scenario_id"] == "CAL01"]["cutoff_step"].astype(int).tolist())
    raw_feats, raw_meta = {}, {}
    targets: dict[int, dict[str, np.ndarray]] = {}
    target_map = {
        "burning_now": "p_burning_now",
        "affected_now": "p_affected_now",
        "new_affected_3": "p_new_30m",
        "new_affected_6": "p_new_60m",
    }
    for step in cal_cps:
        t_step = truth_df[(truth_df["scenario_id"] == "CAL01") & (truth_df["cutoff_step"] == step)].sort_values("cell_id")
        targets[step] = {k: t_step[k].to_numpy(dtype=float) for k in target_map}

    cal_results = []
    agg_true = {k: [] for k in target_map}
    agg_pred = {k: [] for k in target_map}

    for hold_step in cal_cps:
        train_cps = [s for s in cal_cps if s != hold_step]
        fold_rel = model._calibrate_source_reliability(allowed_cutoff_steps=train_cps)
        fold_feats = {}
        for s in cal_cps:
            X_s, meta_s = model.build_features("CAL01", s, source_reliability_override=fold_rel)
            fold_feats[s] = X_s
            if s == hold_step:
                raw_meta[s] = meta_s
                raw_feats[s] = X_s
        X_tr = np.vstack([fold_feats[s] for s in train_cps])
        fold_models = {}
        for k in target_map:
            y_tr = np.concatenate([targets[s][k] for s in train_cps])
            fold_models[k] = NumpyLogisticRegression(lr=0.2, l2=0.05, max_iter=500, class_weight=None).fit(
                X_tr, y_tr, seed=2026
            )
        X_va = fold_feats[hold_step]
        meta = raw_meta[hold_step]
        preds = model.predict_from_features(X_va, fold_models, scenario_id="CAL01")
        step_metrics = {}
        for t_col, p_key in target_map.items():
            yt = targets[hold_step][t_col]
            yp = preds[p_key].reshape(-1)
            agg_true[t_col].append(yt)
            agg_pred[t_col].append(yp)
            step_metrics[t_col] = classification_metrics(yt, yp, threshold=0.5)
        cal_results.append({
            "held_out_cutoff_step": hold_step,
            "fold_source_reliability": fold_rel,
            "causal_thermal_packets": meta["causal_thermal_packets"],
            "observed_cells_count": meta["observed_cells_count"],
            "sensor_conflicts_detected": meta["sensor_conflicts_detected"],
            "wind_estimate": meta["wind_estimate"],
            "metrics": step_metrics,
        })

    # Cache full CAL01 features after LOCO finishes so blind training uses clean full CAL01 reliability
    for step in cal_cps:
        model.cal_feature_cache[step] = model.build_features("CAL01", step)

    pooled_metrics = {
        t_col: classification_metrics(np.concatenate(agg_true[t_col]), np.concatenate(agg_pred[t_col]), threshold=0.5)
        for t_col in target_map
    }
    cal_report = {
        "scenario_id": "CAL01",
        "validation_scheme": "leave_one_checkpoint_out_cv",
        "source_reliability_calibrated_on_cal01": model.source_reliability,
        "pooled_loco_cv_metrics": pooled_metrics,
        "per_checkpoint": cal_results,
    }
    (output_dir / "cal01_evaluation.json").write_text(json.dumps(cal_report, indent=2, allow_nan=False) + "\n", encoding="utf-8")

    # 2. Fit final models on all 5 CAL01 checkpoints for BLIND01 & BLIND02 inference
    model.fit_cal01_models()

    blind_csv = output_dir / "blind_forecasts.csv"
    dispatch_plans = {}
    blind_stats = {}
    rows_written = 0
    with blind_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["scenario_id", "cutoff_step", "cell_id", "p_burning_now", "p_affected_now", "p_new_30m", "p_new_60m", "uncertainty"])
        for sid in ("BLIND01", "BLIND02"):
            cps = sorted(bundle.checkpoints[bundle.checkpoints["scenario_id"] == sid]["cutoff_step"].astype(int).tolist())
            dispatch_plans[sid] = {}
            blind_stats[sid] = []
            for step in cps:
                out = model.reconstruct_and_forecast(sid, step)
                pb = out["p_burning_now"].reshape(-1)
                pa = out["p_affected_now"].reshape(-1)
                p3 = out["p_new_30m"].reshape(-1)
                p6 = out["p_new_60m"].reshape(-1)
                unc = out["uncertainty"].reshape(-1)
                for idx in range(GRID_ROWS * GRID_COLS):
                    r, c = divmod(idx, GRID_COLS)
                    writer.writerow([
                        sid, step, rc_to_cell_id(r, c),
                        round(float(pb[idx]), 5),
                        round(float(pa[idx]), 5),
                        round(float(p3[idx]), 5),
                        round(float(p6[idx]), 5),
                        round(float(unc[idx]), 5),
                    ])
                    rows_written += 1
                dispatch_plans[sid][str(step)] = out["dispatch_plan"]
                blind_stats[sid].append({
                    "cutoff_step": step,
                    "causal_thermal_packets": out["causal_thermal_packets"],
                    "observed_cells_count": out["observed_cells_count"],
                    "sensor_conflicts_detected": out["sensor_conflicts_detected"],
                    "wind_estimate": out["wind_estimate"],
                    "expected_burning_cells": round(float(pb.sum()), 2),
                    "expected_affected_cells": round(float(pa.sum()), 2),
                    "expected_new_30m_cells": round(float(p3.sum()), 2),
                    "expected_new_60m_cells": round(float(p6.sum()), 2),
                })

    (output_dir / "blind_dispatch_plans.json").write_text(json.dumps(dispatch_plans, indent=2) + "\n", encoding="utf-8")

    summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "bonus_mission": "THE BLACKOUT — Resilient Wildfire Intelligence Under Partial Observability",
        "validation_scheme": "leave_one_checkpoint_out_cv on CAL01",
        "causality_enforced": "available_step <= cutoff_step strictly asserted at every checkpoint",
        "source_reliability": model.source_reliability,
        "cal01_loco_roc_auc": {k: v["roc_auc"] for k, v in pooled_metrics.items()},
        "cal01_loco_pr_auc": {k: v["pr_auc"] for k, v in pooled_metrics.items()},
        "cal01_loco_brier": {k: v["brier_score"] for k, v in pooled_metrics.items()},
        "cal01_loco_f1": {k: v["f1"] for k, v in pooled_metrics.items()},
        "blind_forecasts_file": str(blind_csv.relative_to(ROOT).as_posix()),
        "blind_forecast_rows_written": rows_written,
        "blind_scenario_summaries": blind_stats,
        "data_audit_summary": bundle.audit,
    }
    (output_dir / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return summary


def main() -> int:
    summary = run_all()
    print(json.dumps({
        "source_reliability": summary["source_reliability"],
        "cal01_loco_roc_auc": summary["cal01_loco_roc_auc"],
        "cal01_loco_pr_auc": summary["cal01_loco_pr_auc"],
        "cal01_loco_brier": summary["cal01_loco_brier"],
        "cal01_loco_f1": summary["cal01_loco_f1"],
        "blind_forecast_rows_written": summary["blind_forecast_rows_written"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
