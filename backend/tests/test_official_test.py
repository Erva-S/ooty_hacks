"""Tests for the frozen official-dataset evaluation entry point."""

import json
import uuid
from pathlib import Path

from backend.evaluation.official_test import evaluate_official_csv


def _scratch() -> Path:
    p = Path("reports/test-scratch") / uuid.uuid4().hex
    p.mkdir(parents=True, exist_ok=True)
    return p


def test_official_test_applies_frozen_weather_transform_and_rejects_missing():
    d = _scratch()
    # 1. Raw SI weather CSV (4 cols) -> frozen v2 transform applies cleanly
    raw_csv = d / "raw_weather.csv"
    raw_csv.write_text(
        "temperature_c,relative_humidity_pct,wind_speed_m_s,rain_mm,fire_label\n"
        "35,25,5.0,0.0,1\n"
        "26,80,3.5,2.5,0\n",
        encoding="utf-8",
    )
    rep = evaluate_official_csv(raw_csv, "algerian_ignition_weather_v2", version="2.0.0", label_column="fire_label")
    assert rep["compatible"] is True
    assert rep["frozen_weather_transform_applied"] is True
    assert rep["rows_scored"] == 2
    assert rep["metrics"] is not None and "roc_auc" in rep["metrics"]
    assert rep["ood_row_count"] is not None

    # 2. JSONL input with missing required column -> honest incompatibility
    bad_jsonl = d / "missing.jsonl"
    bad_jsonl.write_text(json.dumps({"temperature_c": 30, "wind_speed_m_s": 4}) + "\n", encoding="utf-8")
    rep_bad = evaluate_official_csv(bad_jsonl, "algerian_ignition_weather_v2", version="2.0.0")
    assert rep_bad["compatible"] is False
    assert "relative_humidity_pct" in rep_bad["missing_features"]
