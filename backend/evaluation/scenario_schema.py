"""Numerical gate for any future Invent-generated scenario suggestions."""
from pydantic import BaseModel,ConfigDict,Field
from backend.api.schemas import Cell,WeatherUpdate
class SyntheticScenario(BaseModel):
    model_config=ConfigDict(extra="forbid")
    name:str=Field(min_length=1)
    seed:int=Field(ge=0)
    ignitions:list[Cell]=Field(min_length=1,max_length=64)
    horizon_steps:int=Field(ge=1,le=1000)
    units:int=Field(ge=0,le=8)
    budget_per_unit:float=Field(ge=0,le=100,allow_inf_nan=False)
    weather:WeatherUpdate
    def provenance(self):return "synthetic_generated_scenario_not_observation"
