"""Canonical snapshot features: no knowledge of raw CSV/raster schemas."""
from typing import Protocol
import numpy as np
FEATURE_NAMES=("elevation_m","fuel_fraction","moisture_fraction","vegetation","intensity","temperature_c","humidity_pct","wind_speed_m_s","wind_sin","wind_cos")
class FeatureExtractor(Protocol):
    names:tuple[str,...]
    def transform(self,engine)->np.ndarray:...
class SnapshotFeatures:
    names=FEATURE_NAMES
    def transform(self,engine):
        w=engine.weather
        planes=[engine.elevation,engine.fuel,engine.moisture,engine.vegetation,engine.intensity]
        planes += [np.full((64,64),v) for v in (w.temperature_c,w.relative_humidity_pct,w.wind_speed_m_s,np.sin(np.deg2rad(w.wind_from_degrees)),np.cos(np.deg2rad(w.wind_from_degrees)))]
        values=np.stack(planes,axis=-1).reshape(4096,-1)
        if not np.isfinite(values).all():raise ValueError("Features must be finite")
        return values
def features(engine):return SnapshotFeatures().transform(engine)
