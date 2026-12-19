from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from .gis import (
    BOUNDS,
    CELL_SIZE_M,
    FUEL_NAMES,
    GRID_SIZE,
    build_terrain_data,
    cell_to_latlon,
    generate_offline_rasters,
)
from .ml_model import train_and_validate_model
from .schemas import (
    Dataset,
    Environment,
    Evaluation,
    GisGridMetadata,
    GridCell,
    HealthResponse,
    ModelValidationMetrics,
    PipelineReportResponse,
    PredictionResult,
    Resource,
    SimulationFrame,
    SimulationRunRequest,
)
from .simulation import (
    CELL_STATES,
    build_prediction,
    compute_evaluation,
    compute_risk_grid,
    run_simulation,
)

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = Path(__file__).resolve().parents[1]
BACKEND_ASSETS_DIR = Path(__file__).resolve().parent / "assets"
FRONTEND_ASSETS_DIR = ROOT_DIR / "public" / "assets"

TERRAIN = build_terrain_data(BACKEND_DIR / "data")
RISK_MODEL = train_and_validate_model(
    TERRAIN.bundle, artifact_path=BACKEND_DIR / "data" / "processed" / "predictive_model.json"
)
generate_offline_rasters(TERRAIN, [BACKEND_ASSETS_DIR, FRONTEND_ASSETS_DIR])


class AppState:
    def __init__(self) -> None:
        self.environment = Environment(
            temperatureC=31.4,
            humidityPct=24.0,
            windKph=18.0,
            windDirection="NW",
            observedAt="2026-12-19T08:40:00Z",
            ignitionRow=31,
            ignitionCol=36,
            sectorName="SECTOR 07 · SOUTHERN APPALACHIANS",
            bounds=BOUNDS,
            dynamicWeather=False,
        )
        self.steps = 13
        self.cache: dict[str, list[SimulationFrame]] = {}
        self.refresh_simulations()

    def refresh_simulations(self) -> None:
        base_frames, _ = run_simulation(
            "baseline", TERRAIN, self.environment, steps=self.steps, model=RISK_MODEL
        )
        opt_frames, _ = run_simulation(
            "optimized", TERRAIN, self.environment, steps=self.steps, model=RISK_MODEL
        )
        self.cache = {
            "baseline": base_frames,
            "optimized": opt_frames,
            "demo": opt_frames,
        }


STATE = AppState()

app = FastAPI(
    title="FIREGUARD AI — Mission 01 API",
    version="0.3.0",
    description="FastAPI wildfire preprocessing, predictive AI risk, physics simulation, and multi-agent containment API.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/v1/health", response_model=HealthResponse)
def get_health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        version="0.3.0",
        gridSize=GRID_SIZE,
        cellResolutionM=CELL_SIZE_M,
        intervalMinutes=10,
        offlineCapable=True,
    )


@app.get("/api/v1/environment", response_model=Environment)
def get_environment() -> Environment:
    return STATE.environment


@app.post("/api/v1/simulations/run", response_model=dict)
def run_custom_simulation(payload: SimulationRunRequest) -> dict:
    STATE.environment = Environment(
        temperatureC=payload.temperatureC,
        humidityPct=payload.humidityPct,
        windKph=payload.windKph,
        windDirection=payload.windDirection,
        observedAt=datetime.now(timezone.utc).isoformat(),
        ignitionRow=payload.ignitionRow,
        ignitionCol=payload.ignitionCol,
        sectorName=STATE.environment.sectorName,
        bounds=BOUNDS,
        dynamicWeather=payload.dynamicWeather,
    )
    STATE.steps = payload.steps
    STATE.refresh_simulations()
    evaluation = compute_evaluation(
        "latest", TERRAIN, STATE.environment, steps=STATE.steps, model=RISK_MODEL
    )
    prediction = build_prediction("latest", TERRAIN, STATE.environment, model=RISK_MODEL)
    return {
        "environment": STATE.environment,
        "evaluation": evaluation,
        "prediction": prediction,
    }


@app.get("/api/v1/datasets", response_model=list[Dataset])
def get_datasets() -> list[Dataset]:
    return [Dataset(**item) for item in TERRAIN.dataset_qa]


@app.get("/api/v1/pipeline/report", response_model=PipelineReportResponse)
def get_pipeline_report() -> PipelineReportResponse:
    return PipelineReportResponse(
        preprocessing=TERRAIN.preprocessing_report,
        datasets=[Dataset(**item) for item in TERRAIN.dataset_qa],
        modelValidation=ModelValidationMetrics(**RISK_MODEL.validation),
        weatherSchedule=TERRAIN.weather_schedule,
    )


@app.get("/api/v1/resources", response_model=list[Resource])
def get_resources(
    scenario: str = Query(default="optimized"),
    frame: Optional[int] = Query(default=None),
) -> list[Resource]:
    key = "baseline" if scenario.lower().startswith("base") else "optimized"
    frames = STATE.cache[key]
    idx = len(frames) - 1 if frame is None else max(0, min(len(frames) - 1, frame))
    return frames[idx].resources


@app.get("/api/v1/simulations/{scenario_id}/frames", response_model=list[SimulationFrame])
def get_simulation_frames(scenario_id: str) -> list[SimulationFrame]:
    norm = scenario_id.lower()
    if norm not in ("baseline", "optimized", "demo", "latest"):
        raise HTTPException(status_code=404, detail=f"Unknown scenario '{scenario_id}'")
    return STATE.cache["baseline" if norm == "baseline" else "optimized"]


@app.get("/api/v1/predictions/{scenario_id}", response_model=PredictionResult)
def get_predictions(scenario_id: str) -> PredictionResult:
    return build_prediction(scenario_id, TERRAIN, STATE.environment, model=RISK_MODEL)


@app.get("/api/v1/evaluations/{scenario_id}", response_model=Evaluation)
def get_evaluation(scenario_id: str) -> Evaluation:
    return compute_evaluation(
        scenario_id, TERRAIN, STATE.environment, steps=STATE.steps, model=RISK_MODEL
    )


@app.get("/api/v1/evaluations/{scenario_id}/export")
def export_evaluation_report(scenario_id: str) -> JSONResponse:
    evaluation = compute_evaluation(
        scenario_id, TERRAIN, STATE.environment, steps=STATE.steps, model=RISK_MODEL
    )
    payload = {
        "exportedAt": datetime.now(timezone.utc).isoformat(),
        "environment": STATE.environment.model_dump(),
        "preprocessing": TERRAIN.preprocessing_report,
        "modelValidation": RISK_MODEL.validation,
        "evaluation": evaluation.model_dump(),
    }
    return JSONResponse(
        content=payload,
        headers={
            "Content-Disposition": f'attachment; filename="fireguard-{scenario_id}-report.json"'
        },
    )


@app.get("/api/v1/gis/grid", response_model=GisGridMetadata)
def get_gis_grid() -> GisGridMetadata:
    return GisGridMetadata(
        rows=GRID_SIZE,
        cols=GRID_SIZE,
        cellResolutionM=CELL_SIZE_M,
        sectorName=STATE.environment.sectorName,
        bounds=BOUNDS,
        elevation=[float(v) for v in TERRAIN.elevation.ravel()],
        slope=[float(v) for v in TERRAIN.slope.ravel()],
        moisture=[float(v) for v in TERRAIN.moisture.ravel()],
        vegetation=[float(v) for v in TERRAIN.vegetation.ravel()],
        fuelLabels=[FUEL_NAMES[int(code)] for code in TERRAIN.fuel_code.ravel()],
        satelliteUrl="/api/v1/gis/raster/satellite_ortho.png",
        hillshadeUrl="/api/v1/gis/raster/dem_hillshade.png",
    )


@app.get("/api/v1/gis/cell/{row}/{col}", response_model=GridCell)
def get_gis_cell(
    row: int,
    col: int,
    scenario: str = Query(default="optimized"),
    frame: int = Query(default=0),
) -> GridCell:
    if not (0 <= row < GRID_SIZE and 0 <= col < GRID_SIZE):
        raise HTTPException(status_code=422, detail="Row/col must be between 0 and 63")
    key = "baseline" if scenario.lower().startswith("base") else "optimized"
    frames = STATE.cache[key]
    f = frames[max(0, min(len(frames) - 1, frame))]
    flat_idx = row * GRID_SIZE + col
    lat, lon = cell_to_latlon(row, col)
    inten = float(f.intensityGrid[flat_idx])
    st = CELL_STATES[int(f.stateGrid[flat_idx])]
    risk_val = (
        int(f.riskGrid[flat_idx])
        if f.riskGrid
        else int(compute_risk_grid(TERRAIN, STATE.environment, model=RISK_MODEL)[row, col])
    )
    return GridCell(
        id=f"{row:02d}-{col:02d}",
        row=row,
        col=col,
        lat=lat,
        lon=lon,
        elevationM=float(TERRAIN.elevation[row, col]),
        slopeDeg=float(TERRAIN.slope[row, col]),
        risk=risk_val,
        temperatureC=round(STATE.environment.temperatureC + inten * 24.0, 1),
        humidityPct=round(max(6.0, STATE.environment.humidityPct * (1.0 - 0.55 * inten)), 1),
        moisturePct=float(TERRAIN.moisture[row, col]),
        vegetationDensity=float(TERRAIN.vegetation[row, col]),
        fuel=FUEL_NAMES[int(TERRAIN.fuel_code[row, col])],
        state=st,
        fireIntensity=round(inten, 3),
    )


@app.get("/api/v1/gis/raster/{filename}")
def get_gis_raster(filename: str) -> FileResponse:
    if filename not in ("satellite_ortho.png", "dem_hillshade.png"):
        raise HTTPException(status_code=404, detail="Raster not found")
    path = BACKEND_ASSETS_DIR / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="Raster file missing")
    return FileResponse(path, media_type="image/png")
