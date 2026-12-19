"""Synthetic physics-informed CA; rates are illustrative, not field-calibrated."""
from dataclasses import dataclass, replace
from copy import deepcopy
import numpy as np
from backend.simulation.inputs import GridInput

N=64
UNBURNED,BURNING,BURNED,SUPPRESSED,NONBURNABLE=range(5)

@dataclass
class Weather:
    temperature_c: float=30.
    relative_humidity_pct: float=35.
    wind_speed_m_s: float=4.
    wind_from_degrees: float=270.

@dataclass
class Physics:
    base_rate_m_s: float=.06
    fuel_consumption_per_s: float=.00015
    suppression_decay: float=.85
    horizon: int=3
    def __post_init__(self):
        if self.base_rate_m_s<0 or self.fuel_consumption_per_s<0 or not 0<=self.suppression_decay<=1 or not 1<=self.horizon<=10:
            raise ValueError("Invalid physics configuration")

class Engine:
    def __init__(self, seed=2026, ignitions=((32,32),), physics=None, *, grid:GridInput):
        self.seed=seed
        self.physics=physics or Physics()
        self.input_metadata=grid.metadata()
        self.traversable=grid.traversable.copy()
        self.elevation=grid.elevation_m.copy()
        self.fuel=grid.fuel_fraction.copy()
        self.moisture=grid.moisture_fraction.copy()
        self.vegetation=grid.vegetation_factor.copy()
        self.state=np.where(self.fuel>0,UNBURNED,NONBURNABLE).astype(np.uint8)
        self.intensity=np.zeros((N,N))
        self.suppression=np.zeros((N,N))
        self.history=np.zeros((N,N),bool)
        self.weather=Weather()
        self.timestep=0
        self.peak=0.
        for r,c in ignitions:
            if not (0<=r<N and 0<=c<N): raise ValueError("Ignition outside grid")
            if self.fuel[r,c]>0:
                self.state[r,c]=BURNING
                self.history[r,c]=True
                self.intensity[r,c]=self.fuel[r,c]
        self.peak=float(self.intensity.max())
    def risk(self):
        # Hazard = spread speed / neighbour distance, integrated over 600 seconds.
        hazard=np.zeros((N,N))
        burning=(self.state==BURNING)*self.intensity
        w=self.weather
        angle=np.deg2rad(w.wind_from_degrees+180)
        wind=np.array([-np.cos(angle),np.sin(angle)])
        atmosphere=np.exp(np.clip((w.temperature_c-20)*.015,-2,2))*(1-w.relative_humidity_pct/100)
        for dr in (-1,0,1):
            for dc in (-1,0,1):
                if dr==dc==0: continue
                sr=slice(max(0,-dr),min(N,N-dr)); sc=slice(max(0,-dc),min(N,N-dc))
                tr=slice(max(0,dr),min(N,N+dr)); tc=slice(max(0,dc),min(N,N+dc))
                distance=100*np.hypot(dr,dc)
                alignment=np.dot(wind,[dr,dc])/np.hypot(dr,dc)
                slope=(self.elevation[tr,tc]-self.elevation[sr,sc])/distance
                rate=self.physics.base_rate_m_s*np.exp(np.clip(.12*w.wind_speed_m_s*alignment+3*slope,-4,4))
                hazard[tr,tc]+=rate/distance*burning[sr,sc]
        hazard*=atmosphere*self.vegetation*self.fuel*(1-self.moisture)**2*(1-self.suppression)
        p=-np.expm1(-600*np.maximum(hazard,0))
        p[~np.isin(self.state,[UNBURNED,SUPPRESSED])]=0
        return np.clip(p,0,1)
    def suppress(self,target,amount):
        r,c=target
        amount=float(np.clip(amount,0,1))
        self.suppression[r,c]=min(1,self.suppression[r,c]+amount)
        self.intensity[r,c]*=1-amount
        if self.state[r,c]==BURNING and self.intensity[r,c]<.08:
            self.state[r,c]=SUPPRESSED
    def step(self):
        return self._advance(self.risk())
    def _advance(self,p):
        old=self.state==BURNING
        # Same cell/time random field regardless of interventions or forecasts.
        u=np.random.default_rng(np.random.SeedSequence([self.seed,self.timestep])).random((N,N))
        ignite=u<p
        self.fuel[old]=np.maximum(0,self.fuel[old]-600*self.physics.fuel_consumption_per_s)
        self.state[old & (self.fuel<=0)]=BURNED
        self.state[ignite]=BURNING
        self.history|=ignite
        active=self.state==BURNING
        self.intensity=np.where(active,self.fuel*(1-self.moisture)*(1-self.suppression),0)
        extinguish=active & (self.intensity<.02)
        self.state[extinguish]=SUPPRESSED
        self.intensity[extinguish]=0
        self.suppression*=self.physics.suppression_decay
        self.timestep+=1
        self.peak=max(self.peak,float(self.intensity.max()))
        return p
    def forecast(self,horizon=None):
        clone=deepcopy(self)
        risk=np.zeros((N,N))
        for _ in range(horizon or self.physics.horizon):
            p=clone.risk()
            risk=1-(1-risk)*(1-p)
            clone._advance(p)
        return risk
