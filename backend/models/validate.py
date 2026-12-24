"""Scientific validation metrics for classification and regression wildfire tasks.

Pure NumPy implementation (zero extra dependencies).
Refuses inappropriate metrics for the target type and refuses unverified splits.
"""

from __future__ import annotations

import numpy as np


def _as_1d_finite(values, name: str) -> np.ndarray:
    arr = np.asarray(values, dtype=float).reshape(-1)
    if arr.size == 0 or not np.isfinite(arr).all():
        raise ValueError(f"{name} must be non-empty and finite")
    return arr


def _roc_auc_binary(y_true: np.ndarray, y_prob: np.ndarray) -> float | None:
    pos = y_true == 1
    neg = y_true == 0
    n_pos = int(pos.sum())
    n_neg = int(neg.sum())
    if n_pos == 0 or n_neg == 0:
        return None
    # Exact Mann-Whitney U with average ranks for ties
    order = np.argsort(y_prob, kind="mergesort")
    sorted_scores = y_prob[order]
    ranks = np.empty(len(sorted_scores), dtype=float)
    i = 0
    while i < len(sorted_scores):
        j = i
        while j + 1 < len(sorted_scores) and sorted_scores[j + 1] == sorted_scores[i]:
            j += 1
        avg_rank = 0.5 * (i + j) + 1.0
        ranks[i : j + 1] = avg_rank
        i = j + 1
    pos_ranks = ranks[pos[order]].sum()
    return float((pos_ranks - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg))


def _pr_auc_binary(y_true: np.ndarray, y_prob: np.ndarray) -> float | None:
    n_pos = int((y_true == 1).sum())
    if n_pos == 0 or n_pos == len(y_true):
        return None
    order = np.argsort(-y_prob, kind="mergesort")
    yt = y_true[order]
    tp = np.cumsum(yt == 1)
    fp = np.cumsum(yt == 0)
    precision = tp / np.maximum(tp + fp, 1)
    recall = tp / n_pos
    # Step-wise average precision
    recall_prev = np.concatenate(([0.0], recall[:-1]))
    return float(np.sum((recall - recall_prev) * precision))


def _expected_calibration_error(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> float:
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = max(1, len(y_true))
    for i in range(n_bins):
        lo, hi = bins[i], bins[i + 1]
        mask = (y_prob >= lo) & (y_prob <= hi if i == n_bins - 1 else y_prob < hi)
        cnt = int(mask.sum())
        if cnt > 0:
            ece += (cnt / n) * abs(float(y_true[mask].mean()) - float(y_prob[mask].mean()))
    return float(ece)


def classification_metrics(y_true, y_prob, *, threshold: float = 0.5) -> dict:
    yt = _as_1d_finite(y_true, "y_true")
    yp = _as_1d_finite(y_prob, "y_prob")
    if yt.shape != yp.shape:
        raise ValueError("y_true and y_prob must have equal length")
    if not set(np.unique(yt)).issubset({0.0, 1.0}):
        raise ValueError("Classification metrics require binary labels in {0, 1}")
    if ((yp < 0.0) | (yp > 1.0)).any():
        raise ValueError("y_prob must lie in [0, 1]")
    if not 0.0 <= threshold <= 1.0:
        raise ValueError("threshold must lie in [0, 1]")

    pred = (yp >= threshold).astype(int)
    y_int = yt.astype(int)
    tp = int(np.sum((pred == 1) & (y_int == 1)))
    fp = int(np.sum((pred == 1) & (y_int == 0)))
    tn = int(np.sum((pred == 0) & (y_int == 0)))
    fn = int(np.sum((pred == 0) & (y_int == 1)))
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0
    brier = float(np.mean((yp - yt) ** 2))
    yp_clip = np.clip(yp, 1e-7, 1.0 - 1e-7)
    log_loss = float(-np.mean(yt * np.log(yp_clip) + (1.0 - yt) * np.log(1.0 - yp_clip)))
    ece = _expected_calibration_error(yt, yp, n_bins=10)

    best_f1_summary = {"threshold": float(threshold), "precision": float(precision), "recall": float(recall), "f1": float(f1), "confusion_matrix": {"tp": tp, "fp": fp, "tn": tn, "fn": fn}}
    for cand in np.linspace(0.05, 0.90, 18):
        p_c = (yp >= cand).astype(int)
        c_tp = int(np.sum((p_c == 1) & (y_int == 1)))
        c_fp = int(np.sum((p_c == 1) & (y_int == 0)))
        c_tn = int(np.sum((p_c == 0) & (y_int == 0)))
        c_fn = int(np.sum((p_c == 0) & (y_int == 1)))
        c_pr = c_tp / (c_tp + c_fp) if (c_tp + c_fp) > 0 else 0.0
        c_rc = c_tp / (c_tp + c_fn) if (c_tp + c_fn) > 0 else 0.0
        c_f1 = 2 * c_pr * c_rc / (c_pr + c_rc) if (c_pr + c_rc) > 0 else 0.0
        if c_f1 > best_f1_summary["f1"]:
            best_f1_summary = {
                "threshold": round(float(cand), 2),
                "precision": round(float(c_pr), 4),
                "recall": round(float(c_rc), 4),
                "f1": round(float(c_f1), 4),
                "confusion_matrix": {"tp": c_tp, "fp": c_fp, "tn": c_tn, "fn": c_fn},
            }

    return {
        "task_type": "classification",
        "n": int(len(yt)),
        "prevalence": float(np.mean(yt)),
        "mean_predicted_prob": float(np.mean(yp)),
        "max_predicted_prob": float(np.max(yp)),
        "threshold": float(threshold),
        "precision": float(precision),
        "recall": float(recall),
        "f1": float(f1),
        "roc_auc": _roc_auc_binary(yt, yp),
        "pr_auc": _pr_auc_binary(yt, yp),
        "brier_score": brier,
        "log_loss": log_loss,
        "ece_10bin": ece,
        "confusion_matrix": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "best_f1_summary": best_f1_summary,
    }


def regression_metrics(y_true, y_pred) -> dict:
    yt = _as_1d_finite(y_true, "y_true")
    yp = _as_1d_finite(y_pred, "y_pred")
    if yt.shape != yp.shape:
        raise ValueError("y_true and y_pred must have equal length")
    err = yp - yt
    mae = float(np.mean(np.abs(err)))
    rmse = float(np.sqrt(np.mean(err ** 2)))
    ss_tot = float(np.sum((yt - np.mean(yt)) ** 2))
    r2 = float(1.0 - np.sum(err ** 2) / ss_tot) if ss_tot > 0 else None
    return {
        "task_type": "regression",
        "n": int(len(yt)),
        "mae": mae,
        "rmse": rmse,
        "r2": r2,
    }


def verify_split_disjointness(split_manifest: dict) -> None:
    indices = split_manifest.get("indices", {})
    train_s = set(indices.get("train", []))
    val_s = set(indices.get("validation", []))
    test_s = set(indices.get("test", []))
    if (train_s & val_s) or (train_s & test_s) or (val_s & test_s):
        raise ValueError("Data leakage detected: split partitions overlap")
    if not train_s or not val_s:
        raise ValueError("Split manifest requires non-empty train and validation partitions")


def validate(model=None, observations=None, split_manifest=None, *, task_type: str = "classification"):
    """Validate a trained model against untouched observations and a disjoint split manifest."""
    if model is None or observations is None or split_manifest is None:
        raise ValueError("A trained model, untouched observed validation data and split manifest are required")
    verify_split_disjointness(split_manifest)
    X_val, y_val = observations
    if task_type == "classification":
        probs = model.predict_proba(X_val)[:, 1]
        return classification_metrics(y_val, probs)
    if task_type == "regression":
        preds = model.predict(X_val)
        return regression_metrics(y_val, preds)
    raise ValueError(f"Unsupported task_type: {task_type!r}")
