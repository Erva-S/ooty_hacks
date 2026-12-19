"""Offline risk interfaces. Never infer training provenance from file presence."""
from typing import Protocol
from pathlib import Path
import json
import numpy as np

FEATURE_NAMES=("elevation_m","fuel_fraction","moisture_fraction","vegetation","intensity","temperature_c","humidity_pct","wind_speed_m_s","wind_sin","wind_cos")
def features(engine):
    w=engine.weather
    planes=[engine.elevation,engine.fuel,engine.moisture,engine.vegetation,engine.intensity]
    planes += [np.full((64,64),v) for v in (w.temperature_c,w.relative_humidity_pct,w.wind_speed_m_s,np.sin(np.deg2rad(w.wind_from_degrees)),np.cos(np.deg2rad(w.wind_from_degrees)))]
    return np.stack(planes,axis=-1).reshape(4096,-1)

class Estimator(Protocol):
    def predict(self,engine)->dict:...

class PhysicsEstimator:
    def predict(self,engine):
        return dict(kind="physics_informed_score",provenance="synthetic_development",values=engine.forecast())

class NumericalEstimator:
    def __init__(self,model,manifest):
        self.model=model;self.manifest=manifest
    @classmethod
    def load(cls,path:Path,*,trusted=False):
        if not trusted:raise ValueError("Only explicitly trusted local joblib artifacts may be loaded")
        manifest=json.loads(path.with_suffix(".json").read_text())
        if manifest.get("feature_names")!=list(FEATURE_NAMES) or manifest.get("label_origin")!="observed":
            raise ValueError("Incompatible feature schema or unverified labels")
        import joblib
        return cls(joblib.load(path),manifest)
    def predict(self,engine):
        probabilities=self.model.predict_proba(features(engine))
        classes=list(self.model.classes_)
        if 1 not in classes:raise ValueError("Model requires positive class 1")
        p=np.asarray(probabilities[:,classes.index(1)])
        if p.shape!=(4096,) or not np.isfinite(p).all() or ((p<0)|(p>1)).any():raise ValueError("Invalid model output")
        return dict(kind="trained_probability",provenance=self.manifest,values=p.reshape(64,64))
