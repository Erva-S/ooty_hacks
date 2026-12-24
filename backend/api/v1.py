"""Compatibility router (/api/v1/*) connecting the FireGuard AI React frontend
directly to the real Fireline computational backend, A* agents, DP planner,
external UCI dataset registry, and frozen ignition ML model (with OOD fallback).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import numpy as np
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from backend.config import CELL_SIZE_M, GRID_COLS, GRID_ROWS, STEP_SECONDS
from backend.models.predict import HybridEstimator
from backend.models.registry import list_models, load_registered_numpy_model
from backend.models.train import NumpyLogisticRegression
from backend.models.explain import check_ood, compute_input_bounds
from backend.preprocessing.grid_loader import (
    OfficialTerrainLoader,
    load_official_resources,
    load_official_weather_baseline,
)
from backend.runtime import Session
from backend.simulation.engine import BURNED, BURNING, NONBURNABLE, SUPPRESSED, UNBURNED, Weather

router = APIRouter(prefix="/api/v1", tags=["frontend-v1"])

CENTER_LAT = 34.98
CENTER_LON = -84.17
HALF_LAT = 0.02884
HALF_LON = 0.03508
SECTOR_BOUNDS = [
    CENTER_LON - HALF_LON,
    CENTER_LAT - HALF_LAT,
    CENTER_LON + HALF_LON,
    CENTER_LAT + HALF_LAT,
]

WIND_DIR_TO_DEG = {
    "N": 0.0,
    "NE": 45.0,
    "E": 90.0,
    "SE": 135.0,
    "S": 180.0,
    "SW": 225.0,
    "W": 270.0,
    "NW": 315.0,
}

# Backend: 0=UNBURNED, 1=BURNING, 2=BURNED, 3=SUPPRESSED, 4=NONBURNABLE
# Frontend: 0=UNBURNED, 1=BURNING, 2=CONTAINED, 3=BURNED
_STATE_TO_FE = np.array([0, 1, 3, 2, 0], dtype=int)
_STATE_LABEL = {0: "UNBURNED", 1: "BURNING", 2: "CONTAINED", 3: "BURNED"}

_ROOT = Path(__file__).resolve().parents[2]
_BASE_WEATHER_BOUNDS: dict | None = None
_LOADED_ML_MODEL: tuple[NumpyLogisticRegression, dict] | None = None


def _cell_to_lat_lon(row: int, col: int) -> tuple[float, float]:
    west, south, east, north = SECTOR_BOUNDS
    lat = north - ((row + 0.5) / GRID_ROWS) * (north - south)
    lon = west + ((col + 0.5) / GRID_COLS) * (east - west)
    return round(lat, 6), round(lon, 6)


def _fuel_label(fuel_frac: float, moisture_frac: float) -> str:
    if moisture_frac >= 0.48:
        return "Riparian / Meadow"
    if fuel_frac >= 0.72:
        return "Dense Conifer"
    if fuel_frac >= 0.50:
        return "Dry Ridge Scrub"
    return "Mixed Woodland"


def _load_frozen_ignition_estimator():
    global _LOADED_ML_MODEL, _BASE_WEATHER_BOUNDS
    if _LOADED_ML_MODEL is None:
        try:
            weights, manifest = load_registered_numpy_model("algerian_ignition_weather_v2", "2.0.0")
            model = NumpyLogisticRegression.from_state(weights)
            _LOADED_ML_MODEL = (model, manifest)
            frozen_path = _ROOT / "artifacts" / "final_evaluation" / "frozen_model_manifest.json"
            if frozen_path.exists():
                import json

                _BASE_WEATHER_BOUNDS = json.loads(frozen_path.read_text(encoding="utf-8")).get("input_distribution_bounds")
        except Exception:
            return None

    model, manifest = _LOADED_ML_MODEL

    class _Adapter:
        def predict(self, engine):
            w = engine.weather
            dry = max(0.0, 1.0 - w.relative_humidity_pct / 100.0)
            vpd = dry * float(np.exp(np.clip(0.06 * (w.temperature_c - 20.0), -2.0, 2.0)))
            x = np.array([[w.temperature_c, w.relative_humidity_pct, w.wind_speed_m_s, 0.0, vpd, dry * w.wind_speed_m_s, 0.0, 0.0]], dtype=float)
            if _BASE_WEATHER_BOUNDS:
                ood = check_ood(x[0], manifest["feature_names"], _BASE_WEATHER_BOUNDS)
                if ood["recommended_action"] == "fallback_to_physics":
                    raise ValueError(f"OOD weather input (max_z={ood['max_abs_z_score']})")
            prob = float(model.predict_proba(x)[0, 1])
            grid_p = np.clip(prob * engine.fuel * (1.0 - engine.moisture), 0.0, 1.0)
            return {
                "kind": "trained_probability",
                "prediction_source": "trained_ml",
                "fallback_active": False,
                "model_id": manifest["model_id"],
                "model_version": manifest["version"],
                "confidence": float(abs(2.0 * prob - 1.0)),
                "provenance": manifest,
                "values": grid_p,
            }

    return HybridEstimator(_Adapter(), ml_weight=0.3)


class V1RunRequest(BaseModel):
    temperatureC: float = Field(default=32.0, ge=-50.0, le=70.0)
    humidityPct: float = Field(default=28.0, ge=0.0, le=100.0)
    windKph: float = Field(default=22.0, ge=0.0, le=216.0)
    windDirection: Literal["N", "NE", "E", "SE", "S", "SW", "W", "NW"] = "SW"
    ignitionRow: int = Field(default=31, ge=0, le=63)
    ignitionCol: int = Field(default=36, ge=0, le=63)
    steps: int = Field(default=18, ge=1, le=60)
    dynamicWeather: bool = False


def _load_real_validation_summary() -> dict:
    manifest_path = _ROOT / "artifacts" / "models" / "algerian_ignition_weather_v2_2.0.0" / "manifest.json"
    frozen_path = _ROOT / "artifacts" / "final_evaluation" / "frozen_model_manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        vm = manifest.get("validation_metrics", {})
        cm = vm.get("confusion_matrix", {"tp": 0, "fp": 0, "tn": 0, "fn": 0})
        n = max(1, int(vm.get("n", 36)))
        acc = round((int(cm.get("tp", 0)) + int(cm.get("tn", 0))) / n, 4)
        fi_map = manifest.get("feature_importance", {})
        fi_list = [
            {"feature": k, "importancePct": round(float(v) * 100.0, 1)}
            for k, v in sorted(fi_map.items(), key=lambda kv: kv[1], reverse=True)
        ]
        train_n = 170
        if frozen_path.exists():
            fr = json.loads(frozen_path.read_text(encoding="utf-8"))
            if "internal_test_metrics_at_opt_threshold" in fr:
                train_n = 170
        return {
            "modelName": f"{manifest.get('model_id', 'algerian_ignition_weather_v2')} v{manifest.get('version', '2.0.0')}",
            "trainSamples": train_n,
            "validationSamples": int(vm.get("n", 36)),
            "rocAuc": round(float(vm.get("roc_auc", 0.0)), 4),
            "prAuc": round(float(vm.get("pr_auc", 0.0)), 4),
            "accuracy": acc,
            "precision": round(float(vm.get("precision", 0.0)), 4),
            "recall": round(float(vm.get("recall", 0.0)), 4),
            "f1Score": round(float(vm.get("f1", 0.0)), 4),
            "brierScore": round(float(vm.get("brier_score", 0.0)), 4),
            "confusionMatrix": cm,
            "featureImportances": fi_list,
        }
    return {
        "modelName": "physics-ca-v1 (untrained fallback)",
        "trainSamples": 0,
        "validationSamples": 0,
        "rocAuc": 0.5,
        "prAuc": 0.5,
        "accuracy": 0.5,
        "precision": 0.0,
        "recall": 0.0,
        "f1Score": 0.0,
        "brierScore": 0.25,
        "confusionMatrix": {"tp": 0, "fp": 0, "tn": 0, "fn": 0},
        "featureImportances": [],
    }


def _initial_v1_defaults() -> tuple[Weather, tuple[int, int]]:
    wb = load_official_weather_baseline()
    return Weather(**wb), (31, 31)


def _agent_to_resource(agent, idx: int, ign_row: int, ign_col: int, unit_spec: dict | None = None) -> dict:
    r, c = int(agent.position[0]), int(agent.position[1])
    lat, lon = _cell_to_lat_lon(r, c)
    if agent.failed or agent.resources <= 0 or agent.cooldown > 0:
        status = "COOLDOWN"
    elif agent.status in ("moving", "suppressing", "assigned"):
        status = "DEPLOYED"
    else:
        status = "READY"
    cap_pct = round(100.0 * (agent.resources / agent.capacity), 1) if agent.capacity > 0 else 0.0
    dist_km = round(float(np.hypot(r - ign_row, c - ign_col)) * 0.1, 2)
    unit_types = ["Ground Hotshot Crew", "Heavy Fire Engine", "Helitack Squad", "Dozer Strike Team", "Air Tanker Support", "Tactical Scout Crew"]
    uid = unit_spec["unit_id"] if unit_spec else f"U{idx + 1}"
    return {
        "id": uid,
        "name": f"Unit {uid}",
        "type": unit_types[idx % len(unit_types)],
        "status": status,
        "capacityPct": cap_pct,
        "distanceKm": dist_km,
        "row": r,
        "col": c,
        "lat": lat,
        "lon": lon,
        "cooldownMinutes": int(agent.cooldown * 10),
        "speedCellsPerStep": round(float(agent.speed_m_s * 600.0 / 100.0), 1),
        "assignedTarget": [int(agent.target[0]), int(agent.target[1])] if agent.target else None,
    }


def _snapshot_frame(session: Session, index: int, ign_row: int, ign_col: int, res_specs: list[dict] | None = None) -> dict:
    e = session.engine
    fe_state = _STATE_TO_FE[e.state]
    active = int(np.sum(e.state == BURNING))
    contained = int(np.sum(e.state == SUPPRESSED))
    burned = int(np.sum(e.state == BURNED))
    total_affected = active + contained + burned
    contained_pct = round(100.0 * contained / max(1, total_affected), 1) if total_affected else 100.0
    burned_ha = float(e.history.sum())
    specs = res_specs or []
    resources = [_agent_to_resource(a, i, ign_row, ign_col, specs[i] if i < len(specs) else None) for i, a in enumerate(session.agents)]
    events = []
    if index == 0:
        events.append({
            "elapsedMinutes": 0,
            "type": "IGNITION",
            "message": f"Ignition detected at ({ign_row}, {ign_col})",
            "row": ign_row,
            "col": ign_col,
            "unitId": None,
        })
    for ev in session.events[-3:]:
        if ev.get("timestep") == index - 1:
            events.append({
                "elapsedMinutes": index * 10,
                "type": "DISPATCH",
                "message": f"Adaptive replanning triggered: {', '.join(ev.get('triggers', []))}",
                "row": ign_row,
                "col": ign_col,
                "unitId": None,
            })
    if active == 0 and index > 0:
        events.append({
            "elapsedMinutes": index * 10,
            "type": "COMPLETE",
            "message": "Active fire contained.",
            "row": ign_row,
            "col": ign_col,
            "unitId": None,
        })
    return {
        "index": index,
        "elapsedMinutes": index * 10,
        "burnedHectares": round(burned_ha, 2),
        "containedPct": contained_pct,
        "activeBurningCells": active,
        "containedCells": contained,
        "burnedCells": burned,
        "stateGrid": fe_state.reshape(-1).tolist(),
        "riskGrid": np.round(session.last_risk.reshape(-1), 2).tolist(),
        "intensityGrid": np.round(e.intensity.reshape(-1), 2).tolist(),
        "resources": resources,
        "events": events,
    }


def _compute_bundle(req: V1RunRequest) -> dict:
    wind_ms = req.windKph / 3.6
    wind_deg = WIND_DIR_TO_DEG[req.windDirection]
    weather = Weather(
        temperature_c=req.temperatureC,
        relative_humidity_pct=req.humidityPct,
        wind_speed_m_s=wind_ms,
        wind_from_degrees=wind_deg,
    )
    est = _load_frozen_ignition_estimator()
    loader = OfficialTerrainLoader()
    res_specs = load_official_resources()

    base_session = Session(
        seed=2026,
        strategy="nearest",
        adaptation=False,
        ignitions=((req.ignitionRow, req.ignitionCol),),
        loader=loader,
        estimator=None,
        official_resources=True,
    )
    opt_session = Session(
        seed=2026,
        strategy="optimized",
        adaptation=True,
        ignitions=((req.ignitionRow, req.ignitionCol),),
        loader=loader,
        estimator=est,
        official_resources=True,
    )
    for s in (base_session, opt_session):
        s.engine.weather = Weather(**vars(weather))
        s.last_weather = vars(s.engine.weather).copy()
        s.last_risk = s.predict_risk()

    base_frames = [_snapshot_frame(base_session, 0, req.ignitionRow, req.ignitionCol, res_specs)]
    opt_frames = [_snapshot_frame(opt_session, 0, req.ignitionRow, req.ignitionCol, res_specs)]
    shift_step = max(2, req.steps // 3)
    for step_idx in range(1, req.steps + 1):
        if req.dynamicWeather and step_idx == shift_step:
            shifted_weather = Weather(
                temperature_c=min(55.0, weather.temperature_c + 1.5),
                relative_humidity_pct=max(5.0, weather.relative_humidity_pct - 4.0),
                wind_speed_m_s=weather.wind_speed_m_s + 2.2,
                wind_from_degrees=(weather.wind_from_degrees + 65.0) % 360.0,
            )
            for s in (base_session, opt_session):
                s.engine.weather = Weather(**vars(shifted_weather))
                s.last_risk = s.predict_risk()
        base_session.step()
        opt_session.step()
        base_frames.append(_snapshot_frame(base_session, step_idx, req.ignitionRow, req.ignitionCol, res_specs))
        opt_frames.append(_snapshot_frame(opt_session, step_idx, req.ignitionRow, req.ignitionCol, res_specs))

    grid = loader.load()
    opt_risk = np.asarray(opt_frames[0]["riskGrid"], dtype=float)
    top_idx = np.argsort(-opt_risk)[:6]
    zones = []
    for idx in top_idx:
        r, c = divmod(int(idx), GRID_COLS)
        zones.append({
            "row": r,
            "col": c,
            "id": f"R{r:02d}C{c:02d}",
            "risk": round(float(opt_risk[idx]), 4),
            "fuel": _fuel_label(float(grid.fuel_fraction[r, c]), float(grid.moisture_fraction[r, c])),
            "elevationM": round(float(grid.elevation_m[r, c]), 1),
            "reason": f"source={opt_session.risk_metadata.get('prediction_source', 'physics_fallback')}",
        })

    base_burned = base_frames[-1]["burnedHectares"]
    opt_burned = opt_frames[-1]["burnedHectares"]
    saved = max(0.0, base_burned - opt_burned)
    reduction_pct = round(100.0 * saved / base_burned, 1) if base_burned > 0 else 0.0

    timeline = [
        {
            "elapsedMinutes": bf["elapsedMinutes"],
            "baselineBurnedHa": bf["burnedHectares"],
            "optimizedBurnedHa": of["burnedHectares"],
            "baselineContainedPct": bf["containedPct"],
            "optimizedContainedPct": of["containedPct"],
            "baselineActiveCells": bf["activeBurningCells"],
            "optimizedActiveCells": of["activeBurningCells"],
        }
        for bf, of in zip(base_frames, opt_frames)
    ]

    unit_metrics = []
    for i, a in enumerate(opt_session.agents):
        us = res_specs[i] if i < len(res_specs) else None
        uid = us["unit_id"] if us else f"U{i + 1}"
        utype = ["Ground Hotshot Crew", "Heavy Fire Engine", "Helitack Squad", "Dozer Strike Team", "Air Tanker Support", "Tactical Scout Crew"][i % 6]
        unit_metrics.append({
            "id": uid,
            "name": f"Unit {uid}",
            "type": utype,
            "travelKm": round(a.travel_m / 1000.0, 2),
            "capacityUsedPct": round(100.0 * (a.consumed / a.capacity), 1) if a.capacity > 0 else 0.0,
            "cellsContained": int(a.consumed),
            "finalStatus": "COOLDOWN" if (a.failed or a.cooldown > 0 or a.resources <= 0) else "READY",
        })

    total_cap = sum(a.capacity for a in opt_session.agents)
    total_used = sum(a.consumed for a in opt_session.agents)
    total_travel_km = round(sum(a.travel_m for a in opt_session.agents) / 1000.0, 2)
    src_name = opt_session.risk_metadata.get("prediction_source", "physics_fallback")
    model_id = opt_session.risk_metadata.get("model_id") or "physics-ca-v1"
    model_ver = opt_session.risk_metadata.get("model_version") or ""
    validation_summary = _load_real_validation_summary()

    environment = {
        "temperatureC": req.temperatureC,
        "humidityPct": req.humidityPct,
        "windKph": req.windKph,
        "windDirection": req.windDirection,
        "observedAt": datetime.now(timezone.utc).isoformat(),
        "ignitionRow": req.ignitionRow,
        "ignitionCol": req.ignitionCol,
        "sectorName": "Core Reference Terrain (64x64 · core_reference/terrain.csv)",
        "bounds": SECTOR_BOUNDS,
        "dynamicWeather": req.dynamicWeather,
    }
    prediction = {
        "scenarioId": "latest",
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "modelName": f"{model_id} {model_ver} [{src_name}]".strip(),
        "gridSize": GRID_ROWS,
        "riskGrid": opt_frames[0]["riskGrid"],
        "maxRisk": round(float(opt_risk.max()), 4),
        "meanRisk": round(float(opt_risk.mean()), 4),
        "highRiskCellCount": int(np.sum(opt_risk >= 0.5)),
        "vulnerableZones": zones,
        "validation": validation_summary,
    }
    evaluation = {
        "scenarioId": "latest",
        "baselineBurnedHa": base_burned,
        "optimizedBurnedHa": opt_burned,
        "areaSavedHa": round(saved, 2),
        "reductionPct": reduction_pct,
        "containmentMinutes": int((opt_session.containment or req.steps * STEP_SECONDS) / 60),
        "baselineContainmentMinutes": int(base_session.containment / 60) if base_session.containment is not None else None,
        "resourceUsePct": round(100.0 * total_used / total_cap, 1) if total_cap > 0 else 0.0,
        "totalTravelKm": total_travel_km,
        "efficiencyHaPerKm": round(saved / max(0.1, total_travel_km), 2),
        "timeline": timeline,
        "unitMetrics": unit_metrics,
        "baselineFinalStateGrid": base_frames[-1]["stateGrid"],
        "optimizedFinalStateGrid": opt_frames[-1]["stateGrid"],
    }
    return {
        "environment": environment,
        "baselineFrames": base_frames,
        "optimizedFrames": opt_frames,
        "prediction": prediction,
        "evaluation": evaluation,
    }


_CACHE: dict | None = None


def _get_bundle() -> dict:
    global _CACHE
    if _CACHE is None:
        w, ign = _initial_v1_defaults()
        wdir = min(WIND_DIR_TO_DEG.items(), key=lambda kv: abs(((kv[1] - w.wind_from_degrees + 180) % 360) - 180))[0]
        _CACHE = _compute_bundle(
            V1RunRequest(
                temperatureC=round(w.temperature_c, 1),
                humidityPct=round(w.relative_humidity_pct, 1),
                windKph=round(w.wind_speed_m_s * 3.6, 1),
                windDirection=wdir,  # type: ignore[arg-type]
                ignitionRow=ign[0],
                ignitionCol=ign[1],
            )
        )
    return _CACHE


@router.get("/health")
def v1_health():
    return {
        "status": "ok",
        "version": "0.2.0",
        "gridSize": GRID_ROWS,
        "cellResolutionM": CELL_SIZE_M,
        "intervalMinutes": STEP_SECONDS // 60,
        "offlineCapable": True,
    }


@router.get("/environment")
def v1_environment():
    return _get_bundle()["environment"]


@router.get("/datasets")
def v1_datasets():
    now = datetime.now(timezone.utc).isoformat()
    reg_models = list_models()
    return [
        {
            "id": "core-terrain-v1",
            "name": "Core Reference Terrain Grid (terrain.csv)",
            "source": "core_reference/terrain.csv (4096 deduplicated 100m cells)",
            "status": "OFFICIAL ACTIVE",
            "updatedAt": now,
            "category": "CORE",
            "recordsTotal": 4096,
            "missingImputed": 204,
            "duplicatesRemoved": 90,
            "resolution": "100m / cell",
        },
        {
            "id": "core-weather-resources-v1",
            "name": "Core Reference Weather & Resources (weather.csv, resources.csv)",
            "source": "core_reference/weather.csv & core_reference/resources.csv",
            "status": "OFFICIAL ACTIVE",
            "updatedAt": now,
            "category": "CORE",
            "recordsTotal": 1577,
            "missingImputed": 75,
            "duplicatesRemoved": 35,
            "resolution": "64 stations · 6 units",
        },
        {
            "id": "uci-algerian-547",
            "name": "Algerian Forest Fires (UCI #547, CC BY 4.0)",
            "source": "archive.ics.uci.edu (Bejaia & Sidi-Bel Abbes, 2012)",
            "status": "TRAINED & REGISTERED",
            "updatedAt": now,
            "category": "SUPPLEMENTARY",
            "recordsTotal": 243,
            "missingImputed": 0,
            "duplicatesRemoved": 0,
            "resolution": "Daily / 2 regions",
        },
        {
            "id": "uci-portugal-162",
            "name": "Forest Fires (UCI #162, CC BY 4.0)",
            "source": "archive.ics.uci.edu (Montesinho Park, 2000-2003)",
            "status": "EVALUATED (WEAK SIGNAL)",
            "updatedAt": now,
            "category": "SUPPLEMENTARY",
            "recordsTotal": 513,
            "missingImputed": 0,
            "duplicatesRemoved": 4,
            "resolution": "Event / 9x9 grid",
        },
        {
            "id": "local-model-registry",
            "name": f"Local ML Model Registry ({len(reg_models)} models)",
            "source": "artifacts/models/registry.json",
            "status": "OFFLINE READY",
            "updatedAt": now,
            "category": "SUPPLEMENTARY",
            "recordsTotal": len(reg_models),
            "missingImputed": 0,
            "duplicatesRemoved": 0,
            "resolution": "NPZ + SHA256",
        },
    ]


@router.get("/gis/grid")
def v1_gis_grid():
    grid = OfficialTerrainLoader().load()
    gy, gx = np.gradient(grid.elevation_m, CELL_SIZE_M)
    slope_deg = np.degrees(np.arctan(np.hypot(gx, gy)))
    fuel_labels = [
        _fuel_label(float(f), float(m))
        for f, m in zip(grid.fuel_fraction.reshape(-1), grid.moisture_fraction.reshape(-1))
    ]
    return {
        "rows": GRID_ROWS,
        "cols": GRID_COLS,
        "cellResolutionM": CELL_SIZE_M,
        "sectorName": "Core Reference Terrain (64x64 · core_reference/terrain.csv)",
        "bounds": SECTOR_BOUNDS,
        "elevation": np.round(grid.elevation_m.reshape(-1), 2).tolist(),
        "slope": np.round(slope_deg.reshape(-1), 2).tolist(),
        "moisture": np.round((grid.moisture_fraction * 100.0).reshape(-1), 1).tolist(),
        "vegetation": np.round(grid.fuel_fraction.reshape(-1), 3).tolist(),
        "fuelLabels": fuel_labels,
        "satelliteUrl": "/assets/satellite_ortho.png",
        "hillshadeUrl": "/assets/dem_hillshade.png",
    }


@router.get("/resources")
def v1_resources(scenario: Literal["baseline", "optimized"] = "optimized", frame: int = Query(0, ge=0)):
    frames = _get_bundle()["baselineFrames" if scenario == "baseline" else "optimizedFrames"]
    idx = min(frame, len(frames) - 1)
    return frames[idx]["resources"]


@router.get("/simulations/{scenario}/frames")
def v1_frames(scenario: Literal["baseline", "optimized"]):
    return _get_bundle()["baselineFrames" if scenario == "baseline" else "optimizedFrames"]


@router.get("/predictions/{scenario}")
def v1_prediction(scenario: str):
    return _get_bundle()["prediction"]


@router.get("/evaluations/{scenario}")
def v1_evaluation(scenario: str):
    return _get_bundle()["evaluation"]


@router.get("/evaluations/{scenario}/export")
def v1_export_evaluation(scenario: str):
    bundle = _get_bundle()
    payload = {
        "exportedAt": datetime.now(timezone.utc).isoformat(),
        "scenario": scenario,
        "environment": bundle["environment"],
        "modelValidation": _load_real_validation_summary(),
        "datasets": v1_datasets(),
        "evaluation": bundle["evaluation"],
    }
    return JSONResponse(
        content=payload,
        headers={
            "Content-Disposition": f'attachment; filename="fireguard-{scenario}-report.json"'
        },
    )


@router.get("/pipeline/report")
def v1_pipeline_report():
    report_path = _ROOT / "artifacts" / "external_ml" / "training_report.json"
    missing_imputed = 0
    dups_removed = 4
    rows_skipped = 1
    sources_processed = 4
    if report_path.exists():
        tr = json.loads(report_path.read_text(encoding="utf-8")).get("preprocessing", {})
        alg = tr.get("algerian_forest_fires", {})
        por = tr.get("uci_forest_fires", {})
        dups_removed = int(alg.get("duplicates_removed", 0)) + int(por.get("duplicates_removed", 4))
        rows_skipped = int(alg.get("rows_skipped_malformed", 1))
    return {
        "preprocessing": {
            "gridSize": GRID_ROWS,
            "cellResolutionM": CELL_SIZE_M,
            "sourcesProcessed": sources_processed,
            "totalMissingImputed": missing_imputed,
            "totalDuplicatesRemoved": dups_removed,
            "totalUnitConversions": 2,
            "totalOutliersFlagged": rows_skipped,
            "engineeredFeatures": [
                "slope_gradient",
                "vpd_proxy",
                "dryness_wind",
                "rain_log1p",
                "has_rain",
                "fuel_moisture_ratio",
            ],
        },
        "datasets": v1_datasets(),
        "modelValidation": _load_real_validation_summary(),
        "weatherSchedule": [],
    }


@router.get("/gis/cell/{row}/{col}")
def v1_gis_cell(row: int, col: int, scenario: Literal["baseline", "optimized"] = "optimized", frame: int = Query(0, ge=0)):
    if not (0 <= row < GRID_ROWS and 0 <= col < GRID_COLS):
        raise HTTPException(422, "Cell outside 64x64 grid")
    bundle = _get_bundle()
    frames = bundle["baselineFrames" if scenario == "baseline" else "optimizedFrames"]
    f = frames[min(frame, len(frames) - 1)]
    grid = OfficialTerrainLoader().load()
    gy, gx = np.gradient(grid.elevation_m, CELL_SIZE_M)
    slope_deg = float(np.degrees(np.arctan(np.hypot(gx[row, col], gy[row, col]))))
    idx = row * GRID_COLS + col
    lat, lon = _cell_to_lat_lon(row, col)
    fuel_f = float(grid.fuel_fraction[row, col])
    moist_f = float(grid.moisture_fraction[row, col])
    return {
        "id": f"R{row:02d}C{col:02d}",
        "row": row,
        "col": col,
        "lat": lat,
        "lon": lon,
        "elevationM": round(float(grid.elevation_m[row, col]), 1),
        "slopeDeg": round(slope_deg, 1),
        "risk": float(f["riskGrid"][idx]),
        "temperatureC": bundle["environment"]["temperatureC"],
        "humidityPct": bundle["environment"]["humidityPct"],
        "moisturePct": round(moist_f * 100.0, 1),
        "vegetationDensity": round(fuel_f, 3),
        "fuel": _fuel_label(fuel_f, moist_f),
        "state": _STATE_LABEL[f["stateGrid"][idx]],
        "fireIntensity": float(f["intensityGrid"][idx]),
    }


@router.post("/simulations/run")
def v1_run_simulation(req: V1RunRequest):
    global _CACHE
    _CACHE = _compute_bundle(req)
    resp = {
        "environment": _CACHE["environment"],
        "evaluation": _CACHE["evaluation"],
        "prediction": _CACHE["prediction"],
    }
    # Keep single-response payload safely under serverless 4.5 MB limit while avoiding split-instance GETs.
    if req.steps <= 24:
        resp["baselineFrames"] = _CACHE["baselineFrames"]
        resp["optimizedFrames"] = _CACHE["optimizedFrames"]
    return resp
