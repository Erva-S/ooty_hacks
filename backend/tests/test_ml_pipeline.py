"""Software-correctness tests for the Fireline ML infrastructure.

NOTE: Synthetic arrays here verify pipeline mechanics ONLY and never represent
real-world wildfire prediction accuracy.
"""

from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.models.predict import HybridEstimator, NumericalEstimator, task_capabilities
from backend.models.registry import load_registered_numpy_model, register_numpy_model
from backend.models.train import NumpyLogisticRegression, NumpyRidgeRegression, available_algorithms, train
from backend.models.validate import classification_metrics, regression_metrics, verify_split_disjointness
from backend.preprocessing.features import (
    EXTENDED_FEATURE_NAMES,
    FEATURE_NAMES,
    TEMPORAL_DELTA_NAMES,
    ExtendedSnapshotFeatures,
    SnapshotFeatures,
)
from backend.preprocessing.grid_loader import SyntheticFixtureLoader
from backend.preprocessing.ingest import build_split_manifest
from backend.preprocessing.inspect_dataset import inspect_path
from backend.simulation.engine import Engine


def _scratch_dir() -> Path:
    path = Path("reports/test-scratch") / uuid.uuid4().hex
    path.mkdir(parents=True, exist_ok=True)
    return path


def test_extended_features_schema_and_temporal_deltas():
    engine = Engine(grid=SyntheticFixtureLoader().load())
    base = SnapshotFeatures().transform(engine)
    assert base.shape == (4096, len(FEATURE_NAMES))

    ext = ExtendedSnapshotFeatures(include_temporal_deltas=False)
    mat = ext.transform(engine)
    assert mat.shape == (4096, len(EXTENDED_FEATURE_NAMES))
    assert np.isfinite(mat).all()

    ext_t = ExtendedSnapshotFeatures(include_temporal_deltas=True)
    mat_t = ext_t.transform(
        engine,
        previous_weather={"temperature_c": 25.0, "relative_humidity_pct": 45.0, "wind_speed_m_s": 2.0},
        previous_mean_moisture=0.4,
    )
    assert mat_t.shape == (4096, len(EXTENDED_FEATURE_NAMES) + len(TEMPORAL_DELTA_NAMES))
    assert np.isfinite(mat_t).all()
    # Check delta_temperature_c = 30.0 - 25.0 = 5.0
    d_temp_idx = list(ext_t.names).index("delta_temperature_c")
    assert np.allclose(mat_t[:, d_temp_idx], 5.0)


def test_dataset_inspector_reports_quality_and_targets():
    scratch = _scratch_dir()
    try:
        csv_path = scratch / "sample.csv"
        csv_path.write_text(
            "lat,lon,timestamp,temperature_c,fire_label\n"
            "11.4,76.7,2026-01-01T00:00:00Z,28.5,0\n"
            "11.4,76.7,2026-01-01T00:00:00Z,28.5,0\n"
            "11.5,76.8,2026-01-02T00:00:00Z,,1\n"
            "11.6,76.9,2026-01-03T00:00:00Z,31.0,0\n"
            "11.7,77.0,2026-01-04T00:00:00Z,30.0,0\n"
            "11.8,77.1,2026-01-05T00:00:00Z,29.0,0\n",
            encoding="utf-8",
        )
        before = csv_path.read_bytes()
        report = inspect_path(csv_path)
        assert csv_path.read_bytes() == before
        info = report["files"][0]
        assert info["rows"] == 6
        assert info["duplicate_rows"] == 1
        assert info["missing_counts"]["temperature_c"] == 1
        assert "lat" in info["spatial_coordinate_candidates"]
        assert "timestamp" in info["temporal_coverage"]
        assert any(t["column"] == "fire_label" for t in info["candidate_targets"])
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def test_training_refuses_synthetic_by_default():
    rng = np.random.default_rng(1)
    X = rng.normal(size=(20, 4))
    y = (X[:, 0] > 0).astype(int)
    manifest = {"label_origin": "synthetic_software_test", "indices": {"train": list(range(14)), "validation": list(range(14, 18)), "test": [18, 19]}}
    with pytest.raises(ValueError, match="prohibited"):
        train((X, y), manifest)


def test_numpy_training_calibration_validation_and_registry():
    rng = np.random.default_rng(42)
    n = 120
    X = rng.normal(size=(n, len(FEATURE_NAMES)))
    # Inject a NaN to verify median imputation
    X[3, 0] = np.nan
    y_cls = (X[:, 0] + 0.5 * X[:, 1] > 0.2).astype(int)
    y_cls[3] = 0
    rows = [{"t": i} for i in range(n)]
    split = build_split_manifest(rows, source_sha256="b" * 64, origin="synthetic", time_key="t")
    split["label_origin"] = "synthetic_software_test"

    res = train(
        (X, y_cls),
        split,
        algorithm="logistic_regression",
        task="propagation_risk",
        task_type="classification",
        feature_names=list(FEATURE_NAMES),
        calibrate=True,
        allow_synthetic_smoke_test=True,
    )
    m = res["validation_metrics"]
    assert set(("precision", "recall", "f1", "roc_auc", "pr_auc", "brier_score", "confusion_matrix")) <= set(m.keys())
    assert 0.0 <= m["brier_score"] <= 1.0
    assert res["feature_importance"] and len(res["feature_importance"]) == len(FEATURE_NAMES)

    # Regression baseline
    y_reg = 2.0 * np.nan_to_num(X[:, 0]) - X[:, 1]
    reg_res = train(
        (X, y_reg),
        split,
        algorithm="ridge_regression",
        task="regional_vulnerability",
        task_type="regression",
        feature_names=list(FEATURE_NAMES),
        allow_synthetic_smoke_test=True,
    )
    assert {"mae", "rmse", "r2"} <= set(reg_res["validation_metrics"].keys())

    # Task mismatch guards
    with pytest.raises(ValueError):
        classification_metrics([0.2, 0.7], [0.2, 0.7])
    with pytest.raises(ValueError):
        verify_split_disjointness({"indices": {"train": [0, 1], "validation": [1, 2], "test": [3]}})
    assert regression_metrics([1.0, 2.0], [1.0, 2.0])["mae"] == 0.0

    # Registry roundtrip & tamper detection
    reg_dir = _scratch_dir()
    try:
        rec = register_numpy_model(
            res["model"],
            model_id="prop_logreg_test",
            version="0.1.0",
            task="propagation_risk",
            dataset_sha256="b" * 64,
            feature_names=list(FEATURE_NAMES),
            training_config=res["training_config"],
            validation_metrics=m,
            provenance="synthetic_software_test",
            feature_importance=res["feature_importance"],
            registry_dir=reg_dir,
        )
        # Production load refuses synthetic_software_test
        with pytest.raises(ValueError):
            load_registered_numpy_model(rec.model_id, registry_dir=reg_dir)
        # Schema mismatch refused
        with pytest.raises(ValueError):
            load_registered_numpy_model(rec.model_id, expected_features=["wrong"], allow_synthetic_test=True, registry_dir=reg_dir)
        # Valid test load succeeds
        weights, manifest = load_registered_numpy_model(
            rec.model_id, expected_features=list(FEATURE_NAMES), allow_synthetic_test=True, registry_dir=reg_dir
        )
        reloaded = NumpyLogisticRegression.from_state(weights)
        assert np.allclose(reloaded.predict_proba(X[:5]), res["model"].predict_proba(X[:5]))
        assert manifest["model_id"] == "prop_logreg_test"

        # Tampered artifact refused
        (reg_dir / manifest["artifact_file"]).write_bytes(b"corrupted")
        with pytest.raises(ValueError, match="checksum"):
            load_registered_numpy_model(rec.model_id, allow_synthetic_test=True, registry_dir=reg_dir)
    finally:
        shutil.rmtree(reg_dir, ignore_errors=True)


def test_hybrid_estimator_fallback_and_blend():
    engine = Engine(grid=SyntheticFixtureLoader().load())
    # No ML model -> physics fallback
    fallback = HybridEstimator(None).predict(engine)
    assert fallback["prediction_source"] == "physics_fallback"
    assert fallback["fallback_active"] is True
    assert fallback["values"].shape == (64, 64)

    # Compatible model -> hybrid blend
    class DummyModel:
        classes_ = np.array([0, 1])

        def predict_proba(self, X):
            p = np.full(len(X), 0.8)
            return np.column_stack([1.0 - p, p])

    est = NumericalEstimator(DummyModel(), {"model_id": "dummy", "version": "1.0"})
    hybrid = HybridEstimator(est, ml_weight=0.5).predict(engine)
    assert hybrid["prediction_source"] == "hybrid"
    assert hybrid["fallback_active"] is False
    assert hybrid["confidence"] is not None
    expected = np.clip(0.5 * fallback["values"] + 0.5 * 0.8, 0.0, 1.0)
    assert np.allclose(hybrid["values"], expected)


def test_ml_status_endpoint_and_algorithms():
    algos = available_algorithms()
    assert algos["logistic_regression"] is True and algos["ridge_regression"] is True
    caps = task_capabilities()
    assert set(caps["tasks"].keys()) == {
        "ignition_probability",
        "propagation_risk",
        "regional_vulnerability",
        "fire_front_forecast",
    }
    with TestClient(app) as client:
        r = client.get("/api/ml/status")
        assert r.status_code == 200
        body = r.json()
        assert body["trained_model_ready"] is False
        assert body["fallback_active"] is True
        assert body["prediction_source"] == "physics_fallback"
        assert set(body["tasks"].keys()) == set(caps["tasks"].keys())
