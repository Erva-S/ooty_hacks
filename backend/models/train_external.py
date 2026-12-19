"""Preprocess real external UCI wildfire datasets, train & evaluate genuine ML models,
register the compatible ignition model, and run a paired physics-vs-hybrid check.

Usage (from repository root):
    python -m backend.models.train_external
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from backend.models.predict import HybridEstimator
from backend.models.registry import register_numpy_model
from backend.models.train import NumpyLogisticRegression, NumpyRidgeRegression
from backend.models.validate import classification_metrics, regression_metrics
from backend.preprocessing.ingest import convert_unit
from backend.preprocessing.grid_loader import SyntheticFixtureLoader
from backend.runtime import Session
from backend.simulation.engine import Weather

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "backend" / "data" / "raw" / "external"
PROCESSED_DIR = ROOT / "backend" / "data" / "processed" / "external"
REPORT_PATH = ROOT / "artifacts" / "external_ml" / "training_report.json"

WEATHER_FEATURES = ["temperature_c", "relative_humidity_pct", "wind_speed_m_s", "rain_mm"]
FULL_ALGERIAN_FEATURES = WEATHER_FEATURES + ["ffmc", "dmc", "dc", "isi", "bui", "fwi"]
FOREST_FIRES_FEATURES = ["temperature_c", "relative_humidity_pct", "wind_speed_m_s", "rain_mm", "ffmc", "dmc", "dc", "isi"]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def preprocess_algerian() -> tuple[list[dict], dict]:
    src = RAW_DIR / "uci_algerian_forest_fires" / "Algerian_forest_fires_dataset_UPDATE.csv"
    lines = src.read_text(encoding="utf-8-sig").splitlines()
    region = None
    rows: list[dict] = []
    skipped = 0
    seen = set()
    duplicates = 0
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if "Bejaia Region" in stripped:
            region = "bejaia"
            continue
        if "Sidi-Bel Abbes" in stripped:
            region = "sidi_bel_abbes"
            continue
        if stripped.startswith("day,"):
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) != 14:
            skipped += 1
            continue
        try:
            day, month, year = int(parts[0]), int(parts[1]), int(parts[2])
            date_iso = f"{year:04d}-{month:02d}-{day:02d}"
            temp_c = float(parts[3])
            rh_pct = float(parts[4])
            ws_kmh = float(parts[5])
            rain_mm = float(parts[6])
            ffmc, dmc, dc, isi, bui, fwi = (float(parts[i]) for i in range(7, 13))
            label_raw = parts[13].strip().lower()
            if label_raw not in ("fire", "not fire"):
                skipped += 1
                continue
            label = 1 if label_raw == "fire" else 0
        except ValueError:
            skipped += 1
            continue
        rec = {
            "region": region,
            "date": date_iso,
            "temperature_c": temp_c,
            "relative_humidity_pct": rh_pct,
            "wind_speed_m_s": round(convert_unit(ws_kmh, "km/h", "m/s"), 6),
            "rain_mm": rain_mm,
            "ffmc": ffmc,
            "dmc": dmc,
            "dc": dc,
            "isi": isi,
            "bui": bui,
            "fwi": fwi,
            "fire_label": label,
        }
        key = (rec["region"], rec["date"], rec["temperature_c"], rec["relative_humidity_pct"], rec["wind_speed_m_s"], rec["rain_mm"])
        if key in seen:
            duplicates += 1
            continue
        seen.add(key)
        rows.append(rec)

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    out_csv = PROCESSED_DIR / "algerian_forest_fires_clean.csv"
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    labels = np.array([r["fire_label"] for r in rows])
    summary = {
        "source_file": str(src.relative_to(ROOT).as_posix()),
        "source_sha256": _sha256(src),
        "processed_file": str(out_csv.relative_to(ROOT).as_posix()),
        "rows_clean": len(rows),
        "rows_skipped_malformed": skipped,
        "duplicates_removed": duplicates,
        "unit_conversions": ["wind_speed: km/h -> m/s"],
        "class_distribution": {"fire_1": int(labels.sum()), "not_fire_0": int((labels == 0).sum())},
        "regions": {
            "bejaia": sum(r["region"] == "bejaia" for r in rows),
            "sidi_bel_abbes": sum(r["region"] == "sidi_bel_abbes" for r in rows),
        },
        "date_range": {"min": min(r["date"] for r in rows), "max": max(r["date"] for r in rows)},
    }
    return rows, summary


def preprocess_forest_fires() -> tuple[list[dict], dict]:
    src = RAW_DIR / "uci_forest_fires" / "forestfires.csv"
    reader = csv.DictReader(io.StringIO(src.read_text(encoding="utf-8-sig"), newline=""))
    rows: list[dict] = []
    seen = set()
    duplicates = 0
    for rec in reader:
        fp = tuple(rec[k] for k in reader.fieldnames)
        if fp in seen:
            duplicates += 1
            continue
        seen.add(fp)
        area_ha = float(rec["area"])
        rows.append({
            "grid_x": int(rec["X"]),
            "grid_y": int(rec["Y"]),
            "month": rec["month"],
            "day": rec["day"],
            "temperature_c": float(rec["temp"]),
            "relative_humidity_pct": float(rec["RH"]),
            "wind_speed_m_s": round(convert_unit(float(rec["wind"]), "km/h", "m/s"), 6),
            "rain_mm": float(rec["rain"]),
            "ffmc": float(rec["FFMC"]),
            "dmc": float(rec["DMC"]),
            "dc": float(rec["DC"]),
            "isi": float(rec["ISI"]),
            "area_ha": area_ha,
            "log1p_area_ha": float(np.log1p(area_ha)),
        })

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    out_csv = PROCESSED_DIR / "forestfires_clean.csv"
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    areas = np.array([r["area_ha"] for r in rows])
    summary = {
        "source_file": str(src.relative_to(ROOT).as_posix()),
        "source_sha256": _sha256(src),
        "processed_file": str(out_csv.relative_to(ROOT).as_posix()),
        "rows_clean": len(rows),
        "duplicates_removed": duplicates,
        "unit_conversions": ["wind_speed: km/h -> m/s", "target: log1p(area_ha)"],
        "target_distribution_ha": {
            "min": float(areas.min()),
            "median": float(np.median(areas)),
            "mean": float(areas.mean()),
            "max": float(areas.max()),
            "zero_area_fraction": float(np.mean(areas == 0.0)),
        },
    }
    return rows, summary


class WeatherIgnitionEstimator:
    """Adapter exposing a trained weather-only ignition probability model to HybridEstimator."""

    def __init__(self, model: NumpyLogisticRegression, manifest: dict):
        self.model = model
        self.manifest = manifest

    def predict(self, engine) -> dict:
        w = engine.weather
        # Rain is not modelled in the live Engine.Weather dataclass yet -> explicit 0.0 mm
        x = np.array([[w.temperature_c, w.relative_humidity_pct, w.wind_speed_m_s, 0.0]], dtype=float)
        prob = float(self.model.predict_proba(x)[0, 1])
        # Spatialize scalar weather ignition risk by local fuel availability & moisture susceptibility
        local_susceptibility = np.clip(engine.fuel * (1.0 - engine.moisture), 0.0, 1.0)
        grid_p = np.clip(prob * local_susceptibility, 0.0, 1.0)
        return {
            "kind": "trained_probability",
            "prediction_source": "trained_ml",
            "fallback_active": False,
            "model_id": self.manifest["model_id"],
            "model_version": self.manifest["version"],
            "confidence": float(abs(2.0 * prob - 1.0)),
            "provenance": self.manifest,
            "values": grid_p,
        }


def _run_hybrid_ablation(ignition_est: WeatherIgnitionEstimator) -> dict:
    """Compare physics-only vs hybrid (physics + trained Algerian ignition model) on identical conditions."""
    results = {}
    for name, est in (("physics_only", None), ("hybrid_ml_weight_0_3", HybridEstimator(ignition_est, ml_weight=0.3))):
        burned, spent, travel, contained = [], [], [], 0
        for seed in (1, 2, 3):
            s = Session(
                seed=seed,
                strategy="optimized",
                adaptation=True,
                units=3,
                budget=10.0,
                ignitions=((32, 32),),
                loader=SyntheticFixtureLoader(),
                estimator=est,
            )
            for t in range(20):
                if t == 3:
                    s.engine.weather = Weather(temperature_c=36.0, relative_humidity_pct=18.0, wind_speed_m_s=12.0, wind_from_degrees=90.0)
                s.step()
            m = s.metrics()
            burned.append(m["burned_area_ha"])
            spent.append(m["resource_consumption"])
            travel.append(m["travel_distance_m"])
            if m["contained"]:
                contained += 1
        results[name] = {
            "seeds": [1, 2, 3],
            "mean_burned_area_ha": float(np.mean(burned)),
            "mean_resource_consumption": float(np.mean(spent)),
            "mean_travel_distance_m": float(np.mean(travel)),
            "contained_runs": contained,
        }
    return results


def main() -> int:
    alg_rows, alg_summary = preprocess_algerian()
    ff_rows, ff_summary = preprocess_forest_fires()

    # Chronological split on Algerian dataset (strictly no future leakage)
    alg_sorted = sorted(alg_rows, key=lambda r: (r["date"], r["region"]))
    n = len(alg_sorted)
    t_end, v_end = int(0.70 * n), int(0.85 * n)
    tr_c, va_c, te_c = alg_sorted[:t_end], alg_sorted[t_end:v_end], alg_sorted[v_end:]

    def _xy(rows, feats, target):
        return np.array([[r[c] for c in feats] for r in rows], dtype=float), np.array([r[target] for r in rows], dtype=float)

    # Model 1: Full-feature Logistic Regression (chronological)
    Xtr_f, ytr = _xy(tr_c, FULL_ALGERIAN_FEATURES, "fire_label")
    Xva_f, yva = _xy(va_c, FULL_ALGERIAN_FEATURES, "fire_label")
    Xte_f, yte = _xy(te_c, FULL_ALGERIAN_FEATURES, "fire_label")
    m_full = NumpyLogisticRegression(lr=0.2, l2=1e-2, max_iter=400).fit(Xtr_f, ytr, seed=2026)
    full_val = classification_metrics(yva, m_full.predict_proba(Xva_f)[:, 1])
    full_test = classification_metrics(yte, m_full.predict_proba(Xte_f)[:, 1])

    # Model 2: Full-feature Logistic Regression (Platt calibrated on val)
    m_full_cal = NumpyLogisticRegression(lr=0.2, l2=1e-2, max_iter=400).fit(Xtr_f, ytr, seed=2026)
    m_full_cal.calibrate_platt(Xva_f, yva)
    full_cal_val = classification_metrics(yva, m_full_cal.predict_proba(Xva_f)[:, 1])
    full_cal_test = classification_metrics(yte, m_full_cal.predict_proba(Xte_f)[:, 1])

    # Model 3: Weather-only Logistic Regression (chronological) — DIRECTLY COMPATIBLE WITH FIRELINE ENGINE
    Xtr_w, _ = _xy(tr_c, WEATHER_FEATURES, "fire_label")
    Xva_w, _ = _xy(va_c, WEATHER_FEATURES, "fire_label")
    Xte_w, _ = _xy(te_c, WEATHER_FEATURES, "fire_label")
    m_weather = NumpyLogisticRegression(lr=0.2, l2=1e-2, max_iter=400).fit(Xtr_w, ytr, seed=2026)
    weather_val = classification_metrics(yva, m_weather.predict_proba(Xva_w)[:, 1])
    weather_test = classification_metrics(yte, m_weather.predict_proba(Xte_w)[:, 1])

    # Spatially grouped cross-region evaluation (Bejaia <-> Sidi-Bel Abbes)
    bejaia = [r for r in alg_rows if r["region"] == "bejaia"]
    sba = [r for r in alg_rows if r["region"] == "sidi_bel_abbes"]
    spatial_results = {}
    for split_name, train_r, test_r in (("bejaia_to_sba", bejaia, sba), ("sba_to_bejaia", sba, bejaia)):
        Xtr_s, ytr_s = _xy(train_r, WEATHER_FEATURES, "fire_label")
        Xte_s, yte_s = _xy(test_r, WEATHER_FEATURES, "fire_label")
        ms = NumpyLogisticRegression(lr=0.2, l2=1e-2, max_iter=400).fit(Xtr_s, ytr_s, seed=2026)
        spatial_results[split_name] = classification_metrics(yte_s, ms.predict_proba(Xte_s)[:, 1])

    # Task 2: Forest Fires burned-area regression (spatial holdout on grid_x >= 7)
    ff_train = [r for r in ff_rows if r["grid_x"] < 7]
    ff_test = [r for r in ff_rows if r["grid_x"] >= 7]
    Xtr_r, ytr_r = _xy(ff_train, FOREST_FIRES_FEATURES, "log1p_area_ha")
    Xte_r, yte_r = _xy(ff_test, FOREST_FIRES_FEATURES, "log1p_area_ha")
    m_ridge = NumpyRidgeRegression(l2=10.0).fit(Xtr_r, ytr_r, seed=2026)
    ridge_spatial_test = regression_metrics(yte_r, m_ridge.predict(Xte_r))
    # Naive mean baseline for honest comparison
    mean_pred = np.full_like(yte_r, np.mean(ytr_r))
    ridge_mean_baseline = regression_metrics(yte_r, mean_pred)

    # Register the real observed weather-only ignition model in the local model registry
    reg_record = register_numpy_model(
        m_weather,
        model_id="algerian_ignition_weather_logreg",
        version="1.0.0",
        task="ignition_probability",
        dataset_sha256=alg_summary["source_sha256"],
        feature_names=WEATHER_FEATURES,
        training_config={"algorithm": "logistic_regression", "seed": 2026, "lr": 0.2, "l2": 1e-2, "max_iter": 400},
        validation_metrics=weather_val,
        provenance="observed",
        feature_importance=m_weather.feature_importance(WEATHER_FEATURES),
    )

    # Also register full-feature FWI model for benchmark reference
    reg_full = register_numpy_model(
        m_full_cal,
        model_id="algerian_ignition_full_logreg_platt",
        version="1.0.0",
        task="ignition_probability",
        dataset_sha256=alg_summary["source_sha256"],
        feature_names=FULL_ALGERIAN_FEATURES,
        training_config={"algorithm": "logistic_regression", "seed": 2026, "calibrate": "platt"},
        validation_metrics=full_cal_val,
        provenance="observed",
        feature_importance=m_full_cal.feature_importance(FULL_ALGERIAN_FEATURES),
    )

    # Also register burned-area ridge model (honest negative/weak-signal reference)
    register_numpy_model(
        m_ridge,
        model_id="portugal_burned_area_ridge",
        version="1.0.0",
        task="regional_vulnerability",
        dataset_sha256=ff_summary["source_sha256"],
        feature_names=FOREST_FIRES_FEATURES,
        training_config={"algorithm": "ridge_regression", "seed": 2026, "l2": 10.0, "target": "log1p_area_ha"},
        validation_metrics=ridge_spatial_test,
        provenance="observed",
        feature_importance=m_ridge.feature_importance(FOREST_FIRES_FEATURES),
    )

    # Paired Physics-only vs Hybrid ablation on live Fireline engine
    manifest_dict = {"model_id": reg_record.model_id, "version": reg_record.version, "provenance": "observed"}
    ablation = _run_hybrid_ablation(WeatherIgnitionEstimator(m_weather, manifest_dict))

    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "preprocessing": {
            "algerian_forest_fires": alg_summary,
            "uci_forest_fires": ff_summary,
        },
        "models_trained": {
            "algerian_ignition_full_logreg": {
                "features": FULL_ALGERIAN_FEATURES,
                "split": "chronological_70_15_15",
                "validation": full_val,
                "internal_test": full_test,
                "feature_importance": m_full.feature_importance(FULL_ALGERIAN_FEATURES),
            },
            "algerian_ignition_full_logreg_platt": {
                "features": FULL_ALGERIAN_FEATURES,
                "split": "chronological_70_15_15",
                "validation": full_cal_val,
                "internal_test": full_cal_test,
                "feature_importance": m_full_cal.feature_importance(FULL_ALGERIAN_FEATURES),
            },
            "algerian_ignition_weather_logreg": {
                "features": WEATHER_FEATURES,
                "split": "chronological_70_15_15",
                "validation": weather_val,
                "internal_test": weather_test,
                "spatial_cross_region_test": spatial_results,
                "feature_importance": m_weather.feature_importance(WEATHER_FEATURES),
                "selected_for_fireline_hybrid": True,
                "selection_reason": "Uses only directly observable weather features compatible with the Fireline simulation engine without requiring FWI indices.",
            },
            "portugal_burned_area_ridge": {
                "features": FOREST_FIRES_FEATURES,
                "target": "log1p(area_ha)",
                "split": "spatial_holdout_grid_x_ge_7",
                "train_n": len(ff_train),
                "test_n": len(ff_test),
                "spatial_test": ridge_spatial_test,
                "naive_mean_baseline": ridge_mean_baseline,
                "feature_importance": m_ridge.feature_importance(FOREST_FIRES_FEATURES),
            },
        },
        "hybrid_simulation_ablation": ablation,
        "registered_models": [reg_record.model_id, reg_full.model_id, "portugal_burned_area_ridge"],
        "scientific_caveats": [
            "UCI Algerian Forest Fires is daily point-region data (2 regions, 2012), NOT 100 m / 10-minute gridded wildfire spread.",
            "Spatialization in WeatherIgnitionEstimator multiplies the scalar weather ignition probability by local fuel*(1-moisture); it is a scale-compatibility bridge, not a trained spatial CNN.",
            "UCI Forest Fires burned area is notoriously noisy and heavily zero-inflated; reported MAE/RMSE/R2 reflect actual measured weak predictive signal.",
            "Google Research Next Day Wildfire Spread (64x64, 1 km, daily) remains recommended for true spatial propagation learning once Kaggle credentials are provided.",
        ],
    }

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "report_path": str(REPORT_PATH.relative_to(ROOT).as_posix()),
        "algerian_rows": alg_summary["rows_clean"],
        "forest_fires_rows": ff_summary["rows_clean"],
        "weather_test_roc_auc": weather_test["roc_auc"],
        "weather_test_f1": weather_test["f1"],
        "full_test_roc_auc": full_test["roc_auc"],
        "full_test_f1": full_test["f1"],
        "spatial_bejaia_to_sba_auc": spatial_results["bejaia_to_sba"]["roc_auc"],
        "spatial_sba_to_bejaia_auc": spatial_results["sba_to_bejaia"]["roc_auc"],
        "ridge_spatial_rmse": ridge_spatial_test["rmse"],
        "hybrid_ablation": ablation,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
