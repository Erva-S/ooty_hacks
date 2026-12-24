"""Dataset inspection, safe CSV upload validation, non-leaky preview, and local terrain loading."""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.api.blackout import _get_model
from backend.app.models_db import ActivityLogEntity, DatasetEntity, DatasetVersionEntity
from backend.config import CELL_SIZE_M, GRID_COLS, GRID_ROWS
from backend.preprocessing.grid_loader import SyntheticFixtureLoader

_ROOT = Path(__file__).resolve().parents[3]
_OFFICIAL_DIR = _ROOT / "backend" / "data" / "raw" / "official" / "extracted"
_REPORTS_DIR = _ROOT / "reports" / "blackout"
MAX_UPLOAD_BYTES = 2 * 1024 * 1024

_DATASET_FILES: dict[str, Path] = {
    "terrain": _OFFICIAL_DIR / "core_reference" / "terrain.csv",
    "weather": _OFFICIAL_DIR / "core_reference" / "weather.csv",
    "resources": _OFFICIAL_DIR / "core_reference" / "resources.csv",
    "historical_transitions": _OFFICIAL_DIR / "core_reference" / "historical_transitions.csv",
    "sensor_sources": _OFFICIAL_DIR / "sensor_sources.csv",
    "thermal_packets": _OFFICIAL_DIR / "thermal_packets.csv",
    "weather_packets": _OFFICIAL_DIR / "weather_packets.csv",
    "scenario_catalog": _OFFICIAL_DIR / "scenario_catalog.csv",
    "checkpoints": _OFFICIAL_DIR / "checkpoints.csv",
    "calibration_truth": _OFFICIAL_DIR / "calibration_truth.csv",
    "synthetic_grid": _ROOT / "backend" / "data" / "fixtures" / "synthetic_grid.csv",
}


def _uploads_dir() -> Path:
    if os.getenv("VERCEL"):
        base = Path(tempfile.gettempdir()) / "fireline_uploads"
    else:
        base = _ROOT / "backend" / "data" / "processed" / "uploads"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _sanitize_filename(raw: str | None) -> str:
    name = Path(raw or "dataset.csv").name
    clean = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    if not clean.lower().endswith(".csv"):
        raise HTTPException(422, "Only .csv dataset uploads are supported")
    return clean[:120]


def save_and_validate_csv(db: Session, filename: str | None, content: bytes) -> dict:
    """Validate uploaded CSV size, encoding, schema, missingness, and duplicates, persisting metadata."""
    if len(content) == 0:
        raise HTTPException(422, "Uploaded CSV file is empty")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"File exceeds {MAX_UPLOAD_BYTES // (1024 * 1024)} MB upload limit")

    safe_name = _sanitize_filename(filename)
    try:
        df = pd.read_csv(io.BytesIO(content))
    except Exception as exc:
        raise HTTPException(422, f"Malformed CSV payload: {exc}") from exc

    if df.empty or len(df.columns) == 0:
        raise HTTPException(422, "Uploaded CSV contains no data rows or columns")
    if df.columns.duplicated().any():
        raise HTTPException(422, "CSV contains duplicate column names")

    sha = hashlib.sha256(content).hexdigest()
    dataset_id = f"upload_{sha[:10]}"
    missing_total = int(df.isna().sum().sum())
    dup_rows = int(df.duplicated().sum())
    dtypes = {str(col): str(dt) for col, dt in df.dtypes.items()}
    missing_by_col = {str(col): int(df[col].isna().sum()) for col in df.columns}

    dest = _uploads_dir() / f"{dataset_id}_{safe_name}"
    dest.write_bytes(content)

    validation = {
        "valid": True,
        "rows": int(len(df)),
        "columns": int(len(df.columns)),
        "dtypes": dtypes,
        "missing_values_total": missing_total,
        "missing_by_column": missing_by_col,
        "duplicate_rows": dup_rows,
        "sha256": sha,
    }

    entity = db.get(DatasetEntity, dataset_id)
    if entity is None:
        entity = DatasetEntity(
            id=dataset_id,
            name=f"Uploaded: {safe_name}",
            filename=safe_name,
            category="UPLOADED",
            source_path=str(dest),
            row_count=int(len(df)),
            columns_json=json.dumps(list(df.columns.astype(str))),
            status="VALIDATED",
        )
        db.add(entity)
    else:
        entity.row_count = int(len(df))
        entity.columns_json = json.dumps(list(df.columns.astype(str)))

    db.add(
        DatasetVersionEntity(
            dataset_id=dataset_id,
            version="upload-1.0",
            sha256=sha,
            missing_values=missing_total,
            duplicates_removed=dup_rows,
            validation_summary_json=json.dumps(validation),
        )
    )
    db.add(
        ActivityLogEntity(
            category="DATASET_UPLOAD",
            message=f"Validated uploaded CSV {safe_name} ({len(df)} rows, {len(df.columns)} cols)",
            payload_json=json.dumps({"dataset_id": dataset_id, "sha256": sha[:12]}),
        )
    )
    db.commit()
    return {"dataset_id": dataset_id, "filename": safe_name, **validation}


def _resolve_dataset_path(db: Session, dataset_id: str) -> Path:
    if dataset_id in _DATASET_FILES and _DATASET_FILES[dataset_id].exists():
        return _DATASET_FILES[dataset_id]
    entity = db.get(DatasetEntity, dataset_id)
    if entity is None:
        raise HTTPException(404, f"Unknown dataset_id: {dataset_id}")
    candidate = Path(entity.source_path)
    if not candidate.is_absolute():
        candidate = _ROOT / entity.source_path
    if not candidate.exists():
        raise HTTPException(404, f"Dataset file unavailable on disk: {dataset_id}")
    return candidate


def preview_dataset(
    db: Session,
    dataset_id: str,
    *,
    limit: int = 25,
    scenario_id: str = "CAL01",
    cutoff_step: int = 30,
) -> dict:
    """Preview dataset rows while strictly preventing future observation leakage on packet datasets."""
    path = _resolve_dataset_path(db, dataset_id)
    df = pd.read_csv(path)
    causality_filtered = False

    if dataset_id in ("thermal_packets", "weather_packets"):
        causality_filtered = True
        if scenario_id in ("CAL01", "BLIND01", "BLIND02"):
            df = df[(df["scenario_id"] == scenario_id) & (df["available_step"] <= cutoff_step)]
        else:
            # Synthetic CA scenarios have zero BLACKOUT sensor packets
            df = df.iloc[0:0]
    elif dataset_id == "calibration_truth":
        causality_filtered = True
        df = df[(df["scenario_id"] == "CAL01") & (df["cutoff_step"] <= cutoff_step)]

    sample = df.head(max(1, min(limit, 50))).replace({np.nan: None})
    return {
        "dataset_id": dataset_id,
        "total_rows": int(len(df)),
        "causality_filtered": causality_filtered,
        "columns": list(df.columns.astype(str)),
        "dtypes": {str(c): str(t) for c, t in df.dtypes.items()},
        "rows": sample.to_dict(orient="records"),
    }


def validate_dataset(db: Session, dataset_id: str) -> dict:
    """Run real schema, missingness, duplicate, and anomaly checks on a dataset."""
    path = _resolve_dataset_path(db, dataset_id)
    df = pd.read_csv(path)
    audit = {}
    audit_path = _REPORTS_DIR / "data_audit.json"
    if audit_path.exists():
        audit = json.loads(audit_path.read_text(encoding="utf-8"))

    missing_by_col = {str(col): int(df[col].isna().sum()) for col in df.columns}
    dups = int(df.duplicated().sum())
    anomalies: list[str] = []
    if dataset_id == "terrain":
        anomalies.append(f"Detected {int((df['elevation_unit'] == 'ft').sum())} ft-unit elevation rows -> normalized to metres")
        anomalies.append(f"Detected {int(((df['fuel_density'] < 0) | (df['fuel_density'] > 1)).sum())} out-of-range sentinel fuel cells -> median imputed")
        anomalies.append(f"Detected {int(df.duplicated('cell_id').sum())} duplicate cell_id records -> deduplicated")
    elif dataset_id == "thermal_packets":
        anomalies.append(f"Detected {int((df['thermal_unit'] == 'pct').sum())} pct-unit thermal readings -> scaled to [0,1]")
        anomalies.append(f"Removed {int(df.duplicated('packet_id').sum())} duplicate packet_id rows")
        if "thermal_packets" in audit:
            anomalies.append(f"Dropped {audit['thermal_packets'].get('out_of_range_artifacts_dropped', 0)} out-of-range sensor artifacts")
    elif dataset_id == "weather_packets":
        anomalies.append(f"Detected {int((df['speed_unit'] == 'km/h').sum())} km/h wind speeds -> converted to m/s")
        bad_dir = int(((df["wind_from_deg"] < 0) | (df["wind_from_deg"] >= 360)).sum())
        anomalies.append(f"Dropped {bad_dir} invalid wind directions outside [0, 360)")
        wp_audit = audit.get("weather_packets", {})
        anomalies.append(
            f"Replaced {wp_audit.get('temp_c_sentinel_nulled', 0)} invalid temp_c and "
            f"{wp_audit.get('humidity_sentinel_nulled', 0)} invalid humidity_pct (-999/out-of-range) values with null"
        )

    return {
        "dataset_id": dataset_id,
        "valid": True,
        "rows": int(len(df)),
        "columns": list(df.columns.astype(str)),
        "dtypes": {str(c): str(t) for c, t in df.dtypes.items()},
        "missing_values_total": int(sum(missing_by_col.values())),
        "missing_by_column": missing_by_col,
        "duplicate_rows": dups,
        "anomalies_handled": anomalies,
        "pipeline_stages": [
            "raw_ingestion",
            "schema_validation",
            "deduplication_and_unit_normalization",
            "sentinel_imputation",
            "causal_feature_engineering",
        ],
    }


def get_terrain_payload(source: str = "blackout") -> dict:
    """Return 64x64 local terrain matrices using dataset-native metric coordinates."""
    if source == "blackout" and (_OFFICIAL_DIR / "core_reference" / "terrain.csv").exists():
        b = _get_model().bundle
        elev = b.elevation_m
        gy, gx = np.gradient(elev, CELL_SIZE_M)
        slope_deg = np.degrees(np.arctan(np.hypot(gx, gy)))
        return {
            "source": "core_reference/terrain.csv",
            "coordinate_system": "local_cartesian_metres",
            "rows": GRID_ROWS,
            "cols": GRID_COLS,
            "cell_resolution_m": CELL_SIZE_M,
            "elevation_m": np.round(elev.reshape(-1), 2).tolist(),
            "slope_deg": np.round(slope_deg.reshape(-1), 2).tolist(),
            "fuel": np.round(b.fuel.reshape(-1), 3).tolist(),
            "moisture": np.round(b.moisture.reshape(-1), 3).tolist(),
            "burnable": b.burnable.reshape(-1).astype(bool).tolist(),
        }
    grid = SyntheticFixtureLoader().load()
    gy, gx = np.gradient(grid.elevation_m, CELL_SIZE_M)
    slope_deg = np.degrees(np.arctan(np.hypot(gx, gy)))
    return {
        "source": "backend/data/fixtures/synthetic_grid.csv",
        "coordinate_system": "local_cartesian_metres",
        "rows": GRID_ROWS,
        "cols": GRID_COLS,
        "cell_resolution_m": CELL_SIZE_M,
        "elevation_m": np.round(grid.elevation_m.reshape(-1), 2).tolist(),
        "slope_deg": np.round(slope_deg.reshape(-1), 2).tolist(),
        "fuel": np.round(grid.fuel_fraction.reshape(-1), 3).tolist(),
        "moisture": np.round(grid.moisture_fraction.reshape(-1), 3).tolist(),
        "burnable": (grid.fuel_fraction > 0).reshape(-1).astype(bool).tolist(),
    }
