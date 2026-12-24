"""Causal observation filtering, simulation playback, Explainable AI, comparisons, and report generation."""

from __future__ import annotations

import csv
import io
import json
import uuid
from datetime import datetime, timezone

import numpy as np
from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.api.blackout import _get_checkpoint, _get_model
from backend.app.models_db import (
    ActivityLogEntity,
    EvaluationResultEntity,
    ModelMetadataEntity,
    ReportEntity,
    ResourceRecordEntity,
    SavedComparisonEntity,
    ScenarioEntity,
)
from backend.app.schemas import ComparisonCreateRequest, ReportCreateRequest
from backend.blackout.engine import CHECKPOINT_FEATURE_NAMES
from backend.config import GRID_COLS, GRID_ROWS
from backend.evaluation import catalog as stress_catalog
from backend.evaluation.stress import ScenarioSession
from backend.models.explain import calibration_bins, explain_logistic_prediction
from backend.runtime import Session as SimSession
from backend.simulation.engine import BURNED, BURNING, SUPPRESSED

_STRATEGY_MAP = {
    "A": ("none", False),
    "B": ("nearest", False),
    "C": ("optimized", False),
    "D": ("optimized", True),
}


def get_causal_observations(
    scenario_id: str,
    cutoff_step: int,
    *,
    source_id: str | None = None,
    cell_id: str | None = None,
    conflicts_only: bool = False,
    limit: int = 120,
) -> dict:
    """Return strictly causal packets (available_step <= cutoff_step), conflicts, and observed cell grid."""
    model = _get_model()
    b = model.bundle
    tp = b.thermal_clean
    wp = b.weather_clean

    causal_th = tp[(tp["scenario_id"] == scenario_id) & (tp["available_step"] <= cutoff_step)].copy()
    causal_wx = wp[(wp["scenario_id"] == scenario_id) & (wp["available_step"] <= cutoff_step)].copy()
    assert (causal_th["available_step"] <= cutoff_step).all() if not causal_th.empty else True
    assert (causal_wx["available_step"] <= cutoff_step).all() if not causal_wx.empty else True

    # Build 64x64 observed grid using None for unobserved/blackout cells (never fake zero)
    obs_grid: list[float | None] = [None] * (GRID_ROWS * GRID_COLS)
    conflict_indices: set[int] = set()

    if not causal_th.empty:
        grp_cell = causal_th.sort_values("event_step").groupby("cell_idx")["value"].last()
        for idx_val, v in grp_cell.items():
            obs_grid[int(idx_val)] = round(float(v), 4)

        grp_conf = causal_th.groupby(["cell_idx", "event_step"])["value"].agg(["count", "min", "max"])
        conf_rows = grp_conf[(grp_conf["count"] >= 2) & ((grp_conf["max"] - grp_conf["min"]) > 0.4)]
        conflict_indices = {int(c[0]) for c in conf_rows.index}

    filtered = causal_th
    if source_id:
        filtered = filtered[filtered["source_id"] == source_id]
    if cell_id:
        filtered = filtered[filtered["cell_id"] == cell_id]
    if conflicts_only:
        filtered = filtered[filtered["cell_idx"].isin(conflict_indices)]

    filtered = filtered.sort_values(["available_step", "event_step"], ascending=[False, False]).head(max(1, min(limit, 500)))
    packets = [
        {
            "packet_id": str(r["packet_id"]),
            "source_id": str(r["source_id"]),
            "cell_id": str(r["cell_id"]),
            "event_step": int(r["event_step"]),
            "available_step": int(r["available_step"]),
            "thermal_value": round(float(r["value"]), 4),
            "quality_hint": round(float(r["quality_hint"]), 3),
            "reliability": round(float(model.source_reliability.get(str(r["source_id"]), 0.7)), 3),
            "conflict": int(r["cell_idx"]) in conflict_indices,
            "validation_status": "CONFLICTING" if int(r["cell_idx"]) in conflict_indices else "ACCEPTED",
        }
        for _, r in filtered.iterrows()
    ]

    wx_rows = [
        {
            "packet_id": str(r["packet_id"]),
            "station_id": str(r["station_id"]),
            "event_step": int(r["event_step"]),
            "available_step": int(r["available_step"]),
            "wind_speed_m_s": round(float(r["wind_ms"]), 3),
            "wind_from_deg": round(float(r["wind_from_deg"]), 2),
            "temp_c": round(float(r["temp_c"]), 2) if np.isfinite(r["temp_c"]) else None,
            "humidity_pct": round(float(r["humidity_pct"]), 2) if np.isfinite(r["humidity_pct"]) else None,
        }
        for _, r in causal_wx.sort_values("available_step", ascending=False).head(30).iterrows()
    ]

    observed_cells = sum(1 for v in obs_grid if v is not None)
    return {
        "scenario_id": scenario_id,
        "cutoff_step": cutoff_step,
        "causality_rule": "available_step <= cutoff_step",
        "thermal_packet_count": int(len(causal_th)),
        "weather_packet_count": int(len(causal_wx)),
        "observed_cells_count": observed_cells,
        "coverage_pct": round(100.0 * observed_cells / (GRID_ROWS * GRID_COLS), 2),
        "conflict_cells_count": len(conflict_indices),
        "conflict_cell_indices": sorted(conflict_indices),
        "observed_grid": obs_grid,
        "thermal_packets": packets,
        "weather_packets": wx_rows,
        "source_counts": {str(k): int(v) for k, v in causal_th["source_id"].value_counts().items()} if not causal_th.empty else {},
        "source_reliability": model.source_reliability,
    }


def _simulate_nonblackout_timeline(scenario_id: str, steps: int = 18, strategy: str = "D") -> list[dict]:
    strat, adapt = _STRATEGY_MAP.get(strategy, ("optimized", True))
    cat = stress_catalog.catalog()
    if scenario_id in cat:
        sess = ScenarioSession(cat[scenario_id], strategy)
        total_steps = min(steps, cat[scenario_id].horizon_steps)
    else:
        sess = SimSession(seed=2026, strategy=strat, adaptation=adapt, units=4, budget=10.0)
        total_steps = steps

    frames = []
    for t in range(total_steps + 1):
        e = sess.engine
        active = int(np.sum(e.state == BURNING))
        contained = int(np.sum(e.state == SUPPRESSED))
        burned = int(np.sum(e.state == BURNED))
        frames.append({
            "step": t,
            "elapsed_minutes": t * 10,
            "burned_hectares": round(float(e.history.sum()), 2),
            "active_burning_cells": active,
            "contained_cells": contained,
            "burned_cells": burned,
            "state_grid": e.state.reshape(-1).tolist(),
            "risk_grid": np.round(sess.last_risk.reshape(-1), 4).tolist(),
            "agents": [
                {
                    "id": f"UNIT-{a.id + 1}",
                    "row": int(a.position[0]),
                    "col": int(a.position[1]),
                    "target": list(a.target) if a.target else None,
                    "resources": round(float(a.resources), 2),
                    "status": a.status,
                    "cooldown": int(a.cooldown),
                }
                for a in sess.agents
            ],
            "wind_speed_m_s": round(float(e.weather.wind_speed_m_s), 2),
            "wind_from_deg": round(float(e.weather.wind_from_degrees), 1),
        })
        if t < total_steps:
            sess.step()
    return frames


def get_simulation_timeline(scenario_id: str) -> dict:
    """Return synchronized timeline points for a BLACKOUT or simulation scenario."""
    if scenario_id in ("CAL01", "BLIND01", "BLIND02"):
        model = _get_model()
        cps = sorted(model.bundle.checkpoints[model.bundle.checkpoints["scenario_id"] == scenario_id]["cutoff_step"].astype(int).tolist())
        timeline = []
        for cp in cps:
            _, out = _get_checkpoint(scenario_id, cp)
            timeline.append({
                "step": cp,
                "elapsed_minutes": cp * 10,
                "causal_thermal_packets": out["causal_thermal_packets"],
                "observed_cells_count": out["observed_cells_count"],
                "sensor_conflicts_detected": out["sensor_conflicts_detected"],
                "expected_burning_cells": round(float(out["p_burning_now"].sum()), 2),
                "expected_affected_cells": round(float(out["p_affected_now"].sum()), 2),
                "expected_new_30m_cells": round(float(out["p_new_30m"].sum()), 2),
                "expected_new_60m_cells": round(float(out["p_new_60m"].sum()), 2),
                "wind_speed_m_s": out["wind_estimate"]["wind_speed_m_s"],
                "wind_from_deg": out["wind_estimate"]["wind_from_deg"],
            })
        return {"scenario_id": scenario_id, "source_type": "blackout", "timeline": timeline}

    frames = _simulate_nonblackout_timeline(scenario_id)
    summary = [
        {k: v for k, v in f.items() if k not in ("state_grid", "risk_grid")}
        for f in frames
    ]
    return {"scenario_id": scenario_id, "source_type": "simulation", "timeline": summary}


def get_simulation_state(scenario_id: str, step: int = 30) -> dict:
    """Return full 64x64 grid state cleanly separating observed, estimated, unknown, and conflict states."""
    if scenario_id in ("CAL01", "BLIND01", "BLIND02"):
        model, out = _get_checkpoint(scenario_id, step)
        obs = get_causal_observations(scenario_id, step, limit=25)
        truth_burning = None
        truth_affected = None
        if scenario_id == "CAL01":
            ct = model.bundle.cal_truth
            t_df = ct[(ct["scenario_id"] == "CAL01") & (ct["cutoff_step"] == step)].sort_values("cell_id")
            if not t_df.empty:
                truth_burning = t_df["burning_now"].astype(int).tolist()
                truth_affected = t_df["affected_now"].astype(int).tolist()

        return {
            "scenario_id": scenario_id,
            "source_type": "blackout",
            "step": step,
            "elapsed_minutes": step * 10,
            "integrity": "Model-estimated from causal packets" if scenario_id != "CAL01" else "CAL01 calibration development scenario",
            "observed_grid": obs["observed_grid"],
            "conflict_cell_indices": obs["conflict_cell_indices"],
            "p_burning_now": out["p_burning_now"].round(4).reshape(-1).tolist(),
            "p_affected_now": out["p_affected_now"].round(4).reshape(-1).tolist(),
            "p_new_30m": out["p_new_30m"].round(4).reshape(-1).tolist(),
            "p_new_60m": out["p_new_60m"].round(4).reshape(-1).tolist(),
            "uncertainty": out["uncertainty"].round(4).reshape(-1).tolist(),
            "dispatch_plan": out["dispatch_plan"],
            "wind_estimate": out["wind_estimate"],
            "cal01_truth_burning": truth_burning,
            "cal01_truth_affected": truth_affected,
        }

    frames = _simulate_nonblackout_timeline(scenario_id)
    idx = max(0, min(len(frames) - 1, step))
    f = frames[idx]
    return {
        "scenario_id": scenario_id,
        "source_type": "simulation",
        "step": f["step"],
        "elapsed_minutes": f["elapsed_minutes"],
        "integrity": "Simulation output",
        "state_grid": f["state_grid"],
        "risk_grid": f["risk_grid"],
        "agents": f["agents"],
        "burned_hectares": f["burned_hectares"],
        "active_burning_cells": f["active_burning_cells"],
        "contained_cells": f["contained_cells"],
        "wind_speed_m_s": f["wind_speed_m_s"],
        "wind_from_deg": f["wind_from_deg"],
    }


def get_intelligence_predictions(
    scenario_id: str,
    cutoff_step: int = 30,
    horizon_minutes: int = 30,
    row: int | None = None,
    col: int | None = None,
) -> dict:
    """Return calibrated predictions, discrete risk bands, and mathematical model feature explanations."""
    if scenario_id not in ("CAL01", "BLIND01", "BLIND02"):
        scenario_id = "BLIND01"
    model, out = _get_checkpoint(scenario_id, cutoff_step)
    obs = get_causal_observations(scenario_id, cutoff_step, limit=25)
    target_key = "p_new_60m" if horizon_minutes >= 60 else ("p_new_30m" if horizon_minutes >= 30 else "p_burning_now")
    grid_vals = out[target_key].reshape(-1)
    unc_vals = out["uncertainty"].reshape(-1)
    obs_grid = obs["observed_grid"]

    classes = []
    counts = {"low": 0, "moderate": 0, "high": 0, "critical": 0, "unknown": 0}
    for i, p in enumerate(grid_vals):
        # Explicitly label cells outside reliable evidence when both unobserved and uncertain
        if obs_grid[i] is None and float(unc_vals[i]) > 0.72 and float(p) < 0.25:
            classes.append("unknown")
            counts["unknown"] += 1
        elif p >= 0.75:
            classes.append("critical")
            counts["critical"] += 1
        elif p >= 0.50:
            classes.append("high")
            counts["high"] += 1
        elif p >= 0.25:
            classes.append("moderate")
            counts["moderate"] += 1
        else:
            classes.append("low")
            counts["low"] += 1

    model_key = "new_affected_6" if horizon_minutes >= 60 else ("new_affected_3" if horizon_minutes >= 30 else "burning_now")
    lr_model = model.target_models.get(model_key)
    global_factors = []
    cell_explanation = None
    if lr_model is not None and lr_model.weights is not None:
        abs_w = np.abs(lr_model.weights)
        norm = float(abs_w.sum()) or 1.0
        for fname, w_val in sorted(zip(CHECKPOINT_FEATURE_NAMES, lr_model.weights), key=lambda kv: abs(kv[1]), reverse=True)[:10]:
            global_factors.append({
                "feature": fname,
                "weight": round(float(w_val), 4),
                "relative_importance_pct": round(100.0 * abs(float(w_val)) / norm, 2),
                "direction": "increases_risk" if float(w_val) > 0 else "decreases_risk",
            })
        if row is not None and col is not None and 0 <= row < GRID_ROWS and 0 <= col < GRID_COLS:
            X_all, _ = model.build_features(scenario_id, cutoff_step)
            idx = row * GRID_COLS + col
            exp = explain_logistic_prediction(lr_model, X_all[idx], CHECKPOINT_FEATURE_NAMES)
            exp["row"] = row
            exp["col"] = col
            exp["observed_thermal"] = obs_grid[idx]
            exp["conflict_detected"] = idx in set(obs["conflict_cell_indices"])
            exp["limitations"] = "Linear log-odds on engineered physics & causal thermal features; unobserved cells rely on physics prior."
            cell_explanation = exp

    return {
        "scenario_id": scenario_id,
        "cutoff_step": cutoff_step,
        "horizon_minutes": horizon_minutes,
        "target_key": target_key,
        "model_version": "blackout-causal-logreg-1.0.0",
        "risk_grid": np.round(grid_vals, 4).tolist(),
        "risk_classes": classes,
        "class_counts": counts,
        "global_feature_factors": global_factors,
        "cell_explanation": cell_explanation,
    }


def get_intelligence_uncertainty(scenario_id: str, cutoff_step: int = 30) -> dict:
    """Return epistemic/sensor uncertainty map, blackout observation gap mask, and conflicts."""
    if scenario_id not in ("CAL01", "BLIND01", "BLIND02"):
        scenario_id = "BLIND01"
    model, out = _get_checkpoint(scenario_id, cutoff_step)
    obs = get_causal_observations(scenario_id, cutoff_step, limit=25)
    obs_grid = obs["observed_grid"]
    missing_mask = [v is None for v in obs_grid]
    unc = out["uncertainty"].round(4).reshape(-1).tolist()
    return {
        "scenario_id": scenario_id,
        "cutoff_step": cutoff_step,
        "uncertainty_grid": unc,
        "missing_observation_mask": missing_mask,
        "missing_cells_count": sum(1 for m in missing_mask if m),
        "conflict_cell_indices": obs["conflict_cell_indices"],
        "mean_uncertainty": round(float(np.mean(unc)), 4),
        "source_reliability": model.source_reliability,
        "causality_rule": "available_step <= cutoff_step",
    }


def run_and_save_comparison(db: Session, req: ComparisonCreateRequest) -> dict:
    """Execute deterministic paired strategy comparison and persist in SQLite."""
    strat_a, adapt_a = _STRATEGY_MAP[req.baseline_strategy]
    strat_b, adapt_b = _STRATEGY_MAP[req.alternative_strategy]
    cat = stress_catalog.catalog()

    def _run(code: str, strat: str, adapt: bool) -> dict:
        if req.scenario_id in cat:
            s = ScenarioSession(cat[req.scenario_id], code)
            n = min(req.steps, cat[req.scenario_id].horizon_steps)
        else:
            s = SimSession(seed=2026, strategy=strat, adaptation=adapt, units=4, budget=10.0)
            n = req.steps
        timeline = []
        for step_idx in range(n + 1):
            e = s.engine
            timeline.append({
                "step": step_idx,
                "elapsed_min": step_idx * 10,
                "burned_ha": round(float(e.history.sum()), 2),
                "active_cells": int(np.sum(e.state == BURNING)),
                "contained_cells": int(np.sum(e.state == SUPPRESSED)),
            })
            if step_idx < n:
                s.step()
        m = s.metrics()
        return {
            "burned_area_ha": round(float(m["burned_area_ha"]), 2),
            "containment_step": int(s.containment // 600) if s.containment is not None else None,
            "resource_consumption": round(float(m["resource_consumption"]), 2),
            "final_grid": s.engine.state.reshape(-1).tolist(),
            "timeline": timeline,
        }

    base_res = _run(req.baseline_strategy, strat_a, adapt_a)
    alt_res = _run(req.alternative_strategy, strat_b, adapt_b)
    diff_grid = [int(a) - int(b) for a, b in zip(base_res["final_grid"], alt_res["final_grid"])]

    metrics = {
        "baseline": {k: v for k, v in base_res.items() if k != "final_grid"},
        "alternative": {k: v for k, v in alt_res.items() if k != "final_grid"},
        "area_saved_ha": round(max(0.0, base_res["burned_area_ha"] - alt_res["burned_area_ha"]), 2),
        "baseline_grid": base_res["final_grid"],
        "alternative_grid": alt_res["final_grid"],
        "difference_grid": diff_grid,
        "integrity_label": "Simulated paired comparison",
    }

    cid = uuid.uuid4().hex[:12]
    row = SavedComparisonEntity(
        id=cid,
        name=req.name,
        baseline_strategy=req.baseline_strategy,
        alternative_strategy=req.alternative_strategy,
        scenario_id=req.scenario_id,
        steps=req.steps,
        notes=req.notes,
        metrics_json=json.dumps(metrics),
    )
    db.add(row)
    db.add(
        EvaluationResultEntity(
            scenario_id=None,
            strategy=req.alternative_strategy,
            integrity_label="Simulated paired comparison",
            metrics_json=json.dumps({"scenario": req.scenario_id, "area_saved_ha": metrics["area_saved_ha"]}),
        )
    )
    db.add(
        ActivityLogEntity(
            category="COMPARISON_RUN",
            message=f"Saved comparison {req.name}: {req.baseline_strategy} vs {req.alternative_strategy} on {req.scenario_id}",
            payload_json=json.dumps({"comparison_id": cid, "area_saved_ha": metrics["area_saved_ha"]}),
        )
    )
    db.commit()
    return {
        "id": row.id,
        "name": row.name,
        "baseline_strategy": row.baseline_strategy,
        "alternative_strategy": row.alternative_strategy,
        "scenario_id": row.scenario_id,
        "steps": row.steps,
        "notes": row.notes,
        "created_at": row.created_at.isoformat() if row.created_at else datetime.now(timezone.utc).isoformat(),
        "metrics": metrics,
    }


def get_analytics_payload(db: Session) -> dict:
    """Return structured scientific evaluation data with explicit integrity classification."""
    model = _get_model()
    from backend.api.blackout import _REPORTS as BLACKOUT_REPORTS

    cal_data = {}
    cal_path = BLACKOUT_REPORTS / "cal01_evaluation.json"
    if cal_path.exists():
        cal_data = json.loads(cal_path.read_text(encoding="utf-8"))

    # Compute calibration curve on CAL01 step 30 using true calibration_truth labels
    cal_bins_30 = []
    _, cp30 = _get_checkpoint("CAL01", 30)
    t_df = model.bundle.cal_truth
    t30 = t_df[(t_df["scenario_id"] == "CAL01") & (t_df["cutoff_step"] == 30)].sort_values("cell_id")
    if not t30.empty:
        cal_bins_30 = calibration_bins(t30["affected_now"].to_numpy(dtype=float), cp30["p_affected_now"].reshape(-1), n_bins=5)

    models_rows = [
        {
            "id": m.id,
            "version": m.version,
            "task": m.task,
            "algorithm": m.algorithm,
            "provenance": m.provenance,
            "metrics": json.loads(m.metrics_json),
            "feature_importance": json.loads(m.feature_importance_json),
        }
        for m in db.query(ModelMetadataEntity).all()
    ]

    return {
        "cal01_evaluation": cal_data,
        "cal01_step30_calibration_bins": cal_bins_30,
        "source_reliability": model.source_reliability,
        "registered_models": models_rows,
        "scientific_integrity": [
            {"metric": "CAL01 LOCO-CV ROC-AUC / PR-AUC / Brier", "status": "Retrospectively evaluated", "source": "calibration_truth.csv"},
            {"metric": "Terrain / Packet Anomaly Cleaning Audit", "status": "Measured", "source": "backend/blackout/data.py"},
            {"metric": "BLIND01 & BLIND02 Forecasts (+30m / +60m)", "status": "Model-estimated", "source": "causal packets <= cutoff_step"},
            {"metric": "A/B/C/D Dispatch Benchmarks", "status": "Demonstration-only", "source": "Synthetic CA Engine"},
            {"metric": "BLIND01 / BLIND02 Ground Truth Labels", "status": "Unavailable", "source": "Withheld for blind evaluation"},
        ],
    }


def generate_and_save_report(db: Session, req: ReportCreateRequest) -> dict:
    """Create and persist a structured incident/evaluation report matching real metrics."""
    sid = req.scenario_id if req.scenario_id in ("CAL01", "BLIND01", "BLIND02") else "BLIND01"
    model, cp = _get_checkpoint(sid, req.cutoff_step)
    obs = get_causal_observations(sid, req.cutoff_step, limit=20)
    res_rows = db.query(ResourceRecordEntity).all()

    title = req.title or f"{req.report_type.replace('_', ' ').title()} · {sid} Step {req.cutoff_step}"
    rid = f"rpt-{uuid.uuid4().hex[:10]}"
    content = {
        "scenario_id": sid,
        "cutoff_step": req.cutoff_step,
        "cutoff_minute": req.cutoff_step * 10,
        "dataset_versions": {"official_bundle": "1.0.0", "synthetic_fixture": "1.0.0"},
        "observed_coverage_pct": obs["coverage_pct"],
        "causal_thermal_packets": cp["causal_thermal_packets"],
        "sensor_conflicts_detected": cp["sensor_conflicts_detected"],
        "wind_estimate": cp["wind_estimate"],
        "source_reliability": model.source_reliability,
        "expected_totals": {
            "expected_burning_cells": round(float(cp["p_burning_now"].sum()), 2),
            "expected_affected_cells": round(float(cp["p_affected_now"].sum()), 2),
            "expected_new_30m_cells": round(float(cp["p_new_30m"].sum()), 2),
            "expected_new_60m_cells": round(float(cp["p_new_60m"].sum()), 2),
            "mean_uncertainty": round(float(cp["uncertainty"].mean()), 4),
        },
        "dispatch_plan": cp["dispatch_plan"],
        "resource_reviews": [
            {"unit_id": r.id, "review_status": r.review_status, "notes": r.review_notes}
            for r in res_rows
        ],
        "limitations": [
            "Model predictions are probabilistic estimates conditioned on packets with available_step <= cutoff_step.",
            "Do not use experimental hackathon model outputs as autonomous emergency dispatch instructions.",
        ],
        "notes": req.notes,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }

    entity = ReportEntity(
        id=rid,
        report_type=req.report_type,
        title=title,
        scenario_id=sid,
        integrity_status="Model-estimated + Observed causal evidence",
        notes=req.notes,
        content_json=json.dumps(content),
    )
    db.add(entity)
    db.add(
        ActivityLogEntity(
            category="REPORT_CREATED",
            message=f"Generated report {title} ({rid})",
            payload_json=json.dumps({"report_id": rid, "report_type": req.report_type}),
        )
    )
    db.commit()
    return {
        "id": entity.id,
        "report_type": entity.report_type,
        "title": entity.title,
        "scenario_id": entity.scenario_id,
        "integrity_status": entity.integrity_status,
        "notes": entity.notes,
        "created_at": entity.created_at.isoformat() if entity.created_at else content["generated_at"],
        "content": content,
    }


def report_to_csv(report: dict) -> str:
    """Serialize report summary & dispatch plan into downloadable CSV."""
    buf = io.StringIO()
    w = csv.writer(buf)
    c = report["content"]
    w.writerow(["section", "key", "value"])
    w.writerow(["metadata", "report_id", report["id"]])
    w.writerow(["metadata", "title", report["title"]])
    w.writerow(["metadata", "scenario_id", c["scenario_id"]])
    w.writerow(["metadata", "cutoff_step", c["cutoff_step"]])
    w.writerow(["metadata", "generated_at", c["generated_at"]])
    for k, v in c.get("expected_totals", {}).items():
        w.writerow(["forecast_totals", k, v])
    w.writerow([])
    w.writerow(["unit_id", "start_cell", "target_cell", "eta_min", "p_burning_now", "p_new_30m", "uncertainty", "priority_score"])
    for d in c.get("dispatch_plan", []):
        w.writerow([
            d.get("unit_id"),
            d.get("start_cell"),
            d.get("target_cell"),
            d.get("eta_min"),
            d.get("p_burning_now"),
            d.get("p_new_30m"),
            d.get("uncertainty"),
            d.get("priority_score"),
        ])
    return buf.getvalue()
