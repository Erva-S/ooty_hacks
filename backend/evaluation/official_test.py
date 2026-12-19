"""Frozen official-dataset evaluation entry point (strictly test-only).

NEVER fits, tunes, imputes using test statistics, selects models, or modifies weights.
Reports missing/incompatible features honestly rather than inventing values.

Usage (from repository root):
    python -m backend.evaluation.official_test --data <official.csv> --model-id algerian_ignition_weather_logreg [--label-column fire_label] [--mapping mapping.json] [--output reports/official_test_report.json]
"""

from __future__ import annotations

import argparse
import csv
import io
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from backend.models.registry import load_registered_numpy_model
from backend.models.train import NumpyLogisticRegression, NumpyRidgeRegression
from backend.models.validate import classification_metrics, regression_metrics
from backend.preprocessing.ingest import sha256_file


def evaluate_official_csv(
    data_path: Path,
    model_id: str,
    *,
    version: str | None = None,
    label_column: str | None = None,
    mapping: dict[str, str] | None = None,
    registry_dir: Path | None = None,
) -> dict:
    data_path = data_path.resolve()
    weights, manifest = load_registered_numpy_model(
        model_id, version=version, allow_synthetic_test=False, registry_dir=registry_dir
    )
    required_features: list[str] = manifest["feature_names"]
    task_type = manifest.get("task_type", "classification")
    model = NumpyLogisticRegression.from_state(weights) if task_type == "classification" else NumpyRidgeRegression.from_state(weights)

    payload = data_path.read_bytes()
    reader = csv.DictReader(io.StringIO(payload.decode("utf-8-sig"), newline=""))
    source_cols = list(reader.fieldnames or [])
    col_map = mapping or {}
    reverse_map = {dst: src for src, dst in col_map.items()}

    missing_features = []
    resolved_cols = {}
    for feat in required_features:
        if feat in source_cols:
            resolved_cols[feat] = feat
        elif feat in reverse_map and reverse_map[feat] in source_cols:
            resolved_cols[feat] = reverse_map[feat]
        else:
            missing_features.append(feat)

    base_report = {
        "evaluated_at_utc": datetime.now(timezone.utc).isoformat(),
        "mode": "frozen_inference_only_no_retraining",
        "official_file": data_path.name,
        "official_sha256": sha256_file(data_path),
        "model_id": manifest["model_id"],
        "model_version": manifest["version"],
        "model_provenance": manifest["provenance"],
        "required_features": required_features,
        "available_columns": source_cols,
    }
    if missing_features:
        return {
            **base_report,
            "compatible": False,
            "missing_features": missing_features,
            "reason": "Required model features are absent from official testing dataset; refusing to fabricate values.",
            "metrics": None,
        }

    X_rows, y_vals = [], []
    invalid_rows = 0
    for row in reader:
        try:
            x = [float(row[resolved_cols[f]]) for f in required_features]
            if not all(np.isfinite(x)):
                invalid_rows += 1
                continue
            X_rows.append(x)
            if label_column and label_column in row and row[label_column] != "":
                y_vals.append(float(row[label_column]))
        except ValueError:
            invalid_rows += 1

    if not X_rows:
        return {**base_report, "compatible": True, "rows_scored": 0, "rows_invalid": invalid_rows, "metrics": None}

    X = np.asarray(X_rows, dtype=float)
    metrics = None
    if task_type == "classification":
        probs = model.predict_proba(X)[:, 1]
        if label_column and len(y_vals) == len(X_rows):
            metrics = classification_metrics(y_vals, probs)
        pred_summary = {"mean_probability": float(np.mean(probs)), "min": float(np.min(probs)), "max": float(np.max(probs))}
    else:
        preds = model.predict(X)
        if label_column and len(y_vals) == len(X_rows):
            metrics = regression_metrics(y_vals, preds)
        pred_summary = {"mean_prediction": float(np.mean(preds)), "min": float(np.min(preds)), "max": float(np.max(preds))}

    return {
        **base_report,
        "compatible": True,
        "rows_scored": len(X_rows),
        "rows_invalid": invalid_rows,
        "prediction_summary": pred_summary,
        "metrics": metrics,
        "note": "No fitting, tuning, or threshold optimization was performed on official test data.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--model-id", required=True)
    parser.add_argument("--version", default=None)
    parser.add_argument("--label-column", default=None)
    parser.add_argument("--mapping", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    mapping = json.loads(args.mapping.read_text(encoding="utf-8")) if args.mapping else None
    report = evaluate_official_csv(args.data, args.model_id, version=args.version, label_column=args.label_column, mapping=mapping)
    text = json.dumps(report, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    print(text)
    return 0 if report.get("compatible") else 2


if __name__ == "__main__":
    raise SystemExit(main())
