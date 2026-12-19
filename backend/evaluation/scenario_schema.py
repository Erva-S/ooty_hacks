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
CATEGORIES=("wind_reversal","extreme_wind","humidity_drop","dense_vegetation","dry_fuel","multiple_ignitions","limited_resources","unit_failure","resource_depletion","inaccessible_terrain","rapid_expansion","combined")
class Units(Strict):
    distance:Literal["m"]="m"
    time:Literal["s"]="s"
    temperature:Literal["degC"]="degC"
    wind_speed:Literal["m/s"]="m/s"
    humidity:Literal["percent"]="percent"
    moisture:Literal["fraction"]="fraction"
    fuel:Literal["fraction"]="fraction"
class AgentSettings(Strict):
    speed_m_s:float=Field(default=1.,ge=.2,le=5)
    capability:float=Field(default=.9,gt=0,le=1)
    cooldown_steps:int=Field(default=1,ge=0,le=20)
class Environment(Strict):
    fuel_fraction:float|None=Field(default=None,ge=0,le=1)
    moisture_fraction:float|None=Field(default=None,ge=0,le=1)
    vegetation_factor:float=Field(default=1.,ge=0,le=5)
    spread_rate_m_s:float=Field(default=.06,ge=0,le=1)
    blocked_cells:list[Cell]=Field(default_factory=list,max_length=4096)
class SyntheticScenario(Strict):
    scenario_id:str|None=Field(default=None,pattern=r"^[a-zA-Z0-9_-]{1,80}$")
    category:Literal["wind_reversal","extreme_wind","humidity_drop","dense_vegetation","dry_fuel","multiple_ignitions","limited_resources","unit_failure","resource_depletion","inaccessible_terrain","rapid_expansion","combined"]="combined"
    measurement_units:Units=Field(default_factory=Units)
    environment:Environment=Field(default_factory=Environment)
    agent_settings:AgentSettings=Field(default_factory=AgentSettings)
    expected_invariants:list[Literal["finite_grid","resource_bounds","movement_limit","unique_targets","safe_traversal","fuel_nonnegative"]]=Field(default_factory=lambda:["finite_grid","resource_bounds","movement_limit","unique_targets","safe_traversal","fuel_nonnegative"],min_length=1)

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
        blocked=[(p.row,p.col) for p in self.environment.blocked_cells]
        if len(set(blocked))!=len(blocked):raise ValueError("Duplicate blocked cells")
        starts={(30,28+i) for i in range(self.units)}
        if starts & set(blocked):raise ValueError("Blocked initial agent position")
        if starts & {(p.row,p.col) for p in self.ignitions}:raise ValueError("Ignition overlaps initial agent position")
        if self.environment.fuel_fraction==0:raise ValueError("Ignitions require positive fuel")
        if len(set(self.expected_invariants))!=len(self.expected_invariants):raise ValueError("Duplicate invariants")
        return self
    def provenance(self):return self.origin
