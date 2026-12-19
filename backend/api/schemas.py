from typing import Literal
from pydantic import BaseModel,ConfigDict,Field

class Strict(BaseModel):
    model_config=ConfigDict(extra="forbid",allow_inf_nan=False)
class Cell(Strict):
    row:int=Field(ge=0,le=63)
    col:int=Field(ge=0,le=63)
class PhysicsConfig(Strict):
    base_rate_m_s:float=Field(default=.06,ge=0,le=5)
    fuel_consumption_per_s:float=Field(default=.00015,ge=0,le=.01)
    suppression_decay:float=Field(default=.85,ge=0,le=1)
    horizon:int=Field(default=3,ge=1,le=10)
class Start(Strict):
    physics:PhysicsConfig=Field(default_factory=PhysicsConfig)
    seed:int=Field(default=2026,ge=0)
    strategy:Literal["none","nearest","optimized"]="optimized"
    adaptation_enabled:bool=True
    units:int=Field(default=3,ge=0,le=8)
    budget:float=Field(default=10,ge=0,le=100)
    ignitions:list[Cell]=Field(default_factory=lambda:[Cell(row=32,col=32)],min_length=1,max_length=64)
class Revision(Strict):
    expected_revision:int|None=Field(default=None,ge=0)
class Step(Revision):
    steps:int=Field(default=1,ge=1,le=100)
class WeatherUpdate(Revision):
    temperature_c:float=Field(default=30,ge=-50,le=70)
    relative_humidity_pct:float=Field(default=35,ge=0,le=100)
    wind_speed_m_s:float=Field(default=4,ge=0,le=60)
    wind_from_degrees:float=Field(default=270,ge=0,lt=360)
class Resources(Revision):
    agent_id:int=Field(ge=0)
    resources:float|None=Field(default=None,ge=0,le=100)
    failed:bool|None=None
    speed_m_s:float|None=Field(default=None,gt=0,le=10)
    capability:float|None=Field(default=None,gt=0,le=1)
    cooldown_steps:int|None=Field(default=None,ge=0,le=100)
class Adaptation(Revision):
    enabled:bool
    horizon_steps:int=Field(default=3,ge=1,le=10)
    reassignment_threshold:float=Field(default=.2,ge=0,le=2)
class Comparison(Strict):
    seeds:list[int]=Field(default_factory=lambda:[1,2],min_length=1,max_length=5)
    scenarios:list[str]=Field(default_factory=lambda:["steady"],min_length=1,max_length=11)
    horizon_steps:int=Field(default=20,ge=1,le=100)
class Snapshot(BaseModel):
    revision:int
    timestep:int
    simulation_time_s:int
    status:str
    provenance:str
    input_metadata:dict
    grid:dict
    risk:dict
    weather:dict
    agents:list[dict]
    metrics:dict

class ScenarioLoad(Revision):
    strategy:Literal["A","B","C","D"]="D"
class StressRun(Strict):
    scenario_ids:list[str]=Field(min_length=1,max_length=50)
