from __future__ import annotations

import csv
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from .gis import CELL_SIZE_M, FUEL_NAMES, GRID_SIZE, _compute_relief_grid

FUEL_ALIAS_MAP = {
    "riparian": 0,
    "meadow": 0,
    "riparian / meadow": 0,
    "mixed": 1,
    "mixed woodland": 1,
    "woodland": 1,
    "conifer": 2,
    "dense conifer": 2,
    "scrub": 3,
    "dry scrub": 3,
    "dry ridge scrub": 3,
}


@dataclass(frozen=True)
class PreprocessedBundle:
    elevation: np.ndarray
    slope: np.ndarray
    aspect_rad: np.ndarray
    solar_exposure: np.ndarray
    topographic_wetness: np.ndarray
    moisture: np.ndarray
    vegetation: np.ndarray
    fuel_code: np.ndarray
    fuel_dryness_index: np.ndarray
    hist_prior: np.ndarray
    weather_schedule: list[dict[str, Any]]
    historical_samples: dict[str, np.ndarray]
    dataset_qa: list[dict[str, Any]]
    report: dict[str, Any]


def _spatial_impute_grid(grid: np.ndarray) -> tuple[np.ndarray, int]:
    """Impute NaN cells via 3x3 local neighborhood mean, iterating until filled."""
    filled = grid.copy()
    nan_coords = list(zip(*np.where(np.isnan(filled))))
    imputed = len(nan_coords)
    if imputed == 0:
        return filled, 0

    global_med = float(np.nanmedian(filled))
    for _ in range(4):
        remaining = list(zip(*np.where(np.isnan(filled))))
        if not remaining:
            break
        snapshot = filled.copy()
        for rr, cc in remaining:
            r0, r1 = max(0, rr - 1), min(GRID_SIZE, rr + 2)
            c0, c1 = max(0, cc - 1), min(GRID_SIZE, cc + 2)
            patch = snapshot[r0:r1, c0:c1]
            valid = patch[~np.isnan(patch)]
            if valid.size > 0:
                filled[rr, cc] = float(np.mean(valid))
    still_nan = np.isnan(filled)
    if still_nan.any():
        filled[still_nan] = global_med
    return filled, imputed


def generate_raw_heterogeneous_sources(raw_dir: Path) -> None:
    """
    Create realistic multi-format raw source files (CSV, TSV, JSON) containing missing values,
    duplicates, mixed units (ft vs m, F vs C, mph vs kph, 0..1 vs %), and out-of-range anomalies
    so the preprocessing pipeline can be demonstrated and reproduced offline.
    """
    raw_dir.mkdir(parents=True, exist_ok=True)
    elev, creek_dist, moist, veg = _compute_relief_grid(GRID_SIZE, GRID_SIZE)
    elev_factor = (elev - elev.min()) / (elev.max() - elev.min() + 1e-9)
    valley_wetness = np.exp(-(creek_dist ** 2) / 0.06)

    rng = np.random.default_rng(2026)

    # 1) Raw DEM CSV (mixed m/ft units, missing cells, outlier spikes, duplicates)
    dem_path = raw_dir / "dem_elevation_raw.csv"
    with dem_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["row", "col", "elevation", "unit"])
        missing_dem = {(12, 19), (28, 41), (44, 15), (52, 48), (19, 33), (37, 25)}
        outlier_dem = {(8, 8): "-999.0", (55, 51): "9999.0"}
        feet_cells = {(r, c) for r in range(0, 64, 11) for c in range(0, 64, 9)}
        dup_rows: list[list[str]] = []

        for r in range(GRID_SIZE):
            for c in range(GRID_SIZE):
                val_m = round(float(elev[r, c]), 1)
                if (r, c) in missing_dem:
                    row_vals = [str(r), str(c), "", "m"]
                elif (r, c) in outlier_dem:
                    row_vals = [str(r), str(c), outlier_dem[(r, c)], "m"]
                elif (r, c) in feet_cells:
                    row_vals = [str(r), str(c), str(round(val_m / 0.3048, 1)), "ft"]
                else:
                    row_vals = [str(r), str(c), str(val_m), "m"]
                writer.writerow(row_vals)
                if (r + c) % 299 == 0 and (r, c) not in missing_dem:
                    dup_rows.append(row_vals)
        for drow in dup_rows:
            writer.writerow(drow)

    # 2) Raw Vegetation & Moisture TSV (mixed aliases, % vs fraction, missing & duplicate cell_ids)
    fuel_path = raw_dir / "vegetation_fuel_raw.tsv"
    with fuel_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, delimiter="\t")
        writer.writerow(["cell_id", "vegetation_density", "fuel_type", "moisture"])
        missing_veg = {(5, 14), (21, 29), (33, 47), (49, 12), (60, 40)}
        missing_moist = {(11, 22), (26, 38), (41, 17), (53, 55)}
        alias_pool = {
            0: ("Riparian / Meadow", "meadow", "riparian"),
            1: ("Mixed Woodland", "mixed", "woodland"),
            2: ("Dense Conifer", "conifer", "Dense Conifer"),
            3: ("Dry Ridge Scrub", "dry scrub", "scrub"),
        }
        dup_tsv: list[list[str]] = []
        for r in range(GRID_SIZE):
            for c in range(GRID_SIZE):
                cid = f"{r:02d}-{c:02d}"
                fc = 1
                if valley_wetness[r, c] > 0.62 and elev_factor[r, c] < 0.45:
                    fc = 0
                elif elev_factor[r, c] >= 0.42 and veg[r, c] >= 0.48:
                    fc = 2
                if elev_factor[r, c] >= 0.72 and moist[r, c] < 34.0:
                    fc = 3

                fuel_str = alias_pool[fc][(r + c) % 3]
                veg_str = "NA" if (r, c) in missing_veg else str(round(float(veg[r, c]), 2))
                if (r, c) in missing_moist:
                    moist_str = ""
                elif (r + c) % 13 == 0:
                    moist_str = f"{round(float(moist[r, c]) / 100.0, 3)}"
                elif (r + c) % 17 == 0:
                    moist_str = f"{round(float(moist[r, c]), 1)}%"
                else:
                    moist_str = f"{round(float(moist[r, c]), 1)}"

                tsv_row = [cid, veg_str, fuel_str, moist_str]
                writer.writerow(tsv_row)
                if (r * 7 + c) % 511 == 0 and veg_str != "NA" and moist_str != "":
                    dup_tsv.append(tsv_row)
        for drow in dup_tsv:
            writer.writerow(drow)

    # 3) Raw Weather Stations JSON (mixed °F/°C, mph/km/h, missing humidity, duplicate timestamps)
    wx_records = []
    base_temps_c = [29.8, 30.2, 30.7, 31.1, 31.4, 31.8, 32.1, 32.0, 31.7, 31.3, 30.9, 30.4, 30.0]
    base_hums = [27.0, 26.2, 25.5, 24.8, 24.0, 23.0, 22.5, 22.8, 23.5, 24.4, 25.2, 26.0, 27.0]
    base_winds = [16.0, 16.8, 17.5, 18.0, 18.5, 20.5, 22.0, 23.5, 22.0, 20.5, 19.0, 18.0, 17.5]
    base_dirs = ["NW", "NW", "NW", "NW", "NW", "W", "W", "WNW", "NW", "NW", "N", "N", "NW"]

    for step in range(13):
        ts = f"2026-12-19T08:{step * 10:02d}:00Z" if step < 6 else f"2026-12-19T09:{(step - 6) * 10:02d}:00Z"
        if step >= 12:
            ts = "2026-12-19T10:00:00Z"
        use_f = step % 3 == 1
        use_mph = step % 4 == 2
        temp_val = round(base_temps_c[step] * 9.0 / 5.0 + 32.0, 1) if use_f else base_temps_c[step]
        wind_val = round(base_winds[step] / 1.60934, 1) if use_mph else base_winds[step]
        rec = {
            "step": step,
            "observedAt": ts,
            "stationId": "STN-APP-07",
            "temperature": temp_val,
            "tempUnit": "F" if use_f else "C",
            "humidityPct": None if step in (3, 9) else base_hums[step],
            "windSpeed": wind_val,
            "windUnit": "mph" if use_mph else "kph",
            "windDirection": "NW" if base_dirs[step] == "WNW" else base_dirs[step],
        }
        wx_records.append(rec)
        if step in (2, 7):
            wx_records.append(dict(rec))  # duplicate timestamp

    (raw_dir / "weather_stations.json").write_text(
        json.dumps(wx_records, indent=2), encoding="utf-8"
    )

    # 4) Supplementary Historical Wildfire Records CSV (500 labeled ignition/spread samples + dirty rows)
    hist_path = raw_dir / "historical_wildfires.csv"
    with hist_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["record_id", "row", "col", "temp_c", "humidity_pct", "wind_kph", "ignited"])
        sample_rows: list[list[str]] = []
        for idx in range(420):
            rr = int(rng.integers(0, GRID_SIZE))
            cc = int(rng.integers(0, GRID_SIZE))
            t_c = float(rng.uniform(16.0, 41.0))
            h_pct = float(rng.uniform(11.0, 72.0))
            w_kph = float(rng.uniform(4.0, 44.0))
            ef = float(elev_factor[rr, cc])
            mo = float(moist[rr, cc])
            vg = float(veg[rr, cc])

            logit = (
                -4.35
                + 2.4 * ((100.0 - mo) / 85.0)
                + 1.55 * ef
                + 1.15 * vg
                + 0.065 * (t_c - 22.0)
                - 0.045 * (h_pct - 35.0)
                + 0.042 * w_kph
            )
            prob = 1.0 / (1.0 + math.exp(-logit))
            ignited = 1 if rng.random() < prob else 0

            h_str = "" if idx % 31 == 0 else f"{h_pct:.1f}"
            row_data = [f"HIST-{idx:04d}", str(rr), str(cc), f"{t_c:.1f}", h_str, f"{w_kph:.1f}", str(ignited)]
            writer.writerow(row_data)
            if idx % 20 == 0:
                sample_rows.append(row_data)
        # Add out-of-bounds corrupted records & duplicates
        writer.writerow(["HIST-BAD-1", "72", "15", "30.0", "25.0", "18.0", "1"])
        writer.writerow(["HIST-BAD-2", "-3", "40", "28.0", "30.0", "12.0", "0"])
        for drow in sample_rows[:12]:
            writer.writerow(drow)


def run_preprocessing_pipeline(data_root: Path) -> PreprocessedBundle:
    """
    Execute the reproducible multi-source preprocessing and feature engineering pipeline:
    - Generate raw heterogeneous inputs if missing
    - Deduplicate, standardize units, flag outliers, and spatially impute missing cells
    - Compute slope, aspect, solar exposure, topographic wetness, fuel dryness, and historical prior
    - Persist clean numpy bundle and QA report under data_root/processed
    """
    raw_dir = data_root / "raw"
    processed_dir = data_root / "processed"
    processed_dir.mkdir(parents=True, exist_ok=True)

    required_raw = [
        raw_dir / "dem_elevation_raw.csv",
        raw_dir / "vegetation_fuel_raw.tsv",
        raw_dir / "weather_stations.json",
        raw_dir / "historical_wildfires.csv",
    ]
    if not all(p.exists() for p in required_raw):
        generate_raw_heterogeneous_sources(raw_dir)

    # 1) Parse & clean DEM CSV
    dem_grid = np.full((GRID_SIZE, GRID_SIZE), np.nan, dtype=np.float64)
    dem_seen: set[tuple[int, int]] = set()
    dem_dups = 0
    dem_units_conv = 0
    dem_outliers = 0
    with (raw_dir / "dem_elevation_raw.csv").open("r", encoding="utf-8") as f:
        for rec in csv.DictReader(f):
            rr, cc = int(rec["row"]), int(rec["col"])
            if not (0 <= rr < GRID_SIZE and 0 <= cc < GRID_SIZE):
                dem_outliers += 1
                continue
            if (rr, cc) in dem_seen:
                dem_dups += 1
                continue
            dem_seen.add((rr, cc))
            raw_val = rec["elevation"].strip()
            if not raw_val or raw_val.upper() == "NA":
                continue
            val = float(raw_val)
            if rec["unit"].strip().lower() == "ft":
                val *= 0.3048
                dem_units_conv += 1
            if val < 200.0 or val > 4500.0:
                dem_outliers += 1
                continue
            dem_grid[rr, cc] = val

    elevation, dem_imputed = _spatial_impute_grid(dem_grid)
    elevation = np.round(elevation, 1)

    # 2) Parse & clean Vegetation + Moisture TSV
    veg_grid = np.full((GRID_SIZE, GRID_SIZE), np.nan, dtype=np.float64)
    moist_grid = np.full((GRID_SIZE, GRID_SIZE), np.nan, dtype=np.float64)
    fuel_code = np.ones((GRID_SIZE, GRID_SIZE), dtype=int)
    tsv_seen: set[str] = set()
    tsv_dups = 0
    tsv_units_conv = 0

    with (raw_dir / "vegetation_fuel_raw.tsv").open("r", encoding="utf-8") as f:
        for rec in csv.DictReader(f, delimiter="\t"):
            cid = rec["cell_id"].strip()
            if cid in tsv_seen:
                tsv_dups += 1
                continue
            tsv_seen.add(cid)
            r_str, c_str = cid.split("-")
            rr, cc = int(r_str), int(c_str)
            if not (0 <= rr < GRID_SIZE and 0 <= cc < GRID_SIZE):
                continue

            fuel_key = rec["fuel_type"].strip().lower()
            fuel_code[rr, cc] = FUEL_ALIAS_MAP.get(fuel_key, 1)

            v_raw = rec["vegetation_density"].strip()
            if v_raw and v_raw.upper() != "NA":
                veg_grid[rr, cc] = float(v_raw)

            m_raw = rec["moisture"].strip()
            if m_raw and m_raw.upper() != "NA":
                if m_raw.endswith("%"):
                    moist_grid[rr, cc] = float(m_raw[:-1])
                    tsv_units_conv += 1
                else:
                    m_val = float(m_raw)
                    if m_val <= 1.0:
                        m_val *= 100.0
                        tsv_units_conv += 1
                    moist_grid[rr, cc] = m_val

    vegetation, veg_imputed = _spatial_impute_grid(veg_grid)
    moisture, moist_imputed = _spatial_impute_grid(moist_grid)
    vegetation = np.round(np.clip(vegetation, 0.2, 0.98), 2)
    moisture = np.round(np.clip(moisture, 10.0, 92.0), 1)

    # 3) Parse & clean Weather JSON
    wx_raw = json.loads((raw_dir / "weather_stations.json").read_text(encoding="utf-8"))
    wx_seen: set[str] = set()
    wx_dups = 0
    wx_units_conv = 0
    wx_missing_raw = 0
    cleaned_wx: list[dict[str, Any]] = []
    valid_hums: list[float] = []

    for rec in wx_raw:
        ts = rec["observedAt"]
        if ts in wx_seen:
            wx_dups += 1
            continue
        wx_seen.add(ts)
        temp_c = float(rec["temperature"])
        if rec.get("tempUnit") == "F":
            temp_c = (temp_c - 32.0) * 5.0 / 9.0
            wx_units_conv += 1
        wind_kph = float(rec["windSpeed"])
        if rec.get("windUnit") == "mph":
            wind_kph *= 1.60934
            wx_units_conv += 1
        hum = rec.get("humidityPct")
        if hum is None:
            wx_missing_raw += 1
        else:
            valid_hums.append(float(hum))
        cleaned_wx.append(
            {
                "step": int(rec["step"]),
                "observedAt": ts,
                "temperatureC": round(temp_c, 1),
                "humidityPct": None if hum is None else round(float(hum), 1),
                "windKph": round(wind_kph, 1),
                "windDirection": str(rec["windDirection"]),
            }
        )
    hum_median = round(float(np.median(valid_hums)) if valid_hums else 24.0, 1)
    for rec in cleaned_wx:
        if rec["humidityPct"] is None:
            rec["humidityPct"] = hum_median
    cleaned_wx.sort(key=lambda r: r["step"])

    # 4) Parse & clean Historical Wildfire CSV
    hist_seen: set[str] = set()
    hist_dups = 0
    hist_outliers = 0
    hist_missing = 0
    hist_rows: list[tuple[int, int, float, float, float, int]] = []
    hum_vals_hist: list[float] = []
    raw_hist_tmp: list[tuple[int, int, float, float | None, float, int]] = []

    with (raw_dir / "historical_wildfires.csv").open("r", encoding="utf-8") as f:
        for rec in csv.DictReader(f):
            rid = rec["record_id"].strip()
            if rid in hist_seen:
                hist_dups += 1
                continue
            hist_seen.add(rid)
            rr, cc = int(rec["row"]), int(rec["col"])
            if not (0 <= rr < GRID_SIZE and 0 <= cc < GRID_SIZE):
                hist_outliers += 1
                continue
            h_str = rec["humidity_pct"].strip()
            h_val = None if not h_str else float(h_str)
            if h_val is None:
                hist_missing += 1
            else:
                hum_vals_hist.append(h_val)
            raw_hist_tmp.append(
                (rr, cc, float(rec["temp_c"]), h_val, float(rec["wind_kph"]), int(rec["ignited"]))
            )

    hist_hum_med = float(np.median(hum_vals_hist)) if hum_vals_hist else 32.0
    for rr, cc, t_c, h_val, w_kph, ign in raw_hist_tmp:
        hist_rows.append((rr, cc, t_c, hist_hum_med if h_val is None else h_val, w_kph, ign))

    # 5) Spatial-temporal Feature Engineering
    dz_dy, dz_dx = np.gradient(elevation, CELL_SIZE_M, CELL_SIZE_M)
    slope = np.round(np.degrees(np.arctan(np.hypot(dz_dx, dz_dy))), 1)
    aspect_rad = np.arctan2(-dz_dy, dz_dx)
    # South/west aspect receives higher solar heating in northern hemisphere
    solar_exposure = np.round(0.5 + 0.5 * np.sin(aspect_rad - math.pi * 0.25), 3)

    elev_norm = (elevation - elevation.min()) / (elevation.max() - elevation.min() + 1e-9)
    slope_rad = np.radians(np.clip(slope, 0.5, 65.0))
    topographic_wetness = np.round(
        np.clip((1.0 - elev_norm) * 0.6 + np.log1p(1.0 / np.tan(slope_rad)) * 0.14, 0.05, 1.0),
        3,
    )

    combust = np.array([0.48, 0.88, 1.24, 1.14])[fuel_code]
    fuel_dryness_index = np.round(
        np.clip(((100.0 - moisture) / 100.0) * combust, 0.05, 1.2), 3
    )

    # Spatial historical burn density prior from cleaned wildfire records
    hist_counts = np.zeros((GRID_SIZE, GRID_SIZE), dtype=np.float64)
    hist_ign = np.zeros((GRID_SIZE, GRID_SIZE), dtype=np.float64)
    for rr, cc, _, _, _, ign in hist_rows:
        hist_counts[rr, cc] += 1.0
        hist_ign[rr, cc] += float(ign)

    yy, xx = np.mgrid[0:GRID_SIZE, 0:GRID_SIZE]
    yn = (yy / (GRID_SIZE - 1)) * 2.0 - 1.0
    xn = (xx / (GRID_SIZE - 1)) * 2.0 - 1.0
    hist_prior = np.clip(
        0.48 * np.exp(-(((xn - 0.12) ** 2 + (yn + 0.04) ** 2) / 0.24))
        + 0.32 * elev_norm * (1.0 - moisture / 100.0)
        + 0.20 * (hist_ign / np.maximum(1.0, hist_counts)),
        0.05,
        0.98,
    )

    h_arr = np.array(hist_rows, dtype=np.float64)
    historical_samples = {
        "rows": h_arr[:, 0].astype(int),
        "cols": h_arr[:, 1].astype(int),
        "temp_c": h_arr[:, 2],
        "humidity_pct": h_arr[:, 3],
        "wind_kph": h_arr[:, 4],
        "ignited": h_arr[:, 5].astype(int),
    }

    dataset_qa = [
        {
            "id": "DEM-01",
            "name": "Digital Elevation & Slope Model",
            "source": "dem_elevation_raw.csv (ft→m normalized, 3×3 imputed)",
            "status": "VALIDATED",
            "updatedAt": "2026-12-19",
            "category": "CORE",
            "recordsTotal": GRID_SIZE * GRID_SIZE,
            "missingImputed": dem_imputed + dem_outliers,
            "duplicatesRemoved": dem_dups,
            "resolution": "100m (64×64)",
        },
        {
            "id": "FUEL-01",
            "name": "Vegetation Canopy & Fuel Classification",
            "source": "vegetation_fuel_raw.tsv (aliases & % normalized)",
            "status": "VALIDATED",
            "updatedAt": "2026-12-19",
            "category": "CORE",
            "recordsTotal": GRID_SIZE * GRID_SIZE,
            "missingImputed": veg_imputed + moist_imputed,
            "duplicatesRemoved": tsv_dups,
            "resolution": "100m (64×64)",
        },
        {
            "id": "WX-01",
            "name": "Atmospheric & Fuel Moisture Series",
            "source": "weather_stations.json (°F→°C, mph→km/h standardized)",
            "status": "VALIDATED",
            "updatedAt": "2026-12-19",
            "category": "CORE",
            "recordsTotal": len(cleaned_wx),
            "missingImputed": wx_missing_raw,
            "duplicatesRemoved": wx_dups,
            "resolution": "10 min temporal + 100m grid",
        },
        {
            "id": "SAT-01",
            "name": "Offline Orthorectified Satellite Imagery",
            "source": "Bundled terrain-locked 1024px offline ortho raster",
            "status": "OFFLINE READY",
            "updatedAt": "2026-12-19",
            "category": "CORE",
            "recordsTotal": 1024 * 1024,
            "missingImputed": 0,
            "duplicatesRemoved": 0,
            "resolution": "6.25m ortho (1024×1024)",
        },
        {
            "id": "HIST-01",
            "name": "Historical Wildfire Ignition & Scar Records",
            "source": "historical_wildfires.csv (bounds-checked & imputed)",
            "status": "INGESTED",
            "updatedAt": "2026-12-19",
            "category": "SUPPLEMENTARY",
            "recordsTotal": len(hist_rows),
            "missingImputed": hist_missing,
            "duplicatesRemoved": hist_dups + hist_outliers,
            "resolution": "420 spatial-temporal samples",
        },
    ]

    report = {
        "gridSize": GRID_SIZE,
        "cellResolutionM": CELL_SIZE_M,
        "sourcesProcessed": 4,
        "totalMissingImputed": dem_imputed + veg_imputed + moist_imputed + wx_missing_raw + hist_missing,
        "totalDuplicatesRemoved": dem_dups + tsv_dups + wx_dups + hist_dups,
        "totalUnitConversions": dem_units_conv + tsv_units_conv + wx_units_conv,
        "totalOutliersFlagged": dem_outliers + hist_outliers,
        "engineeredFeatures": [
            "slopeDeg",
            "aspectRad",
            "solarExposure",
            "topographicWetness",
            "fuelDrynessIndex",
            "historicalIgnitionPrior",
        ],
    }

    np.savez_compressed(
        processed_dir / "sector07_features.npz",
        elevation=elevation,
        slope=slope,
        aspect_rad=aspect_rad,
        solar_exposure=solar_exposure,
        topographic_wetness=topographic_wetness,
        moisture=moisture,
        vegetation=vegetation,
        fuel_code=fuel_code,
        fuel_dryness_index=fuel_dryness_index,
        hist_prior=hist_prior,
    )
    (processed_dir / "preprocessing_report.json").write_text(
        json.dumps({"report": report, "datasets": dataset_qa, "weatherSchedule": cleaned_wx}, indent=2),
        encoding="utf-8",
    )

    return PreprocessedBundle(
        elevation=elevation,
        slope=slope,
        aspect_rad=aspect_rad,
        solar_exposure=solar_exposure,
        topographic_wetness=topographic_wetness,
        moisture=moisture,
        vegetation=vegetation,
        fuel_code=fuel_code,
        fuel_dryness_index=fuel_dryness_index,
        hist_prior=hist_prior,
        weather_schedule=cleaned_wx,
        historical_samples=historical_samples,
        dataset_qa=dataset_qa,
        report=report,
    )
