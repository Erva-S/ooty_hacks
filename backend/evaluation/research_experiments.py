"""Controlled ML optimization, explainability, A-E hybrid containment benchmark,
ablation study, model freezing, and measured PNG charts.

Usage (from repository root):
    python -m backend.evaluation.research_experiments
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from backend.evaluation.generated_scenarios import load_scenarios
from backend.evaluation.stress import ScenarioSession, check_constraints
from backend.models.explain import (
    calibration_bins,
    check_ood,
    compute_input_bounds,
    explain_logistic_prediction,
    permutation_importance,
)
from backend.models.predict import HybridEstimator
from backend.models.registry import register_numpy_model
from backend.models.train import NumpyLogisticRegression
from backend.models.train_external import preprocess_algerian
from backend.models.validate import classification_metrics
from backend.simulation.engine import Weather

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "artifacts" / "final_evaluation"
CHARTS_DIR = OUT_DIR / "charts"

BASE_WEATHER = ["temperature_c", "relative_humidity_pct", "wind_speed_m_s", "rain_mm"]
ENG_WEATHER = BASE_WEATHER + ["vpd_proxy", "dryness_wind", "rain_log1p", "has_rain"]


def _engineer_weather(rows: list[dict]) -> np.ndarray:
    out = []
    for r in rows:
        t = float(r["temperature_c"])
        rh = float(r["relative_humidity_pct"])
        ws = float(r["wind_speed_m_s"])
        rain = float(r["rain_mm"])
        dry = max(0.0, 1.0 - rh / 100.0)
        vpd = dry * np.exp(np.clip(0.06 * (t - 20.0), -2.0, 2.0))
        out.append([t, rh, ws, rain, vpd, dry * ws, float(np.log1p(max(0.0, rain))), 1.0 if rain > 0.0 else 0.0])
    return np.asarray(out, dtype=float)


def _extract_raw_weather(rows: list[dict]) -> np.ndarray:
    return np.asarray([[float(r[c]) for c in BASE_WEATHER] for r in rows], dtype=float)


def _best_f1_threshold(y_val: np.ndarray, p_val: np.ndarray) -> tuple[float, float]:
    best_t, best_f1 = 0.5, -1.0
    for t in np.linspace(0.2, 0.8, 61):
        f1 = classification_metrics(y_val, p_val, threshold=float(t))["f1"]
        if f1 > best_f1:
            best_f1 = f1
            best_t = float(t)
    return best_t, best_f1


class EngineeredIgnitionEstimator:
    """Offline weather-feature hybrid estimator with OOD safety check and inference timing."""

    def __init__(self, model: NumpyLogisticRegression, manifest: dict, bounds: dict, ml_weight: float = 0.3):
        self.model = model
        self.manifest = manifest
        self.bounds = bounds
        self.ml_weight = ml_weight
        self.inference_times_s: list[float] = []
        self.ood_fallbacks = 0

    def predict(self, engine) -> dict:
        t0 = time.perf_counter()
        w = engine.weather
        row = {
            "temperature_c": w.temperature_c,
            "relative_humidity_pct": w.relative_humidity_pct,
            "wind_speed_m_s": w.wind_speed_m_s,
            "rain_mm": 0.0,
        }
        x = _engineer_weather([row])
        ood = check_ood(x[0], ENG_WEATHER, self.bounds)
        if ood["recommended_action"] == "fallback_to_physics":
            self.ood_fallbacks += 1
            self.inference_times_s.append(time.perf_counter() - t0)
            raise ValueError(f"OOD input (max_z={ood['max_abs_z_score']}); falling back to physics")
        prob = float(self.model.predict_proba(x)[0, 1])
        susceptibility = np.clip(engine.fuel * (1.0 - engine.moisture), 0.0, 1.0)
        grid_p = np.clip(prob * susceptibility, 0.0, 1.0)
        self.inference_times_s.append(time.perf_counter() - t0)
        return {
            "kind": "trained_probability",
            "prediction_source": "trained_ml",
            "fallback_active": False,
            "model_id": self.manifest["model_id"],
            "model_version": self.manifest["version"],
            "confidence": float(abs(2.0 * prob - 1.0)),
            "provenance": self.manifest,
            "values": grid_p,
        }


def _run_ae_stress_benchmark(hybrid_est: EngineeredIgnitionEstimator, scenarios) -> dict:
    """Compare A (none), B (nearest), C (opt fixed), D (opt adaptive), E (ML-enhanced adaptive)."""
    rows = []
    for scenario in scenarios:
        for code in ("A", "B", "C", "D", "E"):
            strategy_code = "D" if code == "E" else code
            s = ScenarioSession(scenario, strategy_code)
            if code == "E":
                s.estimator = HybridEstimator(hybrid_est, ml_weight=0.3)
                s.last_risk = s.predict_risk()
            t0 = time.perf_counter()
            for _ in range(scenario.horizon_steps):
                s.step()
            wall = time.perf_counter() - t0
            m = s.metrics()
            rows.append({
                "scenario_id": scenario.scenario_id,
                "category": scenario.category,
                "strategy": code,
                "burned_area_ha": m["burned_area_ha"],
                "containment_time_s": m["containment_time_s"],
                "contained": m["contained"],
                "resource_consumption": m["resource_consumption"],
                "travel_distance_m": m["travel_distance_m"],
                "peak_fire_intensity": m["peak_fire_intensity"],
                "reassignments": m["reassignments"],
                "adaptation_response_latency_steps": float(np.mean(s.response_delays)) if s.response_delays else None,
                "constraint_violations": len(s.violations),
                "execution_time_s": wall,
            })

    summary = {}
    for code in ("A", "B", "C", "D", "E"):
        grp = [r for r in rows if r["strategy"] == code]
        ct = [r["containment_time_s"] for r in grp if r["containment_time_s"] is not None]
        lat = [r["adaptation_response_latency_steps"] for r in grp if r["adaptation_response_latency_steps"] is not None]
        summary[code] = {
            "runs": len(grp),
            "mean_burned_area_ha": float(np.mean([r["burned_area_ha"] for r in grp])),
            "mean_containment_time_s": float(np.mean(ct)) if ct else None,
            "contained_count": sum(r["contained"] for r in grp),
            "mean_resource_consumption": float(np.mean([r["resource_consumption"] for r in grp])),
            "mean_travel_distance_m": float(np.mean([r["travel_distance_m"] for r in grp])),
            "mean_execution_time_s": float(np.mean([r["execution_time_s"] for r in grp])),
            "mean_adaptation_latency_steps": float(np.mean(lat)) if lat else None,
            "constraint_violations": sum(r["constraint_violations"] for r in grp),
        }
    return {
        "summary_by_strategy": summary,
        "runs": rows,
        "ml_inference_calls": len(hybrid_est.inference_times_s),
        "ml_mean_inference_ms": float(np.mean(hybrid_est.inference_times_s) * 1000.0) if hybrid_est.inference_times_s else None,
        "ml_ood_fallbacks": hybrid_est.ood_fallbacks,
    }


def _generate_charts(comp: dict, y_test: np.ndarray, p_test: np.ndarray, cm: dict, perm_imp: dict, ae_summary: dict) -> list[str]:
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    paths = []

    # 1. Model comparison chart (validation & test ROC-AUC / F1 / Brier)
    fig, ax = plt.subplots(figsize=(8, 4.5))
    labels = list(comp.keys())
    x = np.arange(len(labels))
    w = 0.25
    ax.bar(x - w, [comp[k]["roc_auc"] for k in labels], w, label="ROC-AUC")
    ax.bar(x, [comp[k]["f1"] for k in labels], w, label="F1")
    ax.bar(x + w, [1.0 - comp[k]["brier_score"] for k in labels], w, label="1 - Brier")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=15, ha="right")
    ax.set_ylim(0, 1.08)
    ax.set_ylabel("Score (higher is better)")
    ax.set_title("Algerian Forest Fires — Model Optimization Comparison (Validation)")
    ax.legend()
    ax.grid(axis="y", alpha=0.3)
    p1 = CHARTS_DIR / "model_comparison.png"
    fig.tight_layout()
    fig.savefig(p1, dpi=140)
    plt.close(fig)
    paths.append(str(p1.relative_to(ROOT).as_posix()))

    # 2. PR Curve + Calibration diagram (untouched internal test)
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 4))
    order = np.argsort(-p_test)
    yt = y_test[order]
    tp = np.cumsum(yt == 1)
    fp = np.cumsum(yt == 0)
    prec = tp / np.maximum(tp + fp, 1)
    rec = tp / max(1, int(np.sum(yt == 1)))
    axes[0].plot(rec, prec, marker=".", color="#d95f02")
    axes[0].set_xlabel("Recall")
    axes[0].set_ylabel("Precision")
    axes[0].set_title("Precision-Recall Curve (Internal Test)")
    axes[0].set_xlim(0, 1.02)
    axes[0].set_ylim(0, 1.05)
    axes[0].grid(alpha=0.3)

    bins = calibration_bins(y_test, p_test, n_bins=5)
    axes[1].plot([0, 1], [0, 1], "--", color="gray", label="Perfect")
    if bins:
        axes[1].plot([b["mean_predicted"] for b in bins], [b["observed_rate"] for b in bins], "o-", color="#1b9e77", label="Frozen v2.0")
    axes[1].set_xlabel("Mean Predicted Probability")
    axes[1].set_ylabel("Observed Fire Rate")
    axes[1].set_title("Reliability Diagram (Internal Test)")
    axes[1].legend()
    axes[1].grid(alpha=0.3)
    p2 = CHARTS_DIR / "pr_curve_and_calibration.png"
    fig.tight_layout()
    fig.savefig(p2, dpi=140)
    plt.close(fig)
    paths.append(str(p2.relative_to(ROOT).as_posix()))

    # 3. Confusion Matrix + Permutation Importance
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 4))
    mat = np.array([[cm["tn"], cm["fp"]], [cm["fn"], cm["tp"]]])
    axes[0].imshow(mat, cmap="Blues")
    for (r, c), v in np.ndenumerate(mat):
        axes[0].text(c, r, str(v), ha="center", va="center", fontsize=14, fontweight="bold")
    axes[0].set_xticks([0, 1]); axes[0].set_xticklabels(["Pred 0", "Pred 1"])
    axes[0].set_yticks([0, 1]); axes[0].set_yticklabels(["True 0", "True 1"])
    axes[0].set_title("Confusion Matrix (Internal Test)")

    names = list(perm_imp.keys())
    drops = [perm_imp[n]["mean_drop"] for n in names]
    axes[1].barh(names[::-1], drops[::-1], color="#7570b3")
    axes[1].set_xlabel("Mean ROC-AUC Drop on Permutation")
    axes[1].set_title("Permutation Importance (Validation)")
    axes[1].grid(axis="x", alpha=0.3)
    p3 = CHARTS_DIR / "confusion_matrix_and_importance.png"
    fig.tight_layout()
    fig.savefig(p3, dpi=140)
    plt.close(fig)
    paths.append(str(p3.relative_to(ROOT).as_posix()))

    # 4. A-E Hybrid Containment Benchmark
    fig, axes = plt.subplots(1, 3, figsize=(11, 4))
    strats = ["A", "B", "C", "D", "E"]
    colors = ["#999999", "#377eb8", "#ff7f00", "#4daf4a", "#e41a1c"]
    axes[0].bar(strats, [ae_summary[s]["mean_burned_area_ha"] for s in strats], color=colors)
    axes[0].set_title("Mean Burned Area (ha)")
    axes[0].grid(axis="y", alpha=0.3)
    axes[1].bar(strats, [ae_summary[s]["mean_travel_distance_m"] for s in strats], color=colors)
    axes[1].set_title("Mean Travel Distance (m)")
    axes[1].grid(axis="y", alpha=0.3)
    axes[2].bar(strats, [ae_summary[s]["mean_resource_consumption"] for s in strats], color=colors)
    axes[2].set_title("Mean Resource Consumption")
    axes[2].grid(axis="y", alpha=0.3)
    fig.suptitle("Fireline A–E Stress Catalog Benchmark (12 Scenarios)")
    p4 = CHARTS_DIR / "hybrid_containment_benchmark.png"
    fig.tight_layout()
    fig.savefig(p4, dpi=140)
    plt.close(fig)
    paths.append(str(p4.relative_to(ROOT).as_posix()))
    return paths


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    alg_rows, alg_summary = preprocess_algerian()
    alg_sorted = sorted(alg_rows, key=lambda r: (r["date"], r["region"]))
    n = len(alg_sorted)
    t_end, v_end = int(0.70 * n), int(0.85 * n)
    tr_r, va_r, te_r = alg_sorted[:t_end], alg_sorted[t_end:v_end], alg_sorted[v_end:]
    y_tr = np.array([r["fire_label"] for r in tr_r], dtype=float)
    y_va = np.array([r["fire_label"] for r in va_r], dtype=float)
    y_te = np.array([r["fire_label"] for r in te_r], dtype=float)

    X_tr_raw, X_va_raw, X_te_raw = _extract_raw_weather(tr_r), _extract_raw_weather(va_r), _extract_raw_weather(te_r)
    X_tr_eng, X_va_eng, X_te_eng = _engineer_weather(tr_r), _engineer_weather(va_r), _engineer_weather(te_r)

    # Baseline v1.0 (unoptimized 4 weather features)
    m_base = NumpyLogisticRegression(lr=0.2, l2=0.01, max_iter=400, class_weight="balanced").fit(X_tr_raw, y_tr, seed=2026)
    base_val = classification_metrics(y_va, m_base.predict_proba(X_va_raw)[:, 1], threshold=0.5)

    # Controlled hyperparameter sweep on engineered features (val set ONLY)
    sweep = []
    best = None
    for l2 in (0.001, 0.01, 0.1, 1.0, 5.0):
        for cw in (None, "balanced"):
            m = NumpyLogisticRegression(lr=0.2, l2=l2, max_iter=500, class_weight=cw).fit(X_tr_eng, y_tr, seed=2026)
            p_va = m.predict_proba(X_va_eng)[:, 1]
            mv = classification_metrics(y_va, p_va, threshold=0.5)
            entry = {"l2": l2, "class_weight": cw, "val_roc_auc": mv["roc_auc"], "val_brier": mv["brier_score"], "val_f1": mv["f1"]}
            sweep.append(entry)
            key = (mv["roc_auc"], -mv["brier_score"], mv["f1"])
            if best is None or key > best[0]:
                best = (key, l2, cw, m, mv)

    _, best_l2, best_cw, best_model, best_val_uncal = best

    # Platt calibration fitted on validation set
    cal_model = NumpyLogisticRegression(lr=0.2, l2=best_l2, max_iter=500, class_weight=best_cw).fit(X_tr_eng, y_tr, seed=2026)
    cal_model.calibrate_platt(X_va_eng, y_va)
    p_va_cal = cal_model.predict_proba(X_va_eng)[:, 1]
    opt_thr, _ = _best_f1_threshold(y_va, p_va_cal)
    cal_val_05 = classification_metrics(y_va, p_va_cal, threshold=0.5)
    cal_val_opt = classification_metrics(y_va, p_va_cal, threshold=opt_thr)

    # Select calibrated engineered model for freezing & THEN evaluate untouched internal test
    p_te = cal_model.predict_proba(X_te_eng)[:, 1]
    test_05 = classification_metrics(y_te, p_te, threshold=0.5)
    test_opt = classification_metrics(y_te, p_te, threshold=opt_thr)

    # Cross-region spatial generalization
    bejaia = [r for r in alg_rows if r["region"] == "bejaia"]
    sba = [r for r in alg_rows if r["region"] == "sidi_bel_abbes"]
    spatial_v2 = {}
    for sname, tr_s, te_s in (("bejaia_to_sba", bejaia, sba), ("sba_to_bejaia", sba, bejaia)):
        ms = NumpyLogisticRegression(lr=0.2, l2=best_l2, max_iter=500, class_weight=best_cw).fit(
            _engineer_weather(tr_s), np.array([r["fire_label"] for r in tr_s], dtype=float), seed=2026
        )
        spatial_v2[sname] = classification_metrics(
            np.array([r["fire_label"] for r in te_s], dtype=float),
            ms.predict_proba(_engineer_weather(te_s))[:, 1],
            threshold=0.5,
        )

    # Explainability & OOD bounds
    bounds = compute_input_bounds(X_tr_eng, ENG_WEATHER)
    roc_fn = lambda y, p: classification_metrics(y, p)["roc_auc"] or 0.0
    perm_imp = permutation_importance(cal_model, X_va_eng, y_va, ENG_WEATHER, roc_fn, n_repeats=15, seed=2026)
    sample_explanation = explain_logistic_prediction(cal_model, X_te_eng[0], ENG_WEATHER, bounds)

    # Register & freeze v2.0.0
    reg = register_numpy_model(
        cal_model,
        model_id="algerian_ignition_weather_v2",
        version="2.0.0",
        task="ignition_probability",
        dataset_sha256=alg_summary["source_sha256"],
        feature_names=ENG_WEATHER,
        training_config={"algorithm": "logistic_regression", "l2": best_l2, "class_weight": best_cw, "calibrate": "platt", "frozen_threshold": opt_thr, "seed": 2026},
        validation_metrics=cal_val_opt,
        provenance="observed",
        feature_importance=cal_model.feature_importance(ENG_WEATHER),
    )

    frozen_manifest = {
        "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "model_id": reg.model_id,
        "version": reg.version,
        "artifact_file": f"artifacts/models/{reg.artifact_file}",
        "artifact_sha256": reg.artifact_sha256,
        "dataset_sha256": alg_summary["source_sha256"],
        "feature_names": ENG_WEATHER,
        "frozen_threshold": opt_thr,
        "training_config": reg.training_config,
        "input_distribution_bounds": bounds,
        "validation_metrics_at_opt_threshold": cal_val_opt,
        "internal_test_metrics_at_0_5": test_05,
        "internal_test_metrics_at_opt_threshold": test_opt,
    }
    (OUT_DIR / "frozen_model_manifest.json").write_text(json.dumps(frozen_manifest, indent=2, allow_nan=False) + "\n", encoding="utf-8")

    # Phase 5 & 6: A-E Hybrid Benchmark & Ablation on 12-scenario stress catalog
    scenarios, _ = load_scenarios(ROOT / "backend/data/fixtures/stress_catalog.json")
    hybrid_est = EngineeredIgnitionEstimator(cal_model, {"model_id": reg.model_id, "version": reg.version}, bounds)
    ae_bench = _run_ae_stress_benchmark(hybrid_est, scenarios)

    comp = {
        "v1_raw_base": base_val,
        "v2_eng_uncal": best_val_uncal,
        "v2_eng_platt_0.5": cal_val_05,
        "v2_eng_platt_opt": cal_val_opt,
    }
    chart_paths = _generate_charts(comp, y_te, p_te, test_opt["confusion_matrix"], perm_imp, ae_bench["summary_by_strategy"])

    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "provenance": "observed_uci_external_data_plus_synthetic_simulation_benchmark",
        "phase2_optimization": {
            "baseline_v1_val": base_val,
            "hyperparameter_sweep": sweep,
            "selected_l2": best_l2,
            "selected_class_weight": best_cw,
            "val_uncalibrated": best_val_uncal,
            "val_platt_0_5": cal_val_05,
            "val_platt_opt_threshold": cal_val_opt,
            "optimal_threshold_from_val": opt_thr,
            "internal_test_0_5": test_05,
            "internal_test_opt_threshold": test_opt,
            "spatial_cross_region_v2": spatial_v2,
        },
        "phase4_explainability": {
            "permutation_importance_val": perm_imp,
            "sample_internal_test_explanation": sample_explanation,
            "calibration_bins_internal_test": calibration_bins(y_te, p_te, n_bins=5),
        },
        "phase5_6_ae_hybrid_benchmark": ae_bench,
        "frozen_model_manifest_path": "artifacts/final_evaluation/frozen_model_manifest.json",
        "charts": chart_paths,
        "adaption_status": {
            "mcp_connected_in_antigravity": False,
            "generation_launched": False,
            "pending_pilot_credits": 5,
            "note": "No credit-consuming operation launched; awaiting MCP connection and user approval.",
        },
    }
    (OUT_DIR / "research_report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "report": "artifacts/final_evaluation/research_report.json",
        "charts": chart_paths,
        "v1_val_auc": base_val["roc_auc"],
        "v2_val_auc": cal_val_opt["roc_auc"],
        "v2_val_f1": cal_val_opt["f1"],
        "v2_val_brier": cal_val_opt["brier_score"],
        "opt_threshold": opt_thr,
        "test_05_auc": test_05["roc_auc"],
        "test_05_f1": test_05["f1"],
        "test_opt_f1": test_opt["f1"],
        "ml_mean_inference_ms": ae_bench["ml_mean_inference_ms"],
        "ml_ood_fallbacks": ae_bench["ml_ood_fallbacks"],
        "ae_summary": ae_bench["summary_by_strategy"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
