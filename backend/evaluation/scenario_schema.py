"""Validate untrusted scenario suggestions before numerical simulation."""
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field,model_validator
class Strict(BaseModel):
    model_config=ConfigDict(extra="forbid",allow_inf_nan=False,strict=True)
class Cell(Strict):
    row:int=Field(ge=0,le=63)
    col:int=Field(ge=0,le=63)
class ScenarioWeather(Strict):
    temperature_c:float=Field(ge=-50,le=70)
    relative_humidity_pct:float=Field(ge=0,le=100)
    wind_speed_m_s:float=Field(ge=0,le=60)
    wind_from_degrees:float=Field(ge=0,lt=360)
class WeatherEvent(Strict):
    timestep:int=Field(ge=0)
    weather:ScenarioWeather
class FailureEvent(Strict):
    timestep:int=Field(ge=0)
    agent_id:int=Field(ge=0)
class SyntheticScenario(Strict):
    name:str=Field(min_length=1,max_length=100)
    seed:int=Field(ge=0,le=4294967295)
    origin:Literal["local_authored_synthetic","adaption_invent_synthetic"]
    ignitions:list[Cell]=Field(min_length=1,max_length=64)
    horizon_steps:int=Field(ge=1,le=100)
    units:int=Field(ge=0,le=8)
    budget_per_unit:float=Field(ge=0,le=100)
    weather:ScenarioWeather
    weather_events:list[WeatherEvent]=Field(default_factory=list,max_length=20)
    failures:list[FailureEvent]=Field(default_factory=list,max_length=8)
    @model_validator(mode="after")
    def consistency(self):
        if len({(p.row,p.col) for p in self.ignitions})!=len(self.ignitions):raise ValueError("Duplicate ignition")
        times=[e.timestep for e in self.weather_events]
        if times!=sorted(set(times)):raise ValueError("Weather events must be unique and time ordered")
        if any(e.timestep>=self.horizon_steps for e in self.weather_events+self.failures):raise ValueError("Event outside simulation horizon")
        if any(e.agent_id>=self.units for e in self.failures):raise ValueError("Failure references nonexistent unit")
        if len({e.agent_id for e in self.failures})!=len(self.failures):raise ValueError("Duplicate unit failure")
        return self
    def provenance(self):return self.origin
