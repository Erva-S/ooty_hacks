"""Canonical numerical simulation inputs; independent of file formats and providers."""
from dataclasses import dataclass
from typing import Literal
import numpy as np
from backend.config import GRID_ROWS,GRID_COLS

@dataclass(frozen=True)
class GridInput:
    elevation_m: np.ndarray
    fuel_fraction: np.ndarray
    moisture_fraction: np.ndarray
    vegetation_factor: np.ndarray
    source_id: str
    origin: Literal["synthetic","observed"]
    source_sha256: str
    crs: str|None=None
    traversable: np.ndarray|None=None
    def __post_init__(self):
        if self.origin not in ("synthetic","observed") or not self.source_id:
            raise ValueError("Explicit source identity and origin required")
        if len(self.source_sha256)!=64 or any(c not in "0123456789abcdef" for c in self.source_sha256):
            raise ValueError("Source SHA256 required")
        for name in ("elevation_m","fuel_fraction","moisture_fraction","vegetation_factor"):
            a=np.array(getattr(self,name),dtype=float,copy=True)
            if a.shape!=(GRID_ROWS,GRID_COLS) or not np.isfinite(a).all():
                raise ValueError(f"{name}: expected finite 64x64 values")
            if name in ("fuel_fraction","moisture_fraction") and ((a<0)|(a>1)).any():
                raise ValueError(f"{name}: expected fraction in [0,1]")
            if name=="vegetation_factor" and ((a<0)|(a>10)).any():
                raise ValueError("vegetation_factor: expected [0,10]")
            a.setflags(write=False)
            object.__setattr__(self,name,a)
        mask=np.ones((64,64),dtype=bool) if self.traversable is None else np.array(self.traversable,copy=True)
        if mask.shape!=(64,64) or mask.dtype!=np.bool_:raise ValueError("traversable requires a 64x64 boolean mask")
        mask.setflags(write=False)
        object.__setattr__(self,"traversable",mask)
    def metadata(self):
        return dict(source_id=self.source_id,origin=self.origin,source_sha256=self.source_sha256,crs=self.crs,
                    cell_size_m=100,shape=[64,64])
