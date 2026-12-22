"""Dedicated FastAPI router for Bonus Mission: THE BLACKOUT (/api/blackout/*)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException

from backend.blackout.data import load_blackout_bundle
from backend.blackout.engine import BlackoutModel

router = APIRouter(prefix="/api/blackout", tags=["bonus-blackout"])

_ROOT = Path(__file__).resolve().parents[2]
_REPORTS = _ROOT / "reports" / "blackout"
_STATE: dict = {}


def _get_model() -> BlackoutModel:
    if "model" not in _STATE:
        bundle = load_blackout_bundle()
        model = BlackoutModel(bundle)
        model.fit_cal01_models()
        _STATE["bundle"] = bundle
        _STATE["model"] = model
    return _STATE["model"]


@router.get("/status")
def blackout_status():
    summary_path = _REPORTS / "summary.json"
    if not summary_path.exists():
        raise HTTPException(503, "BLACKOUT reports not generated yet; run python -m backend.blackout.run")
    return json.loads(summary_path.read_text(encoding="utf-8"))


@router.get("/audit")
def blackout_audit():
    audit_path = _REPORTS / "data_audit.json"
    if not audit_path.exists():
        raise HTTPException(503, "BLACKOUT audit report not generated yet")
    return json.loads(audit_path.read_text(encoding="utf-8"))


@router.get("/calibration")
def blackout_calibration():
    cal_path = _REPORTS / "cal01_evaluation.json"
    if not cal_path.exists():
        raise HTTPException(503, "CAL01 evaluation report not generated yet")
    return json.loads(cal_path.read_text(encoding="utf-8"))


@router.get("/scenarios")
def blackout_scenarios():
    model = _get_model()
    b = model.bundle
    out = []
    for _, row in b.scenarios.iterrows():
        sid = str(row["scenario_id"])
        cps = sorted(b.checkpoints[b.checkpoints["scenario_id"] == sid]["cutoff_step"].astype(int).tolist())
        out.append({
            "scenario_id": sid,
            "split": str(row["split"]),
            "initial_step": int(row["initial_step"]),
            "last_truth_step": int(row["last_truth_step"]),
            "initial_ignition_cell": str(row["initial_ignition_cell"]),
            "checkpoints": cps,
        })
    return {"scenarios": out, "resources": b.resources, "causality_rule": "available_step <= cutoff_step"}


@router.get("/checkpoint/{scenario_id}/{cutoff_step}")
def blackout_checkpoint(scenario_id: Literal["CAL01", "BLIND01", "BLIND02"], cutoff_step: int):
    model = _get_model()
    valid_steps = model.bundle.checkpoints[model.bundle.checkpoints["scenario_id"] == scenario_id]["cutoff_step"].astype(int).tolist()
    if cutoff_step not in valid_steps:
        raise HTTPException(404, f"Invalid cutoff_step {cutoff_step} for {scenario_id}; valid: {valid_steps}")
    out = model.reconstruct_and_forecast(scenario_id, cutoff_step)
    return {
        "scenario_id": out["scenario_id"],
        "cutoff_step": out["cutoff_step"],
        "cutoff_minute": out["cutoff_minute"],
        "causal_thermal_packets": out["causal_thermal_packets"],
        "observed_cells_count": out["observed_cells_count"],
        "sensor_conflicts_detected": out["sensor_conflicts_detected"],
        "wind_estimate": out["wind_estimate"],
        "source_reliability": out["source_reliability"],
        "p_burning_now": out["p_burning_now"].round(5).tolist(),
        "p_affected_now": out["p_affected_now"].round(5).tolist(),
        "p_new_30m": out["p_new_30m"].round(5).tolist(),
        "p_new_60m": out["p_new_60m"].round(5).tolist(),
        "uncertainty": out["uncertainty"].round(5).tolist(),
        "dispatch_plan": out["dispatch_plan"],
    }


@router.get("/dispatch/{scenario_id}/{cutoff_step}")
def blackout_dispatch(scenario_id: Literal["CAL01", "BLIND01", "BLIND02"], cutoff_step: int):
    model = _get_model()
    valid_steps = model.bundle.checkpoints[model.bundle.checkpoints["scenario_id"] == scenario_id]["cutoff_step"].astype(int).tolist()
    if cutoff_step not in valid_steps:
        raise HTTPException(404, f"Invalid cutoff_step {cutoff_step} for {scenario_id}; valid: {valid_steps}")
    out = model.reconstruct_and_forecast(scenario_id, cutoff_step)
    return {
        "scenario_id": out["scenario_id"],
        "cutoff_step": out["cutoff_step"],
        "wind_estimate": out["wind_estimate"],
        "sensor_conflicts_detected": out["sensor_conflicts_detected"],
        "dispatch_plan": out["dispatch_plan"],
    }
