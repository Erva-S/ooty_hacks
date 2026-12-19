from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from .gis import GRID_SIZE
from .preprocessing import PreprocessedBundle

FEATURE_NAMES = (
    "Fuel Dryness Index",
    "Terrain Slope",
    "Vegetation Density",
    "Moisture Deficit",
    "Ambient Temperature",
    "Humidity Deficit",
    "Wind Speed",
    "Historical Scar Prior",
)


@dataclass(frozen=True)
class TrainedRiskModel:
    weights: np.ndarray
    bias: float
    feat_mean: np.ndarray
    feat_std: np.ndarray
    validation: dict[str, Any]


def _sigmoid(z: np.ndarray) -> np.ndarray:
    z_clipped = np.clip(z, -30.0, 30.0)
    return 1.0 / (1.0 + np.exp(-z_clipped))


def _compute_roc_auc(y_true: np.ndarray, y_score: np.ndarray) -> float:
    pos = y_true == 1
    neg = y_true == 0
    n_pos = int(pos.sum())
    n_neg = int(neg.sum())
    if n_pos == 0 or n_neg == 0:
        return 0.5
    order = np.argsort(y_score)
    ranks = np.empty_like(order, dtype=np.float64)
    ranks[order] = np.arange(1, len(y_score) + 1, dtype=np.float64)
    sum_ranks_pos = float(ranks[pos].sum())
    auc = (sum_ranks_pos - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg)
    return round(float(np.clip(auc, 0.0, 1.0)), 4)


def _compute_pr_auc(y_true: np.ndarray, y_score: np.ndarray) -> float:
    n_pos = int((y_true == 1).sum())
    if n_pos == 0:
        return 0.0
    order = np.argsort(y_score)[::-1]
    y_sorted = y_true[order]
    tp_cum = np.cumsum(y_sorted == 1)
    precisions = tp_cum / np.arange(1, len(y_sorted) + 1)
    return round(float((precisions * (y_sorted == 1)).sum() / n_pos), 4)


def _extract_sample_features(bundle: PreprocessedBundle) -> tuple[np.ndarray, np.ndarray]:
    hs = bundle.historical_samples
    rr = hs["rows"]
    cc = hs["cols"]

    fdi = bundle.fuel_dryness_index[rr, cc]
    slope_n = np.clip(bundle.slope[rr, cc] / 40.0, 0.0, 1.5)
    veg = bundle.vegetation[rr, cc]
    moist_def = (100.0 - bundle.moisture[rr, cc]) / 100.0
    temp_n = (hs["temp_c"] - 15.0) / 30.0
    hum_def = (100.0 - hs["humidity_pct"]) / 100.0
    wind_n = hs["wind_kph"] / 45.0
    hist_p = bundle.hist_prior[rr, cc]

    x = np.column_stack([fdi, slope_n, veg, moist_def, temp_n, hum_def, wind_n, hist_p])
    y = hs["ignited"].astype(np.float64)
    return x, y


def train_and_validate_model(
    bundle: PreprocessedBundle, artifact_path: Path | None = None
) -> TrainedRiskModel:
    """
    Train an L2-regularized logistic ignition & spread model on cleaned historical wildfire samples
    and evaluate generalization on a deterministic held-out validation split.
    """
    x, y = _extract_sample_features(bundle)
    n_total = x.shape[0]
    rng = np.random.default_rng(42)
    perm = rng.permutation(n_total)
    split = int(n_total * 0.75)
    tr_idx, val_idx = perm[:split], perm[split:]

    x_tr, y_tr = x[tr_idx], y[tr_idx]
    x_val, y_val = x[val_idx], y[val_idx]

    feat_mean = x_tr.mean(axis=0)
    feat_std = np.maximum(x_tr.std(axis=0), 1e-6)
    x_tr_s = (x_tr - feat_mean) / feat_std
    x_val_s = (x_val - feat_mean) / feat_std

    weights = np.zeros(x.shape[1], dtype=np.float64)
    bias = 0.0
    lr = 0.25
    l2 = 0.02

    for _ in range(450):
        preds = _sigmoid(x_tr_s @ weights + bias)
        err = preds - y_tr
        grad_w = (x_tr_s.T @ err) / len(y_tr) + l2 * weights
        grad_b = float(err.mean())
        weights -= lr * grad_w
        bias -= lr * grad_b

    val_probs = _sigmoid(x_val_s @ weights + bias)
    val_pred = (val_probs >= 0.5).astype(int)
    y_val_int = y_val.astype(int)

    tp = int(((val_pred == 1) & (y_val_int == 1)).sum())
    fp = int(((val_pred == 1) & (y_val_int == 0)).sum())
    tn = int(((val_pred == 0) & (y_val_int == 0)).sum())
    fn = int(((val_pred == 0) & (y_val_int == 1)).sum())

    accuracy = round((tp + tn) / max(1, len(y_val_int)), 4)
    precision = round(tp / max(1, tp + fp), 4)
    recall = round(tp / max(1, tp + fn), 4)
    f1 = round(2 * precision * recall / max(1e-9, precision + recall), 4)
    brier = round(float(np.mean((val_probs - y_val) ** 2)), 4)
    roc_auc = _compute_roc_auc(y_val_int, val_probs)
    pr_auc = _compute_pr_auc(y_val_int, val_probs)

    abs_w = np.abs(weights)
    imp_pct = (abs_w / max(1e-9, float(abs_w.sum()))) * 100.0
    feature_importances = [
        {"feature": name, "importancePct": round(float(imp), 1)}
        for name, imp in sorted(
            zip(FEATURE_NAMES, imp_pct), key=lambda kv: kv[1], reverse=True
        )
    ]

    validation = {
        "modelName": "Fireline Logistic Ignition-Risk Ensemble v1.1",
        "trainSamples": int(len(y_tr)),
        "validationSamples": int(len(y_val_int)),
        "rocAuc": roc_auc,
        "prAuc": pr_auc,
        "accuracy": accuracy,
        "precision": precision,
        "recall": recall,
        "f1Score": f1,
        "brierScore": brier,
        "confusionMatrix": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "featureImportances": feature_importances,
    }

    if artifact_path is not None:
        artifact_path.parent.mkdir(parents=True, exist_ok=True)
        artifact_path.write_text(
            json.dumps(
                {
                    "weights": [round(float(v), 6) for v in weights],
                    "bias": round(float(bias), 6),
                    "featMean": [round(float(v), 6) for v in feat_mean],
                    "featStd": [round(float(v), 6) for v in feat_std],
                    "validation": validation,
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    return TrainedRiskModel(
        weights=weights,
        bias=bias,
        feat_mean=feat_mean,
        feat_std=feat_std,
        validation=validation,
    )


def predict_grid_probabilities(
    model: TrainedRiskModel,
    fdi: np.ndarray,
    slope: np.ndarray,
    vegetation: np.ndarray,
    moisture: np.ndarray,
    hist_prior: np.ndarray,
    temperature_c: float,
    humidity_pct: float,
    wind_kph: float,
) -> np.ndarray:
    """Predict calibrated ignition probability (0..1) across all 64x64 grid cells."""
    n = GRID_SIZE * GRID_SIZE
    x = np.column_stack(
        [
            fdi.ravel(),
            np.clip(slope.ravel() / 40.0, 0.0, 1.5),
            vegetation.ravel(),
            (100.0 - moisture.ravel()) / 100.0,
            np.full(n, (temperature_c - 15.0) / 30.0),
            np.full(n, (100.0 - humidity_pct) / 100.0),
            np.full(n, wind_kph / 45.0),
            hist_prior.ravel(),
        ]
    )
    x_s = (x - model.feat_mean) / model.feat_std
    probs = _sigmoid(x_s @ model.weights + model.bias)
    return probs.reshape((GRID_SIZE, GRID_SIZE))
