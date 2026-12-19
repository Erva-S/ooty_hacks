"""Offline risk interfaces. Never infer training provenance from file presence."""
from typing import Protocol
from pathlib import Path
import json
import numpy as np

from backend.preprocessing.features import FEATURE_NAMES,features

class Estimator(Protocol):
    def predict(self,engine)->dict:...

class PhysicsEstimator:
    def predict(self,engine):
        return dict(kind="physics_informed_score",provenance="physics_simulation",input_provenance=engine.input_metadata,values=engine.forecast())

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
