"""Configurable offline training infrastructure for Fireline.

Supports native NumPy baselines (Logistic Regression, Ridge Regression) with zero
extra dependencies, plus optional adapters for scikit-learn (Random Forest,
Histogram Gradient Boosting) and XGBoost when installed.

Refuses synthetic training by default. Software-testing fixtures require explicit
allow_synthetic_smoke_test=True and are tagged provenance='synthetic_software_test'.
"""

from __future__ import annotations

import importlib.util
from typing import Any

import numpy as np

from backend.models.validate import classification_metrics, regression_metrics, verify_split_disjointness

VALID_TASKS = ("ignition_probability", "propagation_risk", "regional_vulnerability", "fire_front_forecast")


def _sigmoid(z: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(z, -40.0, 40.0)))


def _impute_and_standardize(
    X_train: np.ndarray, X_other: np.ndarray | None = None
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray | None]:
    medians = np.nanmedian(X_train, axis=0)
    medians = np.where(np.isfinite(medians), medians, 0.0)
    Xt = np.where(np.isfinite(X_train), X_train, medians)
    mean = Xt.mean(axis=0)
    std = Xt.std(axis=0)
    std = np.where(std > 1e-12, std, 1.0)
    Xt_s = (Xt - mean) / std
    Xo_s = None
    if X_other is not None:
        Xo = np.where(np.isfinite(X_other), X_other, medians)
        Xo_s = (Xo - mean) / std
    return Xt_s, medians, np.vstack([mean, std]), Xo_s


class NumpyLogisticRegression:
    """L2-regularized binary logistic regression with median imputation & z-score scaling."""

    task_type = "classification"
    classes_ = np.array([0, 1])

    def __init__(self, *, lr: float = 0.2, l2: float = 1e-2, max_iter: int = 300, class_weight: str | None = "balanced", optimizer: str = "gd"):
        self.lr = lr
        self.l2 = l2
        self.max_iter = max_iter
        self.class_weight = class_weight
        self.optimizer = optimizer
        self.weights: np.ndarray | None = None
        self.bias: float = 0.0
        self.medians: np.ndarray | None = None
        self.mean: np.ndarray | None = None
        self.std: np.ndarray | None = None
        self.cal_a: float = 1.0
        self.cal_b: float = 0.0

    def fit(self, X: np.ndarray, y: np.ndarray, *, seed: int = 2026) -> "NumpyLogisticRegression":
        _ = np.random.default_rng(seed)  # deterministic reserved seed
        X_arr = np.asarray(X, dtype=float)
        y_arr = np.asarray(y, dtype=float).reshape(-1)
        if not set(np.unique(y_arr)).issubset({0.0, 1.0}):
            raise ValueError("Logistic regression requires binary targets in {0, 1}")
        Xs, medians, stats, _ = _impute_and_standardize(X_arr)
        self.medians, self.mean, self.std = medians, stats[0], stats[1]
        n, d = Xs.shape
        w = np.zeros(d, dtype=float)
        p0 = float(np.clip(y_arr.mean(), 1e-4, 1.0 - 1e-4))
        b = float(np.log(p0 / (1.0 - p0))) if self.optimizer == "nesterov" else 0.0
        sample_w = np.ones(n, dtype=float)
        if self.class_weight == "balanced":
            n_pos = float(np.sum(y_arr == 1.0))
            n_neg = float(np.sum(y_arr == 0.0))
            if n_pos > 0 and n_neg > 0:
                sample_w = np.where(y_arr == 1.0, n / (2.0 * n_pos), n / (2.0 * n_neg))
        if self.optimizer == "nesterov":
            vw = np.zeros(d, dtype=float)
            vb = 0.0
            mu = 0.85
            for _ in range(self.max_iter):
                w_look = w + mu * vw
                b_look = b + mu * vb
                p = _sigmoid(Xs @ w_look + b_look)
                diff = (p - y_arr) * sample_w
                grad_w = (Xs.T @ diff) / n + self.l2 * w_look
                grad_b = float(np.mean(diff))
                vw = mu * vw - self.lr * grad_w
                vb = mu * vb - self.lr * grad_b
                w += vw
                b += vb
        else:
            for _ in range(self.max_iter):
                p = _sigmoid(Xs @ w + b)
                diff = (p - y_arr) * sample_w
                grad_w = (Xs.T @ diff) / n + self.l2 * w
                grad_b = float(np.mean(diff))
                w -= self.lr * grad_w
                b -= self.lr * grad_b
        self.weights, self.bias = w, b
        return self

    def calibrate_platt(self, X_val: np.ndarray, y_val: np.ndarray, steps: int = 100, lr: float = 0.1) -> None:
        raw_logits = self._logits(X_val)
        y_arr = np.asarray(y_val, dtype=float).reshape(-1)
        a, b = 1.0, 0.0
        n = max(1, len(y_arr))
        for _ in range(steps):
            p = _sigmoid(a * raw_logits + b)
            diff = p - y_arr
            a -= lr * float(np.dot(diff, raw_logits) / n)
            b -= lr * float(np.mean(diff))
        self.cal_a, self.cal_b = a, b

    def _logits(self, X: np.ndarray) -> np.ndarray:
        X_arr = np.asarray(X, dtype=float)
        Xf = np.where(np.isfinite(X_arr), X_arr, self.medians)
        Xs = (Xf - self.mean) / self.std
        return Xs @ self.weights + self.bias

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        p1 = _sigmoid(self.cal_a * self._logits(X) + self.cal_b)
        return np.column_stack([1.0 - p1, p1])

    def predict(self, X: np.ndarray, threshold: float = 0.5) -> np.ndarray:
        return (self.predict_proba(X)[:, 1] >= threshold).astype(int)

    def feature_importance(self, feature_names: list[str]) -> dict[str, float]:
        if self.weights is None:
            return {}
        raw = np.abs(self.weights)
        total = float(raw.sum())
        norm = raw / total if total > 0 else raw
        return {name: float(val) for name, val in zip(feature_names, norm)}

    def get_state(self) -> dict[str, np.ndarray]:
        return {
            "weights": self.weights,
            "bias": np.array([self.bias]),
            "medians": self.medians,
            "mean": self.mean,
            "std": self.std,
            "cal": np.array([self.cal_a, self.cal_b]),
        }

    @classmethod
    def from_state(cls, state: dict[str, np.ndarray]) -> "NumpyLogisticRegression":
        obj = cls()
        obj.weights = state["weights"]
        obj.bias = float(state["bias"][0])
        obj.medians = state["medians"]
        obj.mean = state["mean"]
        obj.std = state["std"]
        if "cal" in state:
            obj.cal_a, obj.cal_b = float(state["cal"][0]), float(state["cal"][1])
        return obj


class FastHistGBDT:
    """Deterministic pure-NumPy histogrammed gradient boosted trees over baseline logits."""

    def __init__(self, n_trees: int = 20, lr: float = 0.10, max_depth: int = 3, min_leaf: int = 60, l2: float = 20.0, n_bins: int = 10):
        self.n_trees = n_trees
        self.lr = lr
        self.max_depth = max_depth
        self.min_leaf = min_leaf
        self.l2 = l2
        self.n_bins = n_bins
        self.edges: list[np.ndarray] = []
        self.trees: list[tuple] = []

    def _quantize_t(self, X: np.ndarray) -> np.ndarray:
        n_rows, n_feat = X.shape
        Qt = np.zeros((n_feat, n_rows), dtype=np.uint8)
        for f, e in enumerate(self.edges):
            if len(e):
                Qt[f] = np.searchsorted(e, np.nan_to_num(X[:, f], nan=0.0), side="right")
        return Qt

    def fit(self, X: np.ndarray, y: np.ndarray, init_logits: np.ndarray) -> "FastHistGBDT":
        self.edges = [
            np.unique(np.quantile(X[np.isfinite(X[:, f]), f], np.linspace(0.06, 0.94, self.n_bins - 1)))
            if np.isfinite(X[:, f]).any()
            else np.array([])
            for f in range(X.shape[1])
        ]
        Qt = self._quantize_t(X)
        Xt = np.ascontiguousarray(np.nan_to_num(X, nan=0.0).T, dtype=np.float32)
        active_feats = [f for f in range(X.shape[1]) if len(self.edges[f]) > 0]
        logits = np.asarray(init_logits, dtype=float).copy()
        self.trees = []
        n_rows = X.shape[0]

        def build(idx: np.ndarray, grad: np.ndarray, hess: np.ndarray, depth: int) -> tuple:
            G = float(grad[idx].sum())
            H = float(hess[idx].sum())
            if depth >= self.max_depth or len(idx) < 2 * self.min_leaf or H < 1e-6:
                return ("leaf", float(-G / (H + self.l2)))
            parent = (G * G) / (H + self.l2)
            best_gain, best_f, best_b = 1e-7, -1, -1
            g_sub = grad[idx]
            h_sub = hess[idx]
            n_sub = len(idx)
            for f in active_feats:
                nb = len(self.edges[f]) + 1
                q_sub = Qt[f, idx]
                c_cum = np.cumsum(np.bincount(q_sub, minlength=nb)[:-1])
                valid = (c_cum >= self.min_leaf) & ((n_sub - c_cum) >= self.min_leaf)
                if not valid.any():
                    continue
                g_cum = np.cumsum(np.bincount(q_sub, weights=g_sub, minlength=nb)[:-1])
                h_cum = np.cumsum(np.bincount(q_sub, weights=h_sub, minlength=nb)[:-1])
                gain = np.where(
                    valid,
                    (g_cum * g_cum) / (h_cum + self.l2) + ((G - g_cum) ** 2) / ((H - h_cum) + self.l2) - parent,
                    -1.0,
                )
                b_idx = int(np.argmax(gain))
                if gain[b_idx] > best_gain:
                    best_gain, best_f, best_b = float(gain[b_idx]), f, b_idx
            if best_f < 0:
                return ("leaf", float(-G / (H + self.l2)))
            m_left = Qt[best_f, idx] <= best_b
            return (
                "node",
                best_f,
                float(self.edges[best_f][best_b]),
                build(idx[m_left], grad, hess, depth + 1),
                build(idx[~m_left], grad, hess, depth + 1),
            )

        def apply_t(tree: tuple, idx_all: np.ndarray) -> np.ndarray:
            out = np.empty(len(idx_all), dtype=float)

            def walk(node: tuple, ids: np.ndarray) -> None:
                if node[0] == "leaf":
                    out[ids] = node[1]
                    return
                _, f, thr, lc, rc = node
                m_l = Xt[f, ids] <= thr
                walk(lc, ids[m_l])
                walk(rc, ids[~m_l])

            walk(tree, idx_all)
            return out

        all_idx = np.arange(n_rows)
        for _ in range(self.n_trees):
            p = _sigmoid(logits)
            tr = build(all_idx, p - y, np.maximum(p * (1.0 - p), 1e-4), 0)
            if tr[0] == "leaf" and abs(tr[1]) < 1e-6:
                break
            logits += self.lr * apply_t(tr, all_idx)
            self.trees.append(tr)
        del Qt, Xt
        return self

    def predict_delta(self, X: np.ndarray) -> np.ndarray:
        delta = np.zeros(len(X), dtype=float)
        if not self.trees:
            return delta
        all_idx = np.arange(len(X))
        for tr in self.trees:
            out = np.empty(len(X), dtype=float)

            def walk(node: tuple, ids: np.ndarray) -> None:
                if node[0] == "leaf":
                    out[ids] = node[1]
                    return
                _, f, thr, lc, rc = node
                col = X[ids, f]
                m_l = np.where(np.isfinite(col), col, 0.0) <= thr
                walk(lc, ids[m_l])
                walk(rc, ids[~m_l])

            walk(tr, all_idx)
            delta += self.lr * out
        return delta


class NumpyRidgeRegression:
    """Closed-form L2 linear regression baseline for continuous targets."""

    task_type = "regression"

    def __init__(self, *, l2: float = 1.0):
        self.l2 = l2
        self.weights: np.ndarray | None = None
        self.bias: float = 0.0
        self.medians: np.ndarray | None = None
        self.mean: np.ndarray | None = None
        self.std: np.ndarray | None = None

    def fit(self, X: np.ndarray, y: np.ndarray, *, seed: int = 2026) -> "NumpyRidgeRegression":
        _ = seed
        X_arr = np.asarray(X, dtype=float)
        y_arr = np.asarray(y, dtype=float).reshape(-1)
        Xs, medians, stats, _ = _impute_and_standardize(X_arr)
        self.medians, self.mean, self.std = medians, stats[0], stats[1]
        self.bias = float(np.mean(y_arr))
        d = Xs.shape[1]
        self.weights = np.linalg.solve(Xs.T @ Xs + self.l2 * np.eye(d), Xs.T @ (y_arr - self.bias))
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        X_arr = np.asarray(X, dtype=float)
        Xf = np.where(np.isfinite(X_arr), X_arr, self.medians)
        Xs = (Xf - self.mean) / self.std
        return Xs @ self.weights + self.bias

    def feature_importance(self, feature_names: list[str]) -> dict[str, float]:
        if self.weights is None:
            return {}
        raw = np.abs(self.weights)
        total = float(raw.sum())
        norm = raw / total if total > 0 else raw
        return {name: float(val) for name, val in zip(feature_names, norm)}

    def get_state(self) -> dict[str, np.ndarray]:
        return {"weights": self.weights, "bias": np.array([self.bias]), "medians": self.medians, "mean": self.mean, "std": self.std}

    @classmethod
    def from_state(cls, state: dict[str, np.ndarray]) -> "NumpyRidgeRegression":
        obj = cls()
        obj.weights = state["weights"]
        obj.bias = float(state["bias"][0])
        obj.medians = state["medians"]
        obj.mean = state["mean"]
        obj.std = state["std"]
        return obj


def available_algorithms() -> dict[str, bool]:
    return {
        "logistic_regression": True,
        "ridge_regression": True,
        "random_forest": importlib.util.find_spec("sklearn") is not None,
        "hist_gradient_boosting": importlib.util.find_spec("sklearn") is not None,
        "xgboost": importlib.util.find_spec("xgboost") is not None,
    }


def build_estimator(algorithm: str, *, task_type: str = "classification", seed: int = 2026, params: dict[str, Any] | None = None):
    cfg = params or {}
    if algorithm == "logistic_regression" and task_type == "classification":
        return NumpyLogisticRegression(**cfg)
    if algorithm == "ridge_regression" and task_type == "regression":
        return NumpyRidgeRegression(**cfg)
    if algorithm in ("random_forest", "hist_gradient_boosting"):
        if not available_algorithms()[algorithm]:
            raise RuntimeError(f"Algorithm {algorithm!r} requires scikit-learn, which is not installed")
        from sklearn.ensemble import (
            HistGradientBoostingClassifier,
            HistGradientBoostingRegressor,
            RandomForestClassifier,
            RandomForestRegressor,
        )
        if algorithm == "random_forest":
            cls = RandomForestClassifier if task_type == "classification" else RandomForestRegressor
            return cls(random_state=seed, **cfg)
        cls = HistGradientBoostingClassifier if task_type == "classification" else HistGradientBoostingRegressor
        return cls(random_state=seed, **cfg)
    if algorithm == "xgboost":
        if not available_algorithms()["xgboost"]:
            raise RuntimeError("Algorithm 'xgboost' requires xgboost, which is not installed")
        import xgboost as xgb
        cls = xgb.XGBClassifier if task_type == "classification" else xgb.XGBRegressor
        return cls(random_state=seed, **cfg)
    raise ValueError(f"Unsupported algorithm={algorithm!r} for task_type={task_type!r}")


def train(
    dataset=None,
    manifest=None,
    *,
    algorithm: str = "logistic_regression",
    task: str = "propagation_risk",
    task_type: str = "classification",
    feature_names: list[str] | None = None,
    seed: int = 2026,
    params: dict[str, Any] | None = None,
    calibrate: bool = False,
    allow_synthetic_smoke_test: bool = False,
):
    """Train and validate a candidate model against a disjoint split manifest.

    By default, refuses non-observed labels. Pass allow_synthetic_smoke_test=True
    ONLY inside unit tests verifying software correctness.
    """
    if dataset is None or not manifest:
        raise ValueError("Observed wildfire labels and a leakage-safe split manifest are required; synthetic training is prohibited")
    origin = manifest.get("label_origin")
    if origin != "observed" and not (allow_synthetic_smoke_test and origin == "synthetic_software_test"):
        raise ValueError("Observed wildfire labels and a leakage-safe split manifest are required; synthetic training is prohibited")
    if task not in VALID_TASKS:
        raise ValueError(f"Unknown task {task!r}; expected one of {VALID_TASKS}")
    verify_split_disjointness(manifest)

    X, y = dataset
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float).reshape(-1)
    tr_idx = manifest["indices"]["train"]
    va_idx = manifest["indices"]["validation"]

    model = build_estimator(algorithm, task_type=task_type, seed=seed, params=params)
    if isinstance(model, (NumpyLogisticRegression, NumpyRidgeRegression)):
        model.fit(X[tr_idx], y[tr_idx], seed=seed)
        if calibrate and isinstance(model, NumpyLogisticRegression):
            model.calibrate_platt(X[va_idx], y[va_idx])
    else:
        model.fit(X[tr_idx], y[tr_idx])

    if task_type == "classification":
        probs = model.predict_proba(X[va_idx])[:, 1]
        metrics = classification_metrics(y[va_idx], probs)
    else:
        preds = model.predict(X[va_idx])
        metrics = regression_metrics(y[va_idx], preds)

    names = list(feature_names or [f"f_{i}" for i in range(X.shape[1])])
    importance = model.feature_importance(names) if hasattr(model, "feature_importance") else None
    return {
        "model": model,
        "task": task,
        "task_type": task_type,
        "algorithm": algorithm,
        "provenance": origin,
        "validation_metrics": metrics,
        "feature_importance": importance,
        "training_config": {"algorithm": algorithm, "seed": seed, "params": params or {}, "calibrate": calibrate},
    }


if __name__ == "__main__":
    try:
        train()
    except ValueError as exc:
        raise SystemExit(str(exc))
