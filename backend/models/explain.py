"""Numerical explainability, permutation importance, sensitivity, and OOD checks.

Zero external dependencies. For logistic/linear models, standardized linear log-odds
contributions are mathematically exact additive feature attributions.
"""

from __future__ import annotations

import numpy as np


def compute_input_bounds(X_train: np.ndarray, feature_names: list[str]) -> dict[str, dict[str, float]]:
    arr = np.asarray(X_train, dtype=float)
    bounds: dict[str, dict[str, float]] = {}
    for i, name in enumerate(feature_names):
        col = arr[:, i]
        col = col[np.isfinite(col)]
        bounds[name] = {
            "min": float(col.min()),
            "max": float(col.max()),
            "mean": float(col.mean()),
            "std": float(col.std(ddof=0)) if len(col) > 1 else 1.0,
        }
    return bounds


def check_ood(x: np.ndarray, feature_names: list[str], bounds: dict[str, dict[str, float]], *, z_limit: float = 3.5) -> dict:
    """Flag features outside the training distribution or beyond z_limit standard deviations."""
    row = np.asarray(x, dtype=float).reshape(-1)
    out_of_range = []
    extreme_z = []
    max_z = 0.0
    for i, name in enumerate(feature_names):
        val = float(row[i])
        b = bounds.get(name)
        if not b:
            continue
        std = b["std"] if b["std"] > 1e-12 else 1.0
        z = abs((val - b["mean"]) / std)
        max_z = max(max_z, z)
        if val < b["min"] or val > b["max"]:
            out_of_range.append({"feature": name, "value": val, "train_min": b["min"], "train_max": b["max"]})
        if z > z_limit:
            extreme_z.append({"feature": name, "z_score": round(z, 3)})
    return {
        "is_ood": bool(out_of_range or extreme_z),
        "max_abs_z_score": round(max_z, 3),
        "out_of_range_features": out_of_range,
        "extreme_z_features": extreme_z,
        "recommended_action": "fallback_to_physics" if extreme_z else ("warn_extrapolation" if out_of_range else "in_distribution"),
    }


def explain_logistic_prediction(model, x: np.ndarray, feature_names: list[str], bounds: dict[str, dict[str, float]] | None = None) -> dict:
    """Exact additive log-odds contribution breakdown for one sample."""
    row = np.asarray(x, dtype=float).reshape(1, -1)
    xf = np.where(np.isfinite(row), row, model.medians)
    z = (xf[0] - model.mean) / model.std
    contribs = model.weights * z
    raw_logit = float(np.sum(contribs) + model.bias)
    cal_logit = float(model.cal_a * raw_logit + model.cal_b)
    prob = float(1.0 / (1.0 + np.exp(-np.clip(cal_logit, -40.0, 40.0))))
    items = sorted(
        [
            {"feature": name, "value": float(xf[0, i]), "z_score": float(z[i]), "log_odds_contribution": float(contribs[i])}
            for i, name in enumerate(feature_names)
        ],
        key=lambda d: abs(d["log_odds_contribution"]),
        reverse=True,
    )
    out = {
        "probability": prob,
        "raw_logit": raw_logit,
        "calibrated_logit": cal_logit,
        "bias": float(model.bias),
        "contributions": items,
        "top_risk_driver": items[0]["feature"] if items else None,
        "method": "exact_additive_log_odds_attribution",
    }
    if bounds is not None:
        out["ood_check"] = check_ood(xf[0], feature_names, bounds)
    return out


def permutation_importance(model, X: np.ndarray, y: np.ndarray, feature_names: list[str], metric_fn, *, n_repeats: int = 10, seed: int = 2026) -> dict[str, dict[str, float]]:
    """Deterministic permutation importance measuring mean drop in metric_fn(y, prob)."""
    rng = np.random.default_rng(seed)
    X_arr = np.asarray(X, dtype=float)
    y_arr = np.asarray(y, dtype=float).reshape(-1)
    base_score = float(metric_fn(y_arr, model.predict_proba(X_arr)[:, 1]))
    results: dict[str, dict[str, float]] = {}
    for j, name in enumerate(feature_names):
        drops = []
        for _ in range(n_repeats):
            Xp = X_arr.copy()
            Xp[:, j] = rng.permutation(Xp[:, j])
            score = float(metric_fn(y_arr, model.predict_proba(Xp)[:, 1]))
            drops.append(base_score - score)
        results[name] = {
            "mean_drop": float(np.mean(drops)),
            "std_drop": float(np.std(drops, ddof=1)) if n_repeats > 1 else 0.0,
        }
    return dict(sorted(results.items(), key=lambda kv: kv[1]["mean_drop"], reverse=True))


def calibration_bins(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 5) -> list[dict]:
    yt = np.asarray(y_true, dtype=float).reshape(-1)
    yp = np.asarray(y_prob, dtype=float).reshape(-1)
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    bins = []
    for i in range(n_bins):
        lo, hi = edges[i], edges[i + 1]
        mask = (yp >= lo) & (yp < hi if i < n_bins - 1 else yp <= hi)
        if np.any(mask):
            bins.append({
                "bin": f"[{lo:.1f}, {hi:.1f}]",
                "count": int(mask.sum()),
                "mean_predicted": float(yp[mask].mean()),
                "observed_rate": float(yt[mask].mean()),
            })
    return bins
