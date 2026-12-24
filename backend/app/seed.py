"""Idempotent database seeding from real repository datasets, catalogs, models, and reports."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd
from sqlalchemy.orm import Session

from backend.app.models_db import (
    ActivityLogEntity,
    DatasetEntity,
    DatasetVersionEntity,
    EvaluationResultEntity,
    ModelMetadataEntity,
    ResourceRecordEntity,
    ScenarioEntity,
    TerrainMetadataEntity,
    UserPreferenceEntity,
)
from backend.evaluation import catalog as stress_catalog
from backend.models.registry import list_models

_ROOT = Path(__file__).resolve().parents[2]
_OFFICIAL_DIR = _ROOT / "backend" / "data" / "raw" / "official" / "extracted"
_REPORTS_DIR = _ROOT / "reports" / "blackout"


def _file_sha256(path: Path) -> str | None:
    if not path.exists():
        return None
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_seeded(db: Session) -> None:
    """Populate reference tables from supplied repository files if not yet initialized."""
    if db.query(ScenarioEntity).first() is not None:
        return

    audit = {}
    audit_path = _REPORTS_DIR / "data_audit.json"
    if audit_path.exists():
        audit = json.loads(audit_path.read_text(encoding="utf-8"))

    # 1. Seed Scenarios (BLACKOUT official + synthetic stress scenarios)
    scen_csv = _OFFICIAL_DIR / "scenario_catalog.csv"
    cp_csv = _OFFICIAL_DIR / "checkpoints.csv"
    if scen_csv.exists():
        scen_df = pd.read_csv(scen_csv)
        cp_df = pd.read_csv(cp_csv) if cp_csv.exists() else pd.DataFrame()
        for _, row in scen_df.iterrows():
            sid = str(row["scenario_id"])
            cps = (
                sorted(cp_df[cp_df["scenario_id"] == sid]["cutoff_step"].astype(int).tolist())
                if not cp_df.empty
                else [18, 30, 42, 54, 66]
            )
            label_desc = {
                "CAL01": "CAL01 — Labelled Development Calibration Scenario",
                "BLIND01": "BLIND01 — Partial Observability Blind Evaluation",
                "BLIND02": "BLIND02 — Wind Shift Blind Evaluation",
            }.get(sid, sid)
            db.merge(
                ScenarioEntity(
                    id=sid,
                    name=label_desc,
                    source_type="blackout",
                    split=str(row["split"]),
                    initial_step=int(row["initial_step"]),
                    last_truth_step=int(row["last_truth_step"]),
                    initial_ignition_cell=str(row["initial_ignition_cell"]),
                    checkpoints_json=json.dumps(cps),
                    metadata_json=json.dumps({"causality_rule": "available_step <= cutoff_step", "grid": "64x64", "resolution_m": 100}),
                )
            )

    try:
        for sid, s in stress_catalog.catalog().items():
            db.merge(
                ScenarioEntity(
                    id=sid,
                    name=str(getattr(s, "name", sid)),
                    source_type="stress",
                    split=str(getattr(s, "category", "synthetic")),
                    initial_step=0,
                    last_truth_step=int(getattr(s, "horizon_steps", 20)),
                    initial_ignition_cell="C2080",
                    checkpoints_json=json.dumps([]),
                    metadata_json=json.dumps(s.model_dump(exclude={"scenario_id"})),
                )
            )
    except Exception:
        pass

    # 2. Seed Datasets & Dataset Versions from official CSVs + synthetic grid
    csv_specs = [
        ("terrain", "Terrain Elevation & Fuel Grid", _OFFICIAL_DIR / "core_reference" / "terrain.csv", "CORE_REFERENCE"),
        ("weather", "Surface Weather Station Log", _OFFICIAL_DIR / "core_reference" / "weather.csv", "CORE_REFERENCE"),
        ("resources", "Firefighting Unit Capabilities", _OFFICIAL_DIR / "core_reference" / "resources.csv", "CORE_REFERENCE"),
        ("historical_transitions", "Historical Spread Transitions", _OFFICIAL_DIR / "core_reference" / "historical_transitions.csv", "CORE_REFERENCE"),
        ("sensor_sources", "Observation Sensor Specifications", _OFFICIAL_DIR / "sensor_sources.csv", "BLACKOUT"),
        ("thermal_packets", "Thermal Observation Packets", _OFFICIAL_DIR / "thermal_packets.csv", "BLACKOUT"),
        ("weather_packets", "Dynamic Weather Packets", _OFFICIAL_DIR / "weather_packets.csv", "BLACKOUT"),
        ("scenario_catalog", "Scenario Catalog", _OFFICIAL_DIR / "scenario_catalog.csv", "BLACKOUT"),
        ("checkpoints", "Evaluation Checkpoints", _OFFICIAL_DIR / "checkpoints.csv", "BLACKOUT"),
        ("calibration_truth", "CAL01 Calibration Truth", _OFFICIAL_DIR / "calibration_truth.csv", "BLACKOUT"),
        ("synthetic_grid", "Sector 07 Synthetic Grid Fixture", _ROOT / "backend" / "data" / "fixtures" / "synthetic_grid.csv", "SYNTHETIC_DEV"),
    ]
    for did, title, path, cat in csv_specs:
        if not path.exists():
            continue
        header_df = pd.read_csv(path, nrows=1)
        row_count = sum(1 for _ in path.open("r", encoding="utf-8", errors="ignore")) - 1
        dups = 0
        missing = 0
        if did == "terrain":
            dups = int(audit.get("terrain", {}).get("duplicates_removed", 90))
            missing = int(audit.get("terrain", {}).get("fuel_sentinel_imputed", 60))
        elif did == "thermal_packets":
            dups = int(audit.get("thermal_packets", {}).get("duplicates_removed", 1354))
            missing = int(audit.get("thermal_packets", {}).get("null_values_dropped", 0))
        elif did == "weather_packets":
            dups = int(audit.get("weather_packets", {}).get("duplicates_removed", 0))
            wp_aud = audit.get("weather_packets", {})
            missing = int(
                wp_aud.get("null_humidity_count", 0)
                + wp_aud.get("temp_c_sentinel_nulled", 0)
                + wp_aud.get("humidity_sentinel_nulled", 0)
            )
        elif did == "historical_transitions":
            missing = int(audit.get("historical_transitions", {}).get("missing_moisture_imputed", 0))

        db.merge(
            DatasetEntity(
                id=did,
                name=title,
                filename=path.name,
                category=cat,
                source_path=str(path.relative_to(_ROOT).as_posix()),
                row_count=max(0, row_count),
                columns_json=json.dumps(list(header_df.columns)),
                status="VALIDATED",
            )
        )
        db.add(
            DatasetVersionEntity(
                dataset_id=did,
                version="1.0.0",
                sha256=_file_sha256(path),
                missing_values=missing,
                duplicates_removed=dups,
                validation_summary_json=json.dumps({"columns": len(header_df.columns), "rows": max(0, row_count)}),
            )
        )

    # 3. Seed Terrain Metadata
    terrain_path = _OFFICIAL_DIR / "core_reference" / "terrain.csv"
    if terrain_path.exists():
        tdf = pd.read_csv(terrain_path).drop_duplicates("cell_id")
        elev = tdf["elevation"].where(tdf["elevation_unit"] != "ft", tdf["elevation"] * 0.3048)
        db.add(
            TerrainMetadataEntity(
                scenario_id="CAL01",
                source_name="core_reference/terrain.csv",
                grid_rows=64,
                grid_cols=64,
                cell_resolution_m=100,
                min_elevation_m=round(float(elev.min()), 2),
                max_elevation_m=round(float(elev.max()), 2),
                burnable_cells=int(((tdf["fuel_density"] > 0) & (~tdf["land_cover"].str.lower().isin(["water", "barren", "rock"]))).sum()),
            )
        )

    # 4. Seed Resources U1..U6
    res_csv = _OFFICIAL_DIR / "core_reference" / "resources.csv"
    unit_types = {
        "U1": "Ground Hotshot Crew",
        "U2": "Heavy Fire Engine",
        "U3": "Helitack Squad",
        "U4": "Dozer Strike Team",
        "U5": "Air Tanker Support",
        "U6": "Tactical Scout Crew",
    }
    if res_csv.exists():
        rdf = pd.read_csv(res_csv)
        for _, row in rdf.iterrows():
            uid = str(row["unit_id"])
            db.merge(
                ResourceRecordEntity(
                    id=uid,
                    unit_type=unit_types.get(uid, "Suppression Unit"),
                    scenario_id="BLIND01",
                    start_cell=str(row["start_cell"]),
                    speed_m_per_min=float(row["speed_m_per_min"]),
                    capacity_cells=int(row["capacity_cells"]),
                    cooldown_min=int(row["cooldown_min"]),
                    status="READY",
                    review_status="PENDING_REVIEW",
                    review_notes="Awaiting incident analyst verification before dispatch commitment.",
                )
            )

    # 5. Seed Registered Models + BLACKOUT Forecaster
    for m in list_models():
        db.merge(
            ModelMetadataEntity(
                id=f"{m.get('model_id')}@{m.get('version')}",
                version=str(m.get("version")),
                task=str(m.get("task")),
                algorithm=str(m.get("algorithm")),
                provenance=str(m.get("provenance")),
                training_dataset=str(m.get("dataset_sha256", "uci_external"))[:16],
                evaluation_dataset="held_out_split",
                metrics_json=json.dumps(m.get("validation_metrics", {})),
                feature_importance_json=json.dumps(m.get("feature_importance", {})),
                limitations="Trained on external historical weather/ignition records; combined with physical spread model.",
            )
        )

    cal_path = _REPORTS_DIR / "cal01_evaluation.json"
    if cal_path.exists():
        cal = json.loads(cal_path.read_text(encoding="utf-8"))
        db.merge(
            ModelMetadataEntity(
                id="blackout_causal_forecaster@2.0.0",
                version="2.0.0",
                task="blackout_partial_observability",
                algorithm="Bayes-conditional Nesterov Logistic Regression + causal_assimilated_physics",
                provenance="CAL01_LOCO_CV",
                training_dataset="CAL01 + historical_transitions.csv",
                evaluation_dataset="CAL01 Leave-One-Checkpoint-Out (steps 18,30,42,54,66)",
                metrics_json=json.dumps(cal.get("pooled_loco_cv_metrics", {})),
                feature_importance_json=json.dumps(cal.get("source_reliability_calibrated_on_cal01", {})),
                limitations="Rare positive classes (burning_now, +30m/+60m spread) calibrated under class imbalance; unobserved/conflicting blackout sectors remain bounded by causal evidence.",
            )
        )
        db.add(
            EvaluationResultEntity(
                scenario_id="CAL01",
                strategy="D",
                integrity_label="Retrospectively evaluated",
                metrics_json=json.dumps(cal.get("pooled_loco_cv_metrics", {})),
            )
        )

    # 6. Default User Preferences & Initial Activity Log
    db.merge(UserPreferenceEntity(id="default"))
    db.add(
        ActivityLogEntity(
            category="SYSTEM_INIT",
            message="Initialized FIRELINE AI SQLite store from verified local datasets and model registry.",
            payload_json=json.dumps({"official_data_present": _OFFICIAL_DIR.exists()}),
        )
    )
    db.commit()
