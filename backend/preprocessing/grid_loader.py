"""Source adapters produce canonical arrays; no source columns enter the engine."""
from pathlib import Path
from typing import Protocol
import hashlib
from functools import lru_cache
import numpy as np
from backend.preprocessing.audit import load_csv,read_spec
from backend.simulation.inputs import GridInput

class GridLoader(Protocol):
    def load(self)->GridInput:...

class SyntheticFixtureLoader:
    def __init__(self,root:Path|None=None,vegetation_factor:float=1):
        self.root=root or Path(__file__).resolve().parents[1]/"data"/"fixtures"
        self.vegetation_factor=vegetation_factor
    def load(self):
        root=self.root.resolve()
        data_hash=hashlib.sha256((root/"synthetic_grid.csv").read_bytes()).hexdigest()
        spec_hash=hashlib.sha256((root/"synthetic_grid.spec.json").read_bytes()).hexdigest()
        return _cached_fixture(str(root),data_hash,spec_hash,self.vegetation_factor)
    def _load_uncached(self):
        path=self.root/"synthetic_grid.csv"
        spec=read_spec(self.root/"synthetic_grid.spec.json")
        if spec.provenance!="synthetic":raise ValueError("Fixture loader accepts only synthetic inputs")
        rows,report=load_csv(path,spec,allow_synthetic=True)
        arrays={k:np.zeros((64,64)) for k in ("elevation_m","fuel_fraction","moisture_fraction")}
        for record in rows:
            for k in arrays:arrays[k][record["row"],record["col"]]=record[k]
        return GridInput(**arrays,vegetation_factor=np.full((64,64),self.vegetation_factor),
            source_id=spec.dataset_id,origin="synthetic",source_sha256=report.source_sha256)

class ArrayLoader:
    """Official source adapters can inject already aligned, unit-normalized arrays."""
    def __init__(self,grid:GridInput):self.grid=grid
    def load(self):return self.grid


@lru_cache(maxsize=4)
def _cached_official_grid(root_str: str, vegetation_factor: float) -> GridInput:
    from backend.blackout.data import load_blackout_bundle
    base = Path(root_str).resolve()
    bundle = load_blackout_bundle(base)
    terrain_path = base / "core_reference" / "terrain.csv"
    data_hash = hashlib.sha256(terrain_path.read_bytes()).hexdigest()
    # Non-burnable rock keeps fuel=0 so fire cannot ignite it, while units remain free to route across traversable cells.
    fuel = np.where(bundle.burnable, bundle.fuel, 0.0)
    return GridInput(
        elevation_m=bundle.elevation_m.copy(),
        fuel_fraction=fuel.astype(float),
        moisture_fraction=bundle.moisture.astype(float),
        vegetation_factor=np.full((64, 64), vegetation_factor),
        source_id="core_reference/terrain.csv",
        origin="observed",
        source_sha256=data_hash,
        traversable=np.ones((64, 64), dtype=bool),
    )


class OfficialTerrainLoader:
    """Load unit-normalized 64x64 terrain arrays from official core_reference/terrain.csv."""

    def __init__(self, root: Path | None = None, vegetation_factor: float = 1.0):
        from backend.blackout.data import DEFAULT_OFFICIAL_DIR
        self.root = (root or DEFAULT_OFFICIAL_DIR).resolve()
        self.vegetation_factor = vegetation_factor

    def load(self) -> GridInput:
        return _cached_official_grid(str(self.root), self.vegetation_factor)


def load_official_weather_baseline(root: Path | None = None) -> dict:
    """Summarize initial hour-0 environmental baselines from core_reference/weather.csv."""
    import pandas as pd
    from backend.blackout.data import DEFAULT_OFFICIAL_DIR
    base = (root or DEFAULT_OFFICIAL_DIR).resolve()
    path = base / "core_reference" / "weather.csv"
    if not path.exists():
        return {"temperature_c": 26.0, "relative_humidity_pct": 32.0, "wind_speed_m_s": 5.0, "wind_from_degrees": 90.0}
    df = pd.read_csv(path).drop_duplicates()
    df["wind_ms"] = np.where(df["speed_unit"] == "km/h", df["wind_speed"] / 3.6, df["wind_speed"])
    h0 = df[df["hour"] == int(df["hour"].min())] if "hour" in df.columns else df
    ws = float(h0["wind_ms"].dropna().mean()) if h0["wind_ms"].notna().any() else 5.0
    rad = np.deg2rad(h0["wind_from_deg"].dropna().to_numpy(dtype=float))
    wdeg = float(np.degrees(np.arctan2(np.mean(np.sin(rad)), np.mean(np.cos(rad)))) % 360.0) if len(rad) else 90.0
    return {
        "temperature_c": round(float(h0["temp_c"].dropna().mean()), 2),
        "relative_humidity_pct": round(float(h0["humidity_pct"].dropna().mean()), 2),
        "wind_speed_m_s": round(ws, 2),
        "wind_from_degrees": round(wdeg, 1),
    }


def load_official_resources(root: Path | None = None) -> list[dict]:
    """Load the 6 official suppression unit specs from core_reference/resources.csv."""
    from backend.blackout.data import DEFAULT_OFFICIAL_DIR, load_blackout_bundle
    base = (root or DEFAULT_OFFICIAL_DIR).resolve()
    bundle = load_blackout_bundle(base)
    return [
        {
            **u,
            "speed_m_s": float(u["speed_m_per_min"]) / 60.0,
            "cooldown_steps": max(1, int(round(float(u["cooldown_min"]) / 10.0))),
        }
        for u in bundle.resources
    ]

@lru_cache(maxsize=8)
def _cached_fixture(root,data_hash,spec_hash,vegetation):
    grid=SyntheticFixtureLoader(Path(root),vegetation)._load_uncached()
    if grid.source_sha256!=data_hash:raise ValueError("Fixture changed during loading")
    return grid
