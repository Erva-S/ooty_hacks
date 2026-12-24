"""Dedicated FastAPI router for Bonus Mission: THE BLACKOUT (/api/blackout/*)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from backend.blackout.data import load_blackout_bundle, rc_to_cell_id
from backend.blackout.engine import BlackoutModel
from backend.config import GRID_COLS, GRID_ROWS

router = APIRouter(prefix="/api/blackout", tags=["bonus-blackout"])

_ROOT = Path(__file__).resolve().parents[2]
_REPORTS = _ROOT / "reports" / "blackout"
_STATE: dict = {}


def _get_model() -> BlackoutModel:
    """Return lazily loaded, CAL01-calibrated BlackoutModel instance."""
    if "model" not in _STATE:
        bundle = load_blackout_bundle()
        model = BlackoutModel(bundle)
        model.fit_cal01_models()
        _STATE["bundle"] = bundle
        _STATE["model"] = model
        _STATE["checkpoints"] = {}
    return _STATE["model"]


def _get_checkpoint(scenario_id: Literal["CAL01", "BLIND01", "BLIND02"], cutoff_step: int) -> tuple[BlackoutModel, dict]:
    """Validate scenario checkpoint and return cached causal forecast payload."""
    model = _get_model()
    valid_steps = model.bundle.checkpoints[model.bundle.checkpoints["scenario_id"] == scenario_id]["cutoff_step"].astype(int).tolist()
    if cutoff_step not in valid_steps:
        raise HTTPException(404, f"Invalid cutoff_step {cutoff_step} for {scenario_id}; valid: {valid_steps}")
    cache: dict = _STATE.setdefault("checkpoints", {})
    key = (scenario_id, int(cutoff_step))
    if key not in cache:
        cache[key] = model.reconstruct_and_forecast(scenario_id, cutoff_step)
    return model, cache[key]


@router.get("/status")
def blackout_status():
    summary_path = _REPORTS / "summary.json"
    if summary_path.exists():
        return json.loads(summary_path.read_text(encoding="utf-8"))
    model = _get_model()
    return {
        "bonus_mission": "THE BLACKOUT — Resilient Wildfire Intelligence Under Partial Observability",
        "validation_scheme": "leave_one_checkpoint_out_cv on CAL01",
        "causality_enforced": "available_step <= cutoff_step strictly asserted at every checkpoint",
        "source_reliability": model.source_reliability,
        "data_audit_summary": model.bundle.audit,
    }


@router.get("/audit")
def blackout_audit():
    audit_path = _REPORTS / "data_audit.json"
    if audit_path.exists():
        return json.loads(audit_path.read_text(encoding="utf-8"))
    return _get_model().bundle.audit


@router.get("/calibration")
def blackout_calibration():
    cal_path = _REPORTS / "cal01_evaluation.json"
    if cal_path.exists():
        return json.loads(cal_path.read_text(encoding="utf-8"))
    model = _get_model()
    return {
        "scenario_id": "CAL01",
        "validation_scheme": "leave_one_checkpoint_out_cv",
        "source_reliability_calibrated_on_cal01": model.source_reliability,
        "pooled_loco_cv_metrics": {},
        "per_checkpoint": [],
    }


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
    _, out = _get_checkpoint(scenario_id, cutoff_step)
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
    _, out = _get_checkpoint(scenario_id, cutoff_step)
    return {
        "scenario_id": out["scenario_id"],
        "cutoff_step": out["cutoff_step"],
        "wind_estimate": out["wind_estimate"],
        "sensor_conflicts_detected": out["sensor_conflicts_detected"],
        "dispatch_plan": out["dispatch_plan"],
    }


@router.get("/cell/{scenario_id}/{cutoff_step}/{row}/{col}")
def blackout_cell(scenario_id: Literal["CAL01", "BLIND01", "BLIND02"], cutoff_step: int, row: int, col: int):
    """Return strictly causal per-cell forecast probabilities and multi-sensor observation history."""
    if not (0 <= row < GRID_ROWS and 0 <= col < GRID_COLS):
        raise HTTPException(422, f"Cell ({row}, {col}) outside 64x64 grid")
    model, out = _get_checkpoint(scenario_id, cutoff_step)
    b = model.bundle
    cell_idx = row * GRID_COLS + col
    tp = b.thermal_clean
    causal = tp[
        (tp["scenario_id"] == scenario_id)
        & (tp["available_step"] <= cutoff_step)
        & (tp["cell_idx"] == cell_idx)
    ].sort_values(["event_step", "available_step"], ascending=[False, False])

    conflict_detected = False
    if not causal.empty:
        grp = causal.groupby("event_step")["value"].agg(["count", "min", "max"])
        conflict_detected = bool(((grp["count"] >= 2) & ((grp["max"] - grp["min"]) > 0.4)).any())

    packets = [
        {
            "source_id": str(r["source_id"]),
            "event_step": int(r["event_step"]),
            "available_step": int(r["available_step"]),
            "value": round(float(r["value"]), 4),
            "quality_hint": round(float(r["quality_hint"]), 3),
            "reliability": round(float(model.source_reliability.get(str(r["source_id"]), 0.7)), 3),
        }
        for _, r in causal.head(12).iterrows()
    ]
    return {
        "scenario_id": scenario_id,
        "cutoff_step": cutoff_step,
        "cell_id": rc_to_cell_id(row, col),
        "row": row,
        "col": col,
        "elevation_m": round(float(b.elevation_m[row, col]), 2),
        "fuel": round(float(b.fuel[row, col]), 4),
        "moisture": round(float(b.moisture[row, col]), 4),
        "burnable": bool(b.burnable[row, col]),
        "p_burning_now": round(float(out["p_burning_now"][row, col]), 5),
        "p_affected_now": round(float(out["p_affected_now"][row, col]), 5),
        "p_new_30m": round(float(out["p_new_30m"][row, col]), 5),
        "p_new_60m": round(float(out["p_new_60m"][row, col]), 5),
        "uncertainty": round(float(out["uncertainty"][row, col]), 5),
        "conflict_detected": conflict_detected,
        "causal_packets": packets,
    }


@router.get("/export/{scenario_id}/{cutoff_step}")
def blackout_export(scenario_id: Literal["CAL01", "BLIND01", "BLIND02"], cutoff_step: int):
    """Export causal checkpoint forecast summary and dispatch plan as downloadable JSON."""
    _, out = _get_checkpoint(scenario_id, cutoff_step)
    payload = {
        "scenario_id": out["scenario_id"],
        "cutoff_step": out["cutoff_step"],
        "cutoff_minute": out["cutoff_minute"],
        "causality_rule": "available_step <= cutoff_step",
        "causal_thermal_packets": out["causal_thermal_packets"],
        "observed_cells_count": out["observed_cells_count"],
        "sensor_conflicts_detected": out["sensor_conflicts_detected"],
        "wind_estimate": out["wind_estimate"],
        "source_reliability": out["source_reliability"],
        "expected_totals": {
            "expected_burning_cells": round(float(out["p_burning_now"].sum()), 2),
            "expected_affected_cells": round(float(out["p_affected_now"].sum()), 2),
            "expected_new_30m_cells": round(float(out["p_new_30m"].sum()), 2),
            "expected_new_60m_cells": round(float(out["p_new_60m"].sum()), 2),
        },
        "dispatch_plan": out["dispatch_plan"],
        "p_burning_now": out["p_burning_now"].round(5).tolist(),
        "p_affected_now": out["p_affected_now"].round(5).tolist(),
        "p_new_30m": out["p_new_30m"].round(5).tolist(),
        "p_new_60m": out["p_new_60m"].round(5).tolist(),
    }
    return JSONResponse(
        content=payload,
        headers={
            "Content-Disposition": f'attachment; filename="fireline-blackout-{scenario_id}-step{cutoff_step}.json"'
        },
    )
