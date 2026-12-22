"""Frozen official-dataset evaluation entry point (strictly test-only).

NEVER fits, tunes, imputes using test statistics, selects models, or modifies weights.
Supports CSV, JSON, and JSONL. Automatically applies the frozen deterministic weather
feature transform for algerian_ignition_weather_v2 when raw SI weather columns exist.
Reports missing/incompatible features honestly rather than fabricating values.

Usage (from repository root):
    python -m backend.evaluation.official_test --data <official.csv> --model-id algerian_ignition_weather_v2 --version 2.0.0 [--label-column fire_label] [--mapping mapping.json] [--output reports/official_test_report.json]
"""

from __future__ import annotations

import argparse
import csv
import io
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from backend.models.explain import check_ood
from backend.models.registry import load_registered_numpy_model
from backend.models.train import NumpyLogisticRegression, NumpyRidgeRegression
from backend.models.validate import classification_metrics, regression_metrics
from backend.preprocessing.ingest import sha256_file

_ROOT = Path(__file__).resolve().parents[2]
_BASE_WEATHER = ["temperature_c", "relative_humidity_pct", "wind_speed_m_s", "rain_mm"]
_ENG_WEATHER = _BASE_WEATHER + ["vpd_proxy", "dryness_wind", "rain_log1p", "has_rain"]


def _load_records(data_path: Path) -> tuple[list[dict], list[str]]:
    payload = data_path.read_bytes()
    text = payload.decode("utf-8-sig")
    ext = data_path.suffix.lower()
    if ext == ".csv":
        reader = csv.DictReader(io.StringIO(text, newline=""))
        cols = list(reader.fieldnames or [])
        return list(reader), cols
    if ext == ".jsonl":
        records = [json.loads(line) for line in text.splitlines() if line.strip()]
        cols = list(dict.fromkeys(k for r in records if isinstance(r, dict) for k in r.keys()))
        return records, cols
    if ext == ".json":
        obj = json.loads(text)
        if not isinstance(obj, list):
            raise ValueError("JSON official dataset must be a list of row objects")
        cols = list(dict.fromkeys(k for r in obj if isinstance(r, dict) for k in r.keys()))
        return obj, cols
    raise ValueError(f"Unsupported official dataset format {ext!r}; supported: .csv, .json, .jsonl")


def _engineer_weather_row(row: dict, resolved: dict[str, str]) -> list[float]:
    t = float(row[resolved["temperature_c"]])
    rh = float(row[resolved["relative_humidity_pct"]])
    ws = float(row[resolved["wind_speed_m_s"]])
    rain = float(row[resolved["rain_mm"]])
    dry = max(0.0, 1.0 - rh / 100.0)
    vpd = dry * float(np.exp(np.clip(0.06 * (t - 20.0), -2.0, 2.0)))
    return [t, rh, ws, rain, vpd, dry * ws, float(np.log1p(max(0.0, rain))), 1.0 if rain > 0.0 else 0.0]


def evaluate_official_csv(
    data_path: Path,
    model_id: str,
    *,
    version: str | None = None,
    label_column: str | None = None,
    mapping: dict[str, str] | None = None,
    registry_dir: Path | None = None,
    threshold: float = 0.5,
) -> dict:
    data_path = data_path.resolve()
    weights, manifest = load_registered_numpy_model(
        model_id, version=version, allow_synthetic_test=False, registry_dir=registry_dir
    )
    required_features: list[str] = manifest["feature_names"]
    task_type = manifest.get("task_type", "classification")
    model = NumpyLogisticRegression.from_state(weights) if task_type == "classification" else NumpyRidgeRegression.from_state(weights)

    records, source_cols = _load_records(data_path)
    col_map = mapping or {}
    reverse_map = {dst: src for src, dst in col_map.items()}

    def _resolve(name: str) -> str | None:
        if name in source_cols:
            return name
        if name in reverse_map and reverse_map[name] in source_cols:
            return reverse_map[name]
        return None

    use_frozen_weather_transform = False
    resolved_cols: dict[str, str] = {}
    missing_features: list[str] = []

    if required_features == _ENG_WEATHER and all(_resolve(f) is not None for f in _BASE_WEATHER) and any(_resolve(f) is None for f in required_features):
        use_frozen_weather_transform = True
        resolved_cols = {f: _resolve(f) for f in _BASE_WEATHER}  # type: ignore[misc]
    else:
        for feat in required_features:
            col = _resolve(feat)
            if col is not None:
                resolved_cols[feat] = col
            else:
                missing_features.append(feat)

    # Load frozen input distribution bounds if evaluating the frozen v2 model
    bounds = None
    frozen_path = _ROOT / "artifacts" / "final_evaluation" / "frozen_model_manifest.json"
    if frozen_path.exists() and manifest.get("model_id") == "algerian_ignition_weather_v2":
        fm = json.loads(frozen_path.read_text(encoding="utf-8"))
        bounds = fm.get("input_distribution_bounds")

    base_report = {
        "evaluated_at_utc": datetime.now(timezone.utc).isoformat(),
        "mode": "frozen_inference_only_no_retraining",
        "official_file": data_path.name,
        "official_sha256": sha256_file(data_path),
        "model_id": manifest["model_id"],
        "model_version": manifest["version"],
        "model_provenance": manifest["provenance"],
        "required_features": required_features,
        "frozen_weather_transform_applied": use_frozen_weather_transform,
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
    for row in records:
        try:
            x = (
                _engineer_weather_row(row, resolved_cols)
                if use_frozen_weather_transform
                else [float(row[resolved_cols[f]]) for f in required_features]
            )
            if not all(np.isfinite(x)):
                invalid_rows += 1
                continue
            X_rows.append(x)
            if label_column and label_column in row and row[label_column] not in (None, ""):
                y_vals.append(float(row[label_column]))
        except (ValueError, TypeError, KeyError):
            invalid_rows += 1

    if not X_rows:
        return {**base_report, "compatible": True, "rows_scored": 0, "rows_invalid": invalid_rows, "metrics": None}

    X = np.asarray(X_rows, dtype=float)
    ood_count = 0
    if bounds is not None:
        ood_count = sum(1 for row in X if check_ood(row, required_features, bounds)["is_ood"])

    metrics = None
    if task_type == "classification":
        probs = model.predict_proba(X)[:, 1]
        if label_column and len(y_vals) == len(X_rows):
            metrics = classification_metrics(y_vals, probs, threshold=threshold)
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
        "ood_row_count": ood_count if bounds is not None else None,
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
    parser.add_argument("--threshold", type=float, default=0.5)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    mapping = json.loads(args.mapping.read_text(encoding="utf-8")) if args.mapping else None
    report = evaluate_official_csv(
        args.data, args.model_id, version=args.version, label_column=args.label_column, mapping=mapping, threshold=args.threshold
    )
    text = json.dumps(report, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    print(text)
    return 0 if report.get("compatible") else 2


if __name__ == "__main__":
    raise SystemExit(main())
