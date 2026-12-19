"""Offline risk interfaces. Never infer training provenance from file presence.

Distinguishes clearly between:
- physics_simulation / physics_fallback (no trained ML model)
- hybrid (physics forecast + validated trained ML model)
- trained_ml (standalone trained ML probability model)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Protocol

import numpy as np

from backend.models.registry import list_models
from backend.models.train import available_algorithms
from backend.preprocessing.features import FEATURE_NAMES, features


class Estimator(Protocol):
    def predict(self, engine) -> dict: ...


class PhysicsEstimator:
    def predict(self, engine):
        return dict(
            kind="physics_informed_score",
            provenance="physics_simulation",
            prediction_source="physics_fallback",
            fallback_active=True,
            model_id=None,
            model_version=None,
            confidence=None,
            input_provenance=engine.input_metadata,
            values=engine.forecast(),
        )


class NumericalEstimator:
    def __init__(self, model, manifest):
        self.model = model
        self.manifest = manifest

    @classmethod
    def load(cls, path: Path, *, trusted=False):
        if not trusted:
            raise ValueError("Only explicitly trusted local joblib artifacts may be loaded")
        manifest = json.loads(path.with_suffix(".json").read_text())
        if manifest.get("feature_names") != list(FEATURE_NAMES) or manifest.get("label_origin") != "observed":
            raise ValueError("Incompatible feature schema or unverified labels")
        import joblib

        return cls(joblib.load(path), manifest)

    def predict(self, engine):
        probabilities = self.model.predict_proba(features(engine))
        classes = list(self.model.classes_)
        if 1 not in classes:
            raise ValueError("Model requires positive class 1")
        p = np.asarray(probabilities[:, classes.index(1)])
        if p.shape != (4096,) or not np.isfinite(p).all() or ((p < 0) | (p > 1)).any():
            raise ValueError("Invalid model output")
        confidence = float(np.mean(np.abs(2.0 * p - 1.0)))
        return dict(
            kind="trained_probability",
            prediction_source="trained_ml",
            fallback_active=False,
            model_id=self.manifest.get("model_id"),
            model_version=self.manifest.get("version"),
            confidence=confidence,
            provenance=self.manifest,
            values=p.reshape(64, 64),
        )


class HybridEstimator:
    """Combines physics CA forecast with an optional validated ML estimator.

    Automatically falls back to PhysicsEstimator when no compatible model is available.
    """

    def __init__(self, ml_estimator: Estimator | None = None, *, ml_weight: float = 0.5):
        if not 0.0 <= ml_weight <= 1.0:
            raise ValueError("ml_weight must lie in [0, 1]")
        self.physics = PhysicsEstimator()
        self.ml_estimator = ml_estimator
        self.ml_weight = ml_weight

    def predict(self, engine) -> dict:
        phys = self.physics.predict(engine)
        if self.ml_estimator is None or self.ml_weight == 0.0:
            return phys
        try:
            ml_out = self.ml_estimator.predict(engine)
            ml_vals = np.asarray(ml_out["values"], dtype=float)
            if ml_vals.shape != (64, 64) or not np.isfinite(ml_vals).all() or ((ml_vals < 0) | (ml_vals > 1)).any():
                raise ValueError("Invalid ML prediction grid")
        except Exception as exc:
            phys["fallback_reason"] = f"{type(exc).__name__}: {exc}"
            return phys
        phys_vals = np.asarray(phys["values"], dtype=float)
        blended = np.clip((1.0 - self.ml_weight) * phys_vals + self.ml_weight * ml_vals, 0.0, 1.0)
        return dict(
            kind="hybrid_forecast",
            prediction_source="hybrid",
            fallback_active=False,
            ml_weight=self.ml_weight,
            model_id=ml_out.get("model_id"),
            model_version=ml_out.get("model_version"),
            confidence=ml_out.get("confidence"),
            provenance={"physics": "physics_simulation", "ml": ml_out.get("provenance")},
            input_provenance=engine.input_metadata,
            values=blended,
        )


def task_capabilities(registry_dir: Path | None = None) -> dict:
    """Explicit readiness status for each of the four independent predictive tasks."""
    registered = list_models(registry_dir)
    observed = [m for m in registered if m.get("provenance") == "observed"]

    def _status(task_name: str, fallback: str, requires_labels: bool) -> dict:
        matching = [m for m in observed if m.get("task") == task_name]
        if matching:
            latest = matching[-1]
            return {
                "trained_model_ready": True,
                "prediction_source": "hybrid",
                "fallback_active": False,
                "model_id": latest.get("model_id"),
                "model_version": latest.get("version"),
                "validation_metrics": latest.get("validation_metrics"),
                "feature_importance": latest.get("feature_importance"),
                "requires_supervised_labels": requires_labels,
            }
        return {
            "trained_model_ready": False,
            "prediction_source": fallback,
            "fallback_active": True,
            "model_id": None,
            "model_version": None,
            "validation_metrics": None,
            "feature_importance": None,
            "requires_supervised_labels": requires_labels,
        }

    return {
        "tasks": {
            "ignition_probability": _status("ignition_probability", "unavailable_awaiting_observed_labels", True),
            "propagation_risk": _status("propagation_risk", "physics_fallback", True),
            "regional_vulnerability": _status("regional_vulnerability", "heuristic_exposure_index", True),
            "fire_front_forecast": _status("fire_front_forecast", "physics_fallback", False),
        },
        "available_algorithms": available_algorithms(),
        "registered_models_count": len(registered),
        "observed_models_count": len(observed),
    }
