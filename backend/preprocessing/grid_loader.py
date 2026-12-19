"""Source adapters produce canonical arrays; no source columns enter the engine."""
from pathlib import Path
from typing import Protocol
import hashlib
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
