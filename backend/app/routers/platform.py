"""Modular REST API router covering scenarios, datasets, terrain, observations, intelligence, comparisons, reports, and settings."""

from __future__ import annotations

import json
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy.orm import Session

from backend.api.blackout import _get_checkpoint, _get_model
from backend.app.database import get_db
from backend.app.models_db import (
    ActivityLogEntity,
    DatasetEntity,
    DatasetVersionEntity,
    ModelMetadataEntity,
    ReportEntity,
    ResourceRecordEntity,
    SavedComparisonEntity,
    ScenarioEntity,
    UserPreferenceEntity,
)
from backend.app.schemas import (
    ComparisonCreateRequest,
    ComparisonUpdateRequest,
    ReportCreateRequest,
    ResourceReviewRequest,
    UserPreferencesUpdate,
)
from backend.app.services import analytics_service as asvc
from backend.app.services import data_service as dsvc

router = APIRouter(prefix="/api", tags=["fireline-platform"])


@router.get("/scenarios")
def list_scenarios(db: Session = Depends(get_db)):
    rows = db.query(ScenarioEntity).all()
    return {
        "scenarios": [
            {
                "scenario_id": r.id,
                "name": r.name,
                "source_type": r.source_type,
                "split": r.split,
                "initial_step": r.initial_step,
                "last_truth_step": r.last_truth_step,
                "initial_ignition_cell": r.initial_ignition_cell,
                "checkpoints": json.loads(r.checkpoints_json),
                "metadata": json.loads(r.metadata_json),
            }
            for r in rows
        ]
    }


@router.get("/scenarios/{scenario_id}")
def get_scenario(scenario_id: str, db: Session = Depends(get_db)):
    r = db.get(ScenarioEntity, scenario_id)
    if r is None:
        raise HTTPException(404, f"Unknown scenario: {scenario_id}")
    return {
        "scenario_id": r.id,
        "name": r.name,
        "source_type": r.source_type,
        "split": r.split,
        "initial_step": r.initial_step,
        "last_truth_step": r.last_truth_step,
        "initial_ignition_cell": r.initial_ignition_cell,
        "checkpoints": json.loads(r.checkpoints_json),
        "metadata": json.loads(r.metadata_json),
    }


@router.get("/datasets")
def list_datasets(db: Session = Depends(get_db)):
    rows = db.query(DatasetEntity).all()
    out = []
    for r in rows:
        latest_ver = (
            db.query(DatasetVersionEntity)
            .filter(DatasetVersionEntity.dataset_id == r.id)
            .order_by(DatasetVersionEntity.id.desc())
            .first()
        )
        out.append({
            "id": r.id,
            "name": r.name,
            "filename": r.filename,
            "category": r.category,
            "source_path": r.source_path,
            "row_count": r.row_count,
            "columns": json.loads(r.columns_json),
            "status": r.status,
            "version": latest_ver.version if latest_ver else "1.0.0",
            "sha256": latest_ver.sha256 if latest_ver else None,
            "missing_values": latest_ver.missing_values if latest_ver else 0,
            "duplicates_removed": latest_ver.duplicates_removed if latest_ver else 0,
        })
    return {"datasets": out}


@router.post("/datasets/upload", status_code=201)
async def upload_dataset(file: UploadFile = File(...), db: Session = Depends(get_db)):
    content = await file.read()
    return dsvc.save_and_validate_csv(db, file.filename, content)


@router.get("/datasets/{dataset_id}/preview")
def preview_dataset(
    dataset_id: str,
    limit: int = Query(25, ge=1, le=50),
    scenario_id: str = "CAL01",
    cutoff_step: int = Query(30, ge=0, le=100),
    db: Session = Depends(get_db),
):
    asvc._validate_scenario_id(scenario_id)
    return dsvc.preview_dataset(db, dataset_id, limit=limit, scenario_id=scenario_id, cutoff_step=cutoff_step)


@router.get("/datasets/{dataset_id}/validation")
def validate_dataset(dataset_id: str, db: Session = Depends(get_db)):
    return dsvc.validate_dataset(db, dataset_id)


@router.get("/terrain")
def get_terrain(source: Literal["blackout", "synthetic"] = "blackout"):
    return dsvc.get_terrain_payload(source=source)


@router.get("/observations")
def get_observations(
    scenario_id: str = "BLIND01",
    cutoff_step: int = Query(30, ge=0, le=100),
    source_id: str | None = None,
    cell_id: str | None = None,
    conflicts_only: bool = False,
    limit: int = Query(120, ge=1, le=500),
):
    return asvc.get_causal_observations(
        scenario_id,
        cutoff_step,
        source_id=source_id,
        cell_id=cell_id,
        conflicts_only=conflicts_only,
        limit=limit,
    )


@router.get("/observations/checkpoints")
def get_observation_checkpoints():
    model = _get_model()
    df = model.bundle.checkpoints
    return {
        "causality_rule": "available_step <= cutoff_step",
        "checkpoints": df.to_dict(orient="records"),
    }


@router.get("/simulation/{scenario_id}/timeline")
def simulation_timeline(scenario_id: str):
    return asvc.get_simulation_timeline(scenario_id)


@router.get("/simulation/{scenario_id}/state")
def simulation_state(scenario_id: str, step: int = Query(30, ge=0, le=100)):
    return asvc.get_simulation_state(scenario_id, step=step)


@router.get("/intelligence/predictions")
def intelligence_predictions(
    scenario_id: str = "BLIND01",
    cutoff_step: int = Query(30, ge=0, le=100),
    horizon_minutes: int = Query(30, ge=0, le=60),
    row: int | None = Query(default=None, ge=0, le=63),
    col: int | None = Query(default=None, ge=0, le=63),
):
    return asvc.get_intelligence_predictions(scenario_id, cutoff_step, horizon_minutes, row, col)


@router.get("/intelligence/uncertainty")
def intelligence_uncertainty(
    scenario_id: str = "BLIND01",
    cutoff_step: int = Query(30, ge=0, le=100),
):
    return asvc.get_intelligence_uncertainty(scenario_id, cutoff_step)


@router.get("/resources")
def list_resources(
    scenario_id: str = "BLIND01",
    cutoff_step: int = Query(30, ge=0, le=100),
    db: Session = Depends(get_db),
):
    asvc._validate_scenario_id(scenario_id)
    db_rows = {r.id: r for r in db.query(ResourceRecordEntity).all()}
    if scenario_id not in ("CAL01", "BLIND01", "BLIND02"):
        frames = asvc._simulate_nonblackout_timeline(scenario_id, steps=18)
        f = frames[max(0, min(len(frames) - 1, cutoff_step))]
        rev_fallback = next(iter(db_rows.values())).review_status if db_rows else "PENDING_REVIEW"
        sim_resources = []
        for idx, ag in enumerate(f.get("agents", [])):
            t_coord = ag.get("target")
            t_cid = f"C{int(t_coord[0]) * 64 + int(t_coord[1]):04d}" if t_coord else None
            r0, c0 = int(ag.get("row", 30)), int(ag.get("col", 28 + idx))
            sim_resources.append({
                "unit_id": ag["id"],
                "unit_type": "CA Simulation Agent",
                "start_cell": f"C{r0 * 64 + c0:04d}",
                "current_cell": f"C{r0 * 64 + c0:04d}",
                "speed_m_per_min": 60.0,
                "capacity_cells": 10,
                "remaining_capacity": int(round(float(ag.get("resources", 0)))),
                "cooldown_min": 10,
                "cooldown_remaining_min": int(ag.get("cooldown", 0)) * 10,
                "status": str(ag.get("status", "READY")).upper(),
                "assigned_scenario": scenario_id,
                "cutoff_step": f["step"],
                "target_cell": t_cid,
                "eta_min": None,
                "priority_score": None,
                "review_status": rev_fallback,
                "review_notes": "Synthetic CA agent state on core_reference/terrain.csv.",
            })
        return {"scenario_id": scenario_id, "cutoff_step": f["step"], "resources": sim_resources}

    _, cp = _get_checkpoint(scenario_id, cutoff_step)
    plan_by_id = {d["unit_id"]: d for d in cp["dispatch_plan"]}
    out = []
    for uid, row in db_rows.items():
        disp = plan_by_id.get(uid, {})
        out.append({
            "unit_id": row.id,
            "unit_type": row.unit_type,
            "start_cell": row.start_cell,
            "current_cell": disp.get("current_cell", row.start_cell),
            "speed_m_per_min": row.speed_m_per_min,
            "capacity_cells": row.capacity_cells,
            "remaining_capacity": disp.get("remaining_capacity", row.capacity_cells),
            "cooldown_min": row.cooldown_min,
            "cooldown_remaining_min": disp.get("cooldown_remaining_min", 0),
            "status": disp.get("status") or ("ASSIGNED" if disp.get("target_cell") else row.status),
            "assigned_scenario": scenario_id,
            "cutoff_step": cutoff_step,
            "target_cell": disp.get("target_cell"),
            "eta_min": disp.get("eta_min"),
            "priority_score": disp.get("priority_score"),
            "constraint_compliant": disp.get("constraint_compliant", True),
            "review_status": row.review_status,
            "review_notes": row.review_notes,
        })
    return {"scenario_id": scenario_id, "cutoff_step": cutoff_step, "resources": out}


@router.get("/resources/history")
def resource_history(
    scenario_id: str = "BLIND01",
    db: Session = Depends(get_db),
):
    asvc._validate_scenario_id(scenario_id)
    timeline = []
    if scenario_id in ("CAL01", "BLIND01", "BLIND02"):
        model = _get_model()
        cps = sorted(model.bundle.checkpoints[model.bundle.checkpoints["scenario_id"] == scenario_id]["cutoff_step"].astype(int).tolist())
        for cp in cps:
            _, out = _get_checkpoint(scenario_id, cp)
            timeline.append({"cutoff_step": cp, "elapsed_min": cp * 10, "dispatch_plan": out["dispatch_plan"]})
    else:
        frames = asvc._simulate_nonblackout_timeline(scenario_id, steps=18)
        for f in frames[::3]:
            timeline.append({"cutoff_step": f["step"], "elapsed_min": f["elapsed_minutes"], "dispatch_plan": f.get("agents", [])})
    logs = (
        db.query(ActivityLogEntity)
        .filter(ActivityLogEntity.category.in_(["RESOURCE_REVIEW", "SYSTEM_INIT"]))
        .order_by(ActivityLogEntity.id.desc())
        .limit(20)
        .all()
    )
    return {
        "scenario_id": scenario_id,
        "timeline": timeline,
        "review_logs": [
            {"id": l.id, "category": l.category, "message": l.message, "created_at": l.created_at.isoformat()}
            for l in logs
        ],
    }


@router.post("/resources/review")
def review_resource_allocation(req: ResourceReviewRequest, db: Session = Depends(get_db)):
    row = db.get(ResourceRecordEntity, req.unit_id)
    if row is None:
        raise HTTPException(404, f"Unknown resource unit_id: {req.unit_id}")
    row.review_status = req.review_status
    row.review_notes = req.review_notes
    db.add(
        ActivityLogEntity(
            category="RESOURCE_REVIEW",
            message=f"{req.unit_id} marked {req.review_status}: {req.review_notes[:120]}",
            payload_json=json.dumps(req.model_dump()),
        )
    )
    db.commit()
    return {
        "unit_id": row.id,
        "review_status": row.review_status,
        "review_notes": row.review_notes,
        "advisory": "Decision-support review record only — not an automated field command.",
    }


@router.get("/analytics")
def platform_analytics(db: Session = Depends(get_db)):
    return asvc.get_analytics_payload(db)


@router.get("/comparisons")
def list_comparisons(db: Session = Depends(get_db)):
    rows = db.query(SavedComparisonEntity).order_by(SavedComparisonEntity.created_at.desc()).all()
    return {
        "comparisons": [
            {
                "id": r.id,
                "name": r.name,
                "baseline_strategy": r.baseline_strategy,
                "alternative_strategy": r.alternative_strategy,
                "scenario_id": r.scenario_id,
                "steps": r.steps,
                "notes": r.notes,
                "created_at": r.created_at.isoformat() if r.created_at else "",
                "metrics": json.loads(r.metrics_json),
            }
            for r in rows
        ]
    }


@router.post("/comparisons", status_code=201)
def create_comparison(req: ComparisonCreateRequest, db: Session = Depends(get_db)):
    return asvc.run_and_save_comparison(db, req)


@router.patch("/comparisons/{comparison_id}")
def update_comparison(comparison_id: str, req: ComparisonUpdateRequest, db: Session = Depends(get_db)):
    r = db.get(SavedComparisonEntity, comparison_id)
    if r is None:
        raise HTTPException(404, f"Unknown comparison: {comparison_id}")
    if req.name is not None:
        r.name = req.name
    if req.notes is not None:
        r.notes = req.notes
    db.commit()
    return {
        "id": r.id,
        "name": r.name,
        "notes": r.notes,
        "scenario_id": r.scenario_id,
        "metrics": json.loads(r.metrics_json),
    }


@router.get("/models")
def list_platform_models(db: Session = Depends(get_db)):
    rows = db.query(ModelMetadataEntity).all()
    return {
        "models": [
            {
                "id": r.id,
                "version": r.version,
                "task": r.task,
                "algorithm": r.algorithm,
                "provenance": r.provenance,
                "training_dataset": r.training_dataset,
                "evaluation_dataset": r.evaluation_dataset,
                "metrics": json.loads(r.metrics_json),
                "feature_importance": json.loads(r.feature_importance_json),
                "limitations": r.limitations,
                "last_executed_at": r.last_executed_at.isoformat() if r.last_executed_at else None,
            }
            for r in rows
        ]
    }


@router.get("/reports")
def list_reports(db: Session = Depends(get_db)):
    rows = db.query(ReportEntity).order_by(ReportEntity.created_at.desc()).all()
    return {
        "reports": [
            {
                "id": r.id,
                "report_type": r.report_type,
                "title": r.title,
                "scenario_id": r.scenario_id,
                "integrity_status": r.integrity_status,
                "notes": r.notes,
                "created_at": r.created_at.isoformat() if r.created_at else "",
                "content": json.loads(r.content_json),
            }
            for r in rows
        ]
    }


@router.post("/reports", status_code=201)
def create_report(req: ReportCreateRequest, db: Session = Depends(get_db)):
    return asvc.generate_and_save_report(db, req)


@router.get("/reports/{report_id}")
def get_report(
    report_id: str,
    format: Literal["json", "csv"] = "json",
    db: Session = Depends(get_db),
):
    r = db.get(ReportEntity, report_id)
    if r is None:
        raise HTTPException(404, f"Unknown report: {report_id}")
    report = {
        "id": r.id,
        "report_type": r.report_type,
        "title": r.title,
        "scenario_id": r.scenario_id,
        "integrity_status": r.integrity_status,
        "notes": r.notes,
        "created_at": r.created_at.isoformat() if r.created_at else "",
        "content": json.loads(r.content_json),
    }
    if format == "csv":
        return PlainTextResponse(
            content=asvc.report_to_csv(report),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{r.id}.csv"'},
        )
    return JSONResponse(
        content=report,
        headers={"Content-Disposition": f'inline; filename="{r.id}.json"'},
    )


@router.get("/settings")
def get_settings(db: Session = Depends(get_db)):
    pref = db.get(UserPreferenceEntity, "default")
    if pref is None:
        pref = UserPreferenceEntity(id="default")
        db.add(pref)
        db.commit()
    return {
        "theme": pref.theme,
        "reduced_motion": pref.reduced_motion,
        "default_scenario": pref.default_scenario,
        "playback_speed": pref.playback_speed,
        "show_grid_lines": pref.show_grid_lines,
        "offline_mode": pref.offline_mode,
        "data_directory": pref.data_directory,
        "app_version": "0.3.0",
    }


@router.put("/settings")
def update_settings(req: UserPreferencesUpdate, db: Session = Depends(get_db)):
    pref = db.get(UserPreferenceEntity, "default")
    if pref is None:
        pref = UserPreferenceEntity(id="default")
        db.add(pref)
    for field, val in req.model_dump(exclude_none=True).items():
        setattr(pref, field, val)
    db.commit()
    return {
        "theme": pref.theme,
        "reduced_motion": pref.reduced_motion,
        "default_scenario": pref.default_scenario,
        "playback_speed": pref.playback_speed,
        "show_grid_lines": pref.show_grid_lines,
        "offline_mode": pref.offline_mode,
        "data_directory": pref.data_directory,
        "app_version": "0.3.0",
    }
