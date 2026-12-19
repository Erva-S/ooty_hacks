from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field

UnitStatus = Literal["READY", "DEPLOYED", "COOLDOWN"]
CellState = Literal["UNBURNED", "BURNING", "CONTAINED", "BURNED"]
WindDirection = Literal["N", "NE", "E", "SE", "S", "SW", "W", "NW"]


class HealthResponse(BaseModel):
    status: str
    version: str
    gridSize: int = 64
    cellResolutionM: int = 100
    intervalMinutes: int = 10
    offlineCapable: bool = True


class Environment(BaseModel):
    temperatureC: float = Field(..., ge=-20.0, le=60.0)
    humidityPct: float = Field(..., ge=1.0, le=100.0)
    windKph: float = Field(..., ge=0.0, le=150.0)
    windDirection: WindDirection = "NW"
    observedAt: str
    ignitionRow: int = Field(default=31, ge=0, le=63)
    ignitionCol: int = Field(default=36, ge=0, le=63)
    sectorName: str = "SECTOR 07 · SOUTHERN APPALACHIANS"
    bounds: list[float]  # [west, south, east, north]
    dynamicWeather: bool = False


class SimulationRunRequest(BaseModel):
    temperatureC: float = Field(default=31.4, ge=5.0, le=55.0)
    humidityPct: float = Field(default=24.0, ge=5.0, le=95.0)
    windKph: float = Field(default=18.0, ge=0.0, le=120.0)
    windDirection: WindDirection = "NW"
    ignitionRow: int = Field(default=31, ge=2, le=61)
    ignitionCol: int = Field(default=36, ge=2, le=61)
    steps: int = Field(default=13, ge=4, le=25)
    dynamicWeather: bool = False


class Dataset(BaseModel):
    id: str
    name: str
    source: str
    status: str
    updatedAt: str
    category: Literal["CORE", "SUPPLEMENTARY"] = "CORE"
    recordsTotal: int = 4096
    missingImputed: int = 0
    duplicatesRemoved: int = 0
    resolution: str = "100m (64×64)"


class Resource(BaseModel):
    id: str
    name: str
    type: str
    status: UnitStatus
    capacityPct: int = Field(..., ge=0, le=100)
    distanceKm: float = Field(..., ge=0.0)
    row: int = Field(..., ge=0, le=63)
    col: int = Field(..., ge=0, le=63)
    lat: float
    lon: float
    cooldownMinutes: int = 0
    speedCellsPerStep: int = 4
    assignedTarget: Optional[list[int]] = None


class SimulationEvent(BaseModel):
    elapsedMinutes: int
    type: Literal["IGNITION", "DISPATCH", "CONTAINMENT", "COOLDOWN", "COMPLETE"]
    message: str
    row: int
    col: int
    unitId: Optional[str] = None


class GridCell(BaseModel):
    id: str
    row: int
    col: int
    lat: float
    lon: float
    elevationM: float
    slopeDeg: float
    risk: int = Field(..., ge=0, le=100)
    temperatureC: float
    humidityPct: float
    moisturePct: float
    vegetationDensity: float
    fuel: str
    state: CellState = "UNBURNED"
    fireIntensity: float = 0.0


class GisGridMetadata(BaseModel):
    rows: int = 64
    cols: int = 64
    cellResolutionM: int = 100
    sectorName: str
    bounds: list[float]  # [west, south, east, north]
    elevation: list[float]
    slope: list[float]
    moisture: list[float]
    vegetation: list[float]
    fuelLabels: list[str]
    satelliteUrl: str
    hillshadeUrl: str


class SimulationFrame(BaseModel):
    index: int
    elapsedMinutes: int
    burnedHectares: float
    containedPct: float
    activeBurningCells: int
    containedCells: int
    burnedCells: int
    stateGrid: list[int]  # 0=UNBURNED, 1=BURNING, 2=CONTAINED, 3=BURNED
    riskGrid: list[int]
    intensityGrid: list[float]
    resources: list[Resource]
    events: list[SimulationEvent]
    cells: list[GridCell] = Field(default_factory=list)


class PredictionZone(BaseModel):
    row: int
    col: int
    id: str
    risk: int
    fuel: str
    elevationM: float
    reason: str


class FeatureImportanceItem(BaseModel):
    feature: str
    importancePct: float


class ModelValidationMetrics(BaseModel):
    modelName: str
    trainSamples: int
    validationSamples: int
    rocAuc: float
    prAuc: float
    accuracy: float
    precision: float
    recall: float
    f1Score: float
    brierScore: float
    confusionMatrix: dict[str, int]
    featureImportances: list[FeatureImportanceItem]


class PredictionResult(BaseModel):
    scenarioId: str
    generatedAt: str
    modelName: str
    gridSize: int = 64
    riskGrid: list[int]
    maxRisk: int
    meanRisk: float
    highRiskCellCount: int
    vulnerableZones: list[PredictionZone]
    validation: Optional[ModelValidationMetrics] = None


class TimelineComparisonPoint(BaseModel):
    elapsedMinutes: int
    baselineBurnedHa: float
    optimizedBurnedHa: float
    baselineContainedPct: float
    optimizedContainedPct: float
    baselineActiveCells: int
    optimizedActiveCells: int


class UnitEvaluationMetric(BaseModel):
    id: str
    name: str
    type: str
    travelKm: float
    capacityUsedPct: int
    cellsContained: int
    finalStatus: UnitStatus


class Evaluation(BaseModel):
    scenarioId: str
    baselineBurnedHa: float
    optimizedBurnedHa: float
    areaSavedHa: float
    reductionPct: float
    containmentMinutes: int
    baselineContainmentMinutes: Optional[int] = None
    resourceUsePct: float
    totalTravelKm: float
    efficiencyHaPerKm: float = 0.0
    timeline: list[TimelineComparisonPoint]
    unitMetrics: list[UnitEvaluationMetric]
    baselineFinalStateGrid: list[int]
    optimizedFinalStateGrid: list[int]


class PipelineReportResponse(BaseModel):
    preprocessing: dict
    datasets: list[Dataset]
    modelValidation: ModelValidationMetrics
    weatherSchedule: list[dict]
