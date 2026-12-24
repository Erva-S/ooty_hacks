"""Read-only loader, deduplicator, unit normalizer, and anomaly auditor for THE BLACKOUT datasets."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from backend.config import GRID_COLS, GRID_ROWS

DEFAULT_OFFICIAL_DIR = Path(__file__).resolve().parents[1] / "data" / "raw" / "official" / "extracted"
ZIP_PATH = Path(__file__).resolve().parents[1] / "data" / "raw" / "official" / "PS1_THE_BLACKOUT_Wind_Shift_Datasets.zip"


def cell_id_to_rc(cell_id: str) -> tuple[int, int]:
    idx = int(cell_id[1:])
    return divmod(idx, GRID_COLS)


def rc_to_cell_id(row: int, col: int) -> str:
    return f"C{row * GRID_COLS + col:04d}"


@dataclass
class BlackoutBundle:
    elevation_m: np.ndarray        # (64, 64)
    fuel: np.ndarray               # (64, 64)
    moisture: np.ndarray           # (64, 64)
    burnable: np.ndarray           # (64, 64) bool
    resources: list[dict]          # U1..U6
    checkpoints: pd.DataFrame
    scenarios: pd.DataFrame
    sensor_sources: pd.DataFrame
    thermal_clean: pd.DataFrame
    weather_clean: pd.DataFrame
    hist_transitions: pd.DataFrame
    cal_truth: pd.DataFrame
    audit: dict


def load_blackout_bundle(root: Path | None = None) -> BlackoutBundle:
    base = (root or DEFAULT_OFFICIAL_DIR).resolve()
    if not base.exists():
        raise FileNotFoundError(f"Official BLACKOUT dataset directory not found: {base}")

    # 1. Terrain (deduplicate, ft->m, replace -999 sentinel fuel with median)
    tr_raw = pd.read_csv(base / "core_reference" / "terrain.csv")
    tr_dups = int(tr_raw.duplicated("cell_id").sum())
    tr = tr_raw.drop_duplicates("cell_id").copy()
    tr["elev_m"] = np.where(tr["elevation_unit"] == "ft", tr["elevation"] * 0.3048, tr["elevation"])
    elev_ft_count = int((tr["elevation_unit"] == "ft").sum())
    fuel_sentinel_count = int(((tr["fuel_density"] < 0) | (tr["fuel_density"] > 1)).sum())
    valid_fuel_med = float(tr.loc[(tr["fuel_density"] >= 0) & (tr["fuel_density"] <= 1), "fuel_density"].median())
    tr["fuel_clean"] = np.where((tr["fuel_density"] >= 0) & (tr["fuel_density"] <= 1), tr["fuel_density"], valid_fuel_med)
    moist_med = float(tr.loc[(tr["fuel_moisture"] >= 0) & (tr["fuel_moisture"] <= 1), "fuel_moisture"].median())
    tr["moist_clean"] = np.where((tr["fuel_moisture"] >= 0) & (tr["fuel_moisture"] <= 1), tr["fuel_moisture"], moist_med)

    elevation_m = np.zeros((GRID_ROWS, GRID_COLS), dtype=float)
    fuel = np.zeros((GRID_ROWS, GRID_COLS), dtype=float)
    moisture = np.zeros((GRID_ROWS, GRID_COLS), dtype=float)
    burnable = np.zeros((GRID_ROWS, GRID_COLS), dtype=bool)
    for _, row in tr.iterrows():
        r, c = cell_id_to_rc(str(row["cell_id"]))
        elevation_m[r, c] = float(row["elev_m"])
        fuel[r, c] = float(row["fuel_clean"])
        moisture[r, c] = float(row["moist_clean"])
        burnable[r, c] = float(row["fuel_clean"]) > 0.0 and str(row["land_cover"]).lower() not in ("water", "barren", "rock")

    # 2. Resources (U1..U6)
    res_df = pd.read_csv(base / "core_reference" / "resources.csv")
    resources = []
    for _, row in res_df.iterrows():
        r, c = cell_id_to_rc(str(row["start_cell"]))
        resources.append({
            "unit_id": str(row["unit_id"]),
            "start_cell": str(row["start_cell"]),
            "start_row": r,
            "start_col": c,
            "speed_m_per_min": float(row["speed_m_per_min"]),
            "capacity_cells": int(row["capacity_cells"]),
            "cooldown_min": int(row["cooldown_min"]),
        })

    # 3. Historical transitions (impute missing moisture with median)
    ht = pd.read_csv(base / "core_reference" / "historical_transitions.csv")
    ht_missing_moist = int(ht["moisture"].isna().sum())
    ht["moisture"] = ht["moisture"].fillna(float(ht["moisture"].median()))

    # 4. Thermal packets (dedupe packet_id, pct->fraction, drop nulls & out-of-range artifacts)
    tp_raw = pd.read_csv(base / "thermal_packets.csv")
    tp_total = len(tp_raw)
    tp_dups = int(tp_raw.duplicated("packet_id").sum())
    tp = tp_raw.drop_duplicates("packet_id").copy()
    tp_nulls = int(tp["thermal_value"].isna().sum())
    tp["value"] = np.where(tp["thermal_unit"] == "pct", tp["thermal_value"] / 100.0, tp["thermal_value"])
    invalid_mask = tp["value"].isna() | (tp["value"] < 0.0) | (tp["value"] > 1.0) | (tp["available_step"] < tp["event_step"])
    tp_artifacts = int((~tp["value"].isna() & ((tp["value"] < 0.0) | (tp["value"] > 1.0))).sum())
    tp_clean = tp.loc[~invalid_mask].copy()
    tp_clean["cell_idx"] = tp_clean["cell_id"].str[1:].astype(int)
    tp_clean["quality_hint"] = tp_clean["quality_hint"].fillna(0.5).clip(0.05, 1.0)

    # 5. Weather packets (km/h->m/s, drop invalid wind_from_deg outside [0, 360), clean -999/out-of-range temp & RH)
    wp_raw = pd.read_csv(base / "weather_packets.csv")
    wp_total = len(wp_raw)
    wp_dups = int(wp_raw.duplicated("packet_id").sum())
    wp = wp_raw.drop_duplicates("packet_id").copy()
    wp["wind_ms"] = np.where(wp["speed_unit"] == "km/h", wp["wind_speed"] / 3.6, wp["wind_speed"])
    wp_bad_dir = int(((wp["wind_from_deg"] < 0.0) | (wp["wind_from_deg"] >= 360.0)).sum())
    wp_null_wind = int(wp["wind_ms"].isna().sum())
    wp_null_rh = int(wp["humidity_pct"].isna().sum())
    wp_valid_mask = (
        wp["wind_ms"].notna()
        & (wp["wind_ms"] >= 0.0)
        & (wp["wind_ms"] <= 60.0)
        & wp["wind_from_deg"].notna()
        & (wp["wind_from_deg"] >= 0.0)
        & (wp["wind_from_deg"] < 360.0)
        & (wp["available_step"] >= wp["event_step"])
    )
    wp_clean = wp.loc[wp_valid_mask].copy()
    temp_bad = wp_clean["temp_c"].notna() & ((wp_clean["temp_c"] < -60.0) | (wp_clean["temp_c"] > 65.0))
    rh_bad = wp_clean["humidity_pct"].notna() & ((wp_clean["humidity_pct"] < 0.0) | (wp_clean["humidity_pct"] > 100.0))
    wp_temp_sentinel = int(temp_bad.sum())
    wp_rh_sentinel = int(rh_bad.sum())
    wp_clean.loc[temp_bad, "temp_c"] = np.nan
    wp_clean.loc[rh_bad, "humidity_pct"] = np.nan

    # 6. Metadata & truth
    checkpoints = pd.read_csv(base / "checkpoints.csv")
    scenarios = pd.read_csv(base / "scenario_catalog.csv")
    sensor_sources = pd.read_csv(base / "sensor_sources.csv")
    cal_truth = pd.read_csv(base / "calibration_truth.csv")

    zip_sha = hashlib.sha256(ZIP_PATH.read_bytes()).hexdigest() if ZIP_PATH.exists() else None
    audit = {
        "zip_sha256": zip_sha,
        "terrain": {
            "raw_rows": len(tr_raw),
            "unique_cells": len(tr),
            "duplicates_removed": tr_dups,
            "elevation_ft_converted_to_m": elev_ft_count,
            "fuel_sentinel_imputed": fuel_sentinel_count,
        },
        "historical_transitions": {
            "rows": len(ht),
            "positive_rate": float(ht["ignited_next_step"].mean()),
            "missing_moisture_imputed": ht_missing_moist,
        },
        "thermal_packets": {
            "raw_rows": tp_total,
            "duplicates_removed": tp_dups,
            "null_values_dropped": tp_nulls,
            "out_of_range_artifacts_dropped": tp_artifacts,
            "clean_rows": len(tp_clean),
            "pct_converted_to_fraction": int((tp_raw["thermal_unit"] == "pct").sum()),
            "sources": tp_clean["source_id"].value_counts().to_dict(),
        },
        "weather_packets": {
            "raw_rows": wp_total,
            "duplicates_removed": wp_dups,
            "null_wind_speed_dropped": wp_null_wind,
            "invalid_wind_direction_dropped": wp_bad_dir,
            "null_humidity_count": wp_null_rh,
            "temp_c_sentinel_nulled": wp_temp_sentinel,
            "humidity_sentinel_nulled": wp_rh_sentinel,
            "clean_rows": len(wp_clean),
            "kmh_converted_to_ms": int((wp_raw["speed_unit"] == "km/h").sum()),
        },
        "resources_count": len(resources),
        "checkpoints_count": len(checkpoints),
        "calibration_truth_rows": len(cal_truth),
    }

    return BlackoutBundle(
        elevation_m=elevation_m,
        fuel=fuel,
        moisture=moisture,
        burnable=burnable,
        resources=resources,
        checkpoints=checkpoints,
        scenarios=scenarios,
        sensor_sources=sensor_sources,
        thermal_clean=tp_clean,
        weather_clean=wp_clean,
        hist_transitions=ht,
        cal_truth=cal_truth,
        audit=audit,
    )
