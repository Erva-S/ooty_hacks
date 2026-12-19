"""Canonical snapshot features: no knowledge of raw CSV/raster schemas.

Preserves the original 10-feature SnapshotFeatures schema for backward compatibility
and adds ExtendedSnapshotFeatures with terrain derivatives, spatial neighbourhoods,
fire-front distance, exposure, and optional temporal deltas (no future leakage).
"""

from typing import Protocol
import numpy as np

from backend.config import CELL_SIZE_M, GRID_COLS, GRID_ROWS
from backend.simulation.engine import BURNING

# Original canonical schema (preserved for NumericalEstimator compatibility)
FEATURE_NAMES = (
    "elevation_m",
    "fuel_fraction",
    "moisture_fraction",
    "vegetation",
    "intensity",
    "temperature_c",
    "humidity_pct",
    "wind_speed_m_s",
    "wind_sin",
    "wind_cos",
)

EXTENDED_FEATURE_SCHEMA: list[dict] = [
    {"name": "elevation_m", "unit": "m", "category": "terrain", "leakage_safe": True},
    {"name": "slope_magnitude", "unit": "ratio", "category": "terrain", "leakage_safe": True},
    {"name": "aspect_sin", "unit": "unitless", "category": "terrain", "leakage_safe": True},
    {"name": "aspect_cos", "unit": "unitless", "category": "terrain", "leakage_safe": True},
    {"name": "vegetation", "unit": "factor", "category": "fuel", "leakage_safe": True},
    {"name": "fuel_fraction", "unit": "fraction", "category": "fuel", "leakage_safe": True},
    {"name": "moisture_fraction", "unit": "fraction", "category": "fuel", "leakage_safe": True},
    {"name": "temperature_c", "unit": "degC", "category": "weather", "leakage_safe": True},
    {"name": "humidity_pct", "unit": "percent", "category": "weather", "leakage_safe": True},
    {"name": "wind_speed_m_s", "unit": "m/s", "category": "weather", "leakage_safe": True},
    {"name": "wind_sin", "unit": "unitless", "category": "weather", "leakage_safe": True},
    {"name": "wind_cos", "unit": "unitless", "category": "weather", "leakage_safe": True},
    {"name": "intensity", "unit": "index_0_1", "category": "fire_state", "leakage_safe": True},
    {"name": "historical_ignition_flag", "unit": "binary", "category": "history", "leakage_safe": True},
    {"name": "distance_to_fire_m", "unit": "m", "category": "spatial", "leakage_safe": True},
    {"name": "nbr_burning_count", "unit": "count", "category": "neighbourhood", "leakage_safe": True},
    {"name": "nbr_mean_fuel", "unit": "fraction", "category": "neighbourhood", "leakage_safe": True},
    {"name": "nbr_mean_moisture", "unit": "fraction", "category": "neighbourhood", "leakage_safe": True},
    {"name": "nbr_max_intensity", "unit": "index_0_1", "category": "neighbourhood", "leakage_safe": True},
    {"name": "regional_exposure", "unit": "index_0_1", "category": "vulnerability", "leakage_safe": True},
]

TEMPORAL_DELTA_NAMES = (
    "delta_temperature_c",
    "delta_humidity_pct",
    "delta_wind_speed_m_s",
    "delta_mean_moisture",
)

EXTENDED_FEATURE_NAMES = tuple(item["name"] for item in EXTENDED_FEATURE_SCHEMA)

_MAX_GRID_DIST_M = float(np.hypot(GRID_ROWS, GRID_COLS) * CELL_SIZE_M)


class FeatureExtractor(Protocol):
    names: tuple[str, ...]

    def transform(self, engine) -> np.ndarray: ...


class SnapshotFeatures:
    names = FEATURE_NAMES

    def transform(self, engine):
        w = engine.weather
        planes = [engine.elevation, engine.fuel, engine.moisture, engine.vegetation, engine.intensity]
        planes += [
            np.full((GRID_ROWS, GRID_COLS), v)
            for v in (
                w.temperature_c,
                w.relative_humidity_pct,
                w.wind_speed_m_s,
                np.sin(np.deg2rad(w.wind_from_degrees)),
                np.cos(np.deg2rad(w.wind_from_degrees)),
            )
        ]
        values = np.stack(planes, axis=-1).reshape(GRID_ROWS * GRID_COLS, -1)
        if not np.isfinite(values).all():
            raise ValueError("Features must be finite")
        return values


def _terrain_derivatives(elevation_m: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    dy, dx = np.gradient(elevation_m, CELL_SIZE_M)
    slope = np.hypot(dx, dy)
    aspect = np.arctan2(-dy, dx)
    flat = slope < 1e-12
    aspect_sin = np.where(flat, 0.0, np.sin(aspect))
    aspect_cos = np.where(flat, 0.0, np.cos(aspect))
    return slope, aspect_sin, aspect_cos


def _distance_to_active_fire_m(state: np.ndarray) -> np.ndarray:
    burning_coords = np.argwhere(state == BURNING)
    if burning_coords.size == 0:
        return np.full((GRID_ROWS, GRID_COLS), _MAX_GRID_DIST_M, dtype=float)
    rr, cc = np.indices((GRID_ROWS, GRID_COLS))
    min_dist_sq = np.full((GRID_ROWS, GRID_COLS), np.inf, dtype=float)
    for r0, c0 in burning_coords:
        d2 = (rr - r0) ** 2 + (cc - c0) ** 2
        np.minimum(min_dist_sq, d2, out=min_dist_sq)
    return np.sqrt(min_dist_sq) * CELL_SIZE_M


def _neighbourhood_stats(state: np.ndarray, fuel: np.ndarray, moisture: np.ndarray, intensity: np.ndarray):
    burning = (state == BURNING).astype(float)
    nbr_burn = np.zeros((GRID_ROWS, GRID_COLS), dtype=float)
    nbr_fuel_sum = np.zeros((GRID_ROWS, GRID_COLS), dtype=float)
    nbr_moist_sum = np.zeros((GRID_ROWS, GRID_COLS), dtype=float)
    nbr_count = np.zeros((GRID_ROWS, GRID_COLS), dtype=float)
    nbr_max_int = np.zeros((GRID_ROWS, GRID_COLS), dtype=float)
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if dr == 0 and dc == 0:
                continue
            sr = slice(max(0, -dr), min(GRID_ROWS, GRID_ROWS - dr))
            sc = slice(max(0, -dc), min(GRID_COLS, GRID_COLS - dc))
            tr = slice(max(0, dr), min(GRID_ROWS, GRID_ROWS + dr))
            tc = slice(max(0, dc), min(GRID_COLS, GRID_COLS + dc))
            nbr_burn[tr, tc] += burning[sr, sc]
            nbr_fuel_sum[tr, tc] += fuel[sr, sc]
            nbr_moist_sum[tr, tc] += moisture[sr, sc]
            nbr_count[tr, tc] += 1.0
            np.maximum(nbr_max_int[tr, tc], intensity[sr, sc], out=nbr_max_int[tr, tc])
    return nbr_burn, nbr_fuel_sum / nbr_count, nbr_moist_sum / nbr_count, nbr_max_int


class ExtendedSnapshotFeatures:
    """Rich geospatial, neighbourhood, exposure, and optional temporal-delta extractor.

    Strictly uses current and past state (never future simulation states).
    """

    def __init__(self, include_temporal_deltas: bool = False):
        self.include_temporal_deltas = include_temporal_deltas
        self.names = EXTENDED_FEATURE_NAMES + (TEMPORAL_DELTA_NAMES if include_temporal_deltas else ())

    def transform(
        self,
        engine,
        *,
        previous_weather: dict | None = None,
        previous_mean_moisture: float | None = None,
    ) -> np.ndarray:
        w = engine.weather
        slope, aspect_sin, aspect_cos = _terrain_derivatives(engine.elevation)
        dist_m = _distance_to_active_fire_m(engine.state)
        nbr_burn, nbr_fuel, nbr_moist, nbr_max_int = _neighbourhood_stats(
            engine.state, engine.fuel, engine.moisture, engine.intensity
        )
        history_flag = engine.history.astype(float)
        proximity = np.exp(-dist_m / 500.0)
        exposure = np.clip(
            engine.fuel * (1.0 - engine.moisture) * np.clip(engine.vegetation / 5.0, 0.0, 1.0) * (0.3 + 0.7 * proximity),
            0.0,
            1.0,
        )
        planes = [
            engine.elevation,
            slope,
            aspect_sin,
            aspect_cos,
            engine.vegetation,
            engine.fuel,
            engine.moisture,
            np.full((GRID_ROWS, GRID_COLS), w.temperature_c),
            np.full((GRID_ROWS, GRID_COLS), w.relative_humidity_pct),
            np.full((GRID_ROWS, GRID_COLS), w.wind_speed_m_s),
            np.full((GRID_ROWS, GRID_COLS), np.sin(np.deg2rad(w.wind_from_degrees))),
            np.full((GRID_ROWS, GRID_COLS), np.cos(np.deg2rad(w.wind_from_degrees))),
            engine.intensity,
            history_flag,
            dist_m,
            nbr_burn,
            nbr_fuel,
            nbr_moist,
            nbr_max_int,
            exposure,
        ]
        if self.include_temporal_deltas:
            prev_w = previous_weather or {}
            d_temp = w.temperature_c - float(prev_w.get("temperature_c", w.temperature_c))
            d_hum = w.relative_humidity_pct - float(prev_w.get("relative_humidity_pct", w.relative_humidity_pct))
            d_wind = w.wind_speed_m_s - float(prev_w.get("wind_speed_m_s", w.wind_speed_m_s))
            cur_m = float(engine.moisture.mean())
            d_moist = cur_m - (cur_m if previous_mean_moisture is None else float(previous_mean_moisture))
            planes += [np.full((GRID_ROWS, GRID_COLS), v) for v in (d_temp, d_hum, d_wind, d_moist)]
        values = np.stack(planes, axis=-1).reshape(GRID_ROWS * GRID_COLS, -1)
        if not np.isfinite(values).all():
            raise ValueError("Extended features must be finite")
        return values


def features(engine):
    return SnapshotFeatures().transform(engine)
