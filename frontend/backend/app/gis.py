from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

GRID_SIZE = 64
CELL_SIZE_M = 100
CENTER_LAT = 34.98
CENTER_LON = -84.17

# 6.4 km x 6.4 km centered at (34.98 N, 84.17 W)
HALF_LAT_DEG = 0.02884
HALF_LON_DEG = 0.03508
SOUTH = CENTER_LAT - HALF_LAT_DEG
NORTH = CENTER_LAT + HALF_LAT_DEG
WEST = CENTER_LON - HALF_LON_DEG
EAST = CENTER_LON + HALF_LON_DEG
BOUNDS = [WEST, SOUTH, EAST, NORTH]

FUEL_NAMES = (
    "Riparian / Meadow",
    "Mixed Woodland",
    "Dense Conifer",
    "Dry Ridge Scrub",
)


@dataclass(frozen=True)
class TerrainData:
    elevation: np.ndarray  # (64, 64) meters
    slope: np.ndarray      # (64, 64) degrees
    aspect_rad: np.ndarray # (64, 64) radians
    solar_exposure: np.ndarray
    topographic_wetness: np.ndarray
    moisture: np.ndarray   # (64, 64) 0..100 %
    vegetation: np.ndarray # (64, 64) 0..1 density
    fuel_code: np.ndarray  # (64, 64) int 0..3
    fuel_dryness_index: np.ndarray
    hist_prior: np.ndarray # (64, 64) 0..1 historical ignition prior
    weather_schedule: list[dict[str, Any]]
    dataset_qa: list[dict[str, Any]]
    preprocessing_report: dict[str, Any]
    bundle: Any = None


def cell_to_latlon(row: int, col: int) -> tuple[float, float]:
    """Convert grid (row, col) where row 0 is north into geographic (lat, lon)."""
    lat = NORTH - ((row + 0.5) / GRID_SIZE) * (NORTH - SOUTH)
    lon = WEST + ((col + 0.5) / GRID_SIZE) * (EAST - WEST)
    return round(lat, 6), round(lon, 6)


def _smooth_noise(h: int, w: int, seed: int, scale: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    gh = max(2, h // scale + 2)
    gw = max(2, w // scale + 2)
    coarse = rng.random((gh, gw))
    img = Image.fromarray((coarse * 255).astype(np.uint8), mode="L").resize(
        (w, h), resample=Image.Resampling.BICUBIC
    )
    return np.asarray(img, dtype=np.float64) / 255.0


def _compute_relief_grid(rows: int, cols: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Compute continuous terrain elevation, creek valley mask, moisture, and vegetation at any resolution."""
    r = np.linspace(-1.0, 1.0, rows)
    c = np.linspace(-1.0, 1.0, cols)
    yy, xx = np.meshgrid(r, c, indexing="ij")

    ridge_main = np.exp(-((xx - 0.15 * np.sin(yy * 2.2) + 0.18) ** 2) / 0.28)
    ridge_east = 0.72 * np.exp(-(((xx - 0.55) ** 2) / 0.18 + ((yy + 0.25) ** 2) / 0.35))
    peak_nw = 0.85 * np.exp(-(((xx + 0.42) ** 2) / 0.16 + ((yy + 0.38) ** 2) / 0.16))
    undulation = (
        0.18 * np.sin(xx * 3.4 + 0.4) * np.cos(yy * 2.7 - 0.2)
        + 0.12 * np.sin(xx * 6.5 - yy * 4.8)
    )

    creek_dist = np.abs(yy - (0.65 * xx + 0.18 + 0.03 * np.sin(xx * 5.0)))
    valley_carve = 0.38 * np.exp(-(creek_dist ** 2) / 0.045)

    raw_norm = 0.45 * ridge_main + 0.32 * ridge_east + 0.35 * peak_nw + undulation - valley_carve
    raw_norm = (raw_norm - raw_norm.min()) / (raw_norm.max() - raw_norm.min() + 1e-9)
    elevation = 1140.0 + raw_norm * 1320.0

    valley_wetness = np.exp(-(creek_dist ** 2) / 0.06)
    elev_factor = (elevation - elevation.min()) / (elevation.max() - elevation.min() + 1e-9)
    moisture = np.clip(
        58.0 * valley_wetness + 34.0 * (1.0 - elev_factor) + 8.0 * np.cos(xx * 4.0 + yy * 3.0),
        12.0,
        88.0,
    )
    veg_noise = 0.25 * np.sin(xx * 5.2) * np.cos(yy * 4.9) + 0.15 * np.cos((xx + yy) * 7.0)
    vegetation = np.clip(0.62 - 0.18 * elev_factor + 0.14 * valley_wetness + veg_noise, 0.22, 0.96)
    return elevation, creek_dist, moisture, vegetation


def build_terrain_data(data_root: Path | None = None) -> TerrainData:
    """Build 64x64 terrain and engineered features via the reproducible preprocessing pipeline."""
    from .preprocessing import run_preprocessing_pipeline

    root = data_root or (Path(__file__).resolve().parents[1] / "data")
    bundle = run_preprocessing_pipeline(root)
    return TerrainData(
        elevation=bundle.elevation,
        slope=bundle.slope,
        aspect_rad=bundle.aspect_rad,
        solar_exposure=bundle.solar_exposure,
        topographic_wetness=bundle.topographic_wetness,
        moisture=bundle.moisture,
        vegetation=bundle.vegetation,
        fuel_code=bundle.fuel_code,
        fuel_dryness_index=bundle.fuel_dryness_index,
        hist_prior=bundle.hist_prior,
        weather_schedule=bundle.weather_schedule,
        dataset_qa=bundle.dataset_qa,
        preprocessing_report=bundle.report,
        bundle=bundle,
    )


def generate_offline_rasters(terrain: TerrainData, output_dirs: list[Path]) -> None:
    """
    Generate crisp continuous 1024x1024 offline satellite orthophoto and DEM hillshade PNGs.
    Saves identical copies to every target static asset directory so offline mode works everywhere.
    """
    size = 1024
    elev_m, creek_dist, moist_pct, veg_hi = _compute_relief_grid(size, size)
    elev_hi = (elev_m - elev_m.min()) / (elev_m.max() - elev_m.min() + 1e-9)
    moist_hi = (moist_pct - moist_pct.min()) / (moist_pct.max() - moist_pct.min() + 1e-9)

    # Multi-scale forest canopy micro-texture
    n1 = _smooth_noise(size, size, seed=7, scale=28)
    n2 = _smooth_noise(size, size, seed=19, scale=10)
    n3 = _smooth_noise(size, size, seed=42, scale=4)
    canopy_tex = 0.45 * n1 + 0.35 * n2 + 0.20 * n3

    # Continuous directional hillshade (NW sun azimuth 315°, altitude 38°)
    dy, dx = np.gradient(elev_m * 1.4, 6.25, 6.25)
    slope_r = np.arctan(np.hypot(dx, dy))
    aspect_r = np.arctan2(-dy, dx)
    zenith = math.radians(52.0)
    azimuth = math.radians(315.0)
    hillshade = (
        math.cos(zenith) * np.cos(slope_r)
        + math.sin(zenith) * np.sin(slope_r) * np.cos(azimuth - aspect_r)
    )
    hillshade = np.clip(0.42 + 0.72 * hillshade, 0.28, 1.25)

    # Natural forested mountain satellite palette (deep pine, olive canopy, tan dry scrub, slate peaks)
    dryness = 1.0 - moist_hi
    r_ch = 26 + 34 * dryness + 22 * (1.0 - veg_hi) + 24 * canopy_tex + 16 * elev_hi
    g_ch = 48 + 46 * veg_hi + 16 * moist_hi + 26 * canopy_tex - 10 * elev_hi
    b_ch = 32 + 18 * moist_hi + 14 * elev_hi + 12 * canopy_tex

    # Exposed granite / alpine ridge crest highlights
    rock_mask = np.clip((elev_hi - 0.70) * 3.0, 0.0, 0.75) * (1.0 - veg_hi * 0.45)
    r_ch = r_ch * (1 - rock_mask) + 112 * rock_mask
    g_ch = g_ch * (1 - rock_mask) + 114 * rock_mask
    b_ch = b_ch * (1 - rock_mask) + 106 * rock_mask

    # Riparian stream ribbon along creek corridor
    creek_mask = np.clip(1.0 - creek_dist / 0.016, 0.0, 1.0)
    r_ch = r_ch * (1 - 0.7 * creek_mask) + 42 * (0.7 * creek_mask)
    g_ch = g_ch * (1 - 0.7 * creek_mask) + 84 * (0.7 * creek_mask)
    b_ch = b_ch * (1 - 0.7 * creek_mask) + 92 * (0.7 * creek_mask)

    rgb = np.stack([r_ch * hillshade, g_ch * hillshade, b_ch * hillshade], axis=-1)
    rgb = np.clip(rgb, 0, 255).astype(np.uint8)
    sat_img = Image.fromarray(rgb, mode="RGB")

    # Subtle forest service road / firebreak path
    draw = ImageDraw.Draw(sat_img, "RGBA")
    road_pts = [
        (int(size * (0.06 + i * 0.09)), int(size * (0.86 - i * 0.06 + 0.03 * math.sin(i))))
        for i in range(11)
    ]
    draw.line(road_pts, fill=(138, 128, 108, 115), width=3)

    # Crisp shaded relief + contour bands for DEM hillshade raster
    contour_band = ((elev_m % 120.0) < 9.0).astype(np.float64) * 0.16
    hs_norm = np.clip((hillshade - 0.28) / 0.97, 0.0, 1.0)
    hs_val = np.clip(35 + hs_norm * 175 + elev_hi * 30 - contour_band * 85, 18, 240)
    hs_rgb = np.stack([hs_val * 0.68, hs_val * 0.85, hs_val * 0.78], axis=-1).astype(np.uint8)
    hs_img = Image.fromarray(hs_rgb, mode="RGB")

    for target_dir in output_dirs:
        target_dir.mkdir(parents=True, exist_ok=True)
        sat_img.save(target_dir / "satellite_ortho.png", format="PNG", optimize=True)
        hs_img.save(target_dir / "dem_hillshade.png", format="PNG", optimize=True)
