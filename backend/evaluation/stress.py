"""Offline paired execution, operational invariants and reproducible fingerprints."""
from dataclasses import asdict
import hashlib,json
import numpy as np
from backend.runtime import Session
from backend.preprocessing.grid_loader import SyntheticFixtureLoader,ArrayLoader,OfficialTerrainLoader
from backend.simulation.inputs import GridInput
from backend.simulation.engine import Weather,BURNING
from backend.evaluation.scenario_schema import SyntheticScenario

def fingerprint(scenario,include_seed=True):
    data=scenario.model_dump(exclude={"name","scenario_id","origin","category","expected_invariants"})
    data["ignitions"]=sorted(data["ignitions"],key=lambda x:(x["row"],x["col"]))
    data["environment"]["blocked_cells"]=sorted(data["environment"]["blocked_cells"],key=lambda x:(x["row"],x["col"]))
    data["failures"]=sorted(data["failures"],key=lambda x:(x["timestep"],x["agent_id"]))
    if not include_seed:data.pop("seed",None)
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def identity(scenario):
    return scenario.scenario_id or "local-"+fingerprint(scenario)[:16]

def prepare_grid(scenario,terrain_source:str="synthetic"):
    source=OfficialTerrainLoader().load() if terrain_source=="official" else SyntheticFixtureLoader().load()
    env=scenario.environment
    fuel=source.fuel_fraction.copy() if env.fuel_fraction is None else np.full((64,64),env.fuel_fraction)
    moisture=source.moisture_fraction.copy() if env.moisture_fraction is None else np.full((64,64),env.moisture_fraction)
    mask=np.ones((64,64),dtype=bool)
    for cell in env.blocked_cells:mask[cell.row,cell.col]=False
    origin="observed" if terrain_source=="official" else "synthetic"
    return GridInput(source.elevation_m,fuel,moisture,np.full((64,64),env.vegetation_factor),
        identity(scenario),origin,source.source_sha256,traversable=mask)

class ScenarioSession(Session):
    def __init__(self,scenario:SyntheticScenario,strategy="D",planner_config=None,terrain_source:str="synthetic"):
        self.scenario=scenario
        self.strategy_code=strategy
        grid=prepare_grid(scenario,terrain_source=terrain_source)
        super().__init__(seed=scenario.seed,strategy={"A":"none","B":"nearest","C":"optimized","D":"optimized"}[strategy],
            adaptation=strategy=="D",units=scenario.units,budget=scenario.budget_per_unit,
            ignitions=[(p.row,p.col) for p in scenario.ignitions],loader=ArrayLoader(grid),
            physics={"base_rate_m_s":scenario.environment.spread_rate_m_s},planner_config=planner_config)
        self.engine.weather=Weather(**scenario.weather.model_dump())
        for agent in self.agents:
            for key,value in scenario.agent_settings.model_dump().items():setattr(agent,key,value)
        self.last_weather=asdict(self.engine.weather);self.last_risk=self.predict_risk()
        self.violations=[]
        self.pending_responses=[]
        self.response_delays=[]
        h=hashlib.sha256()
        for a in (self.engine.elevation,self.engine.fuel,self.engine.moisture,self.engine.vegetation,self.engine.traversable,self.engine.state):
            h.update(a.tobytes())
        h.update(json.dumps({"scenario":fingerprint(scenario),"agents":[asdict(a) for a in self.agents]},sort_keys=True).encode())
        self.initial_fingerprint=h.hexdigest()
    def step(self):
        t=self.engine.timestep
        if t>=self.scenario.horizon_steps:raise ValueError("Scenario horizon reached")
        for event in self.scenario.weather_events:
            if event.timestep==t:
                if asdict(self.engine.weather)!=event.weather.model_dump():self.pending_responses.append((t,"weather"))
                self.engine.weather=Weather(**event.weather.model_dump())
        for event in self.scenario.failures:
            if event.timestep==t:
                if not self.agents[event.agent_id].failed:self.pending_responses.append((t,"failure"))
                self.agents[event.agent_id].failed=True
        before=[(a.travel_m,a.consumed,a.cooldown,a.failed) for a in self.agents]
        previous_event_count=len(self.events)
        super().step()
        recent=self.events[previous_event_count:]
        remaining=[]
        for observed,kind in self.pending_responses:
            decisions=[event["timestep"] for event in recent if event["timestep"]>=observed and any(trigger in event["triggers"] for trigger in (("wind_reversal","weather_change") if kind=="weather" else ("agent_failure",)))]
            if decisions:self.response_delays.append(min(decisions)-observed)
            else:remaining.append((observed,kind))
        self.pending_responses=remaining
        self.violations.extend(check_constraints(self,before))
        if self.engine.timestep>=self.scenario.horizon_steps:self.status="completed"

def check_constraints(session,before):
    e=session.engine;errors=[]
    def add(rule,agent=None):errors.append(dict(timestep=e.timestep,rule=rule,agent_id=agent))
    if any(x.shape!=(64,64) or not np.isfinite(x).all() for x in (e.fuel,e.moisture,e.intensity)):add("finite_grid")
    if (e.fuel<0).any():add("fuel_nonnegative")
    targets=[a.target for a in session.agents if a.target is not None and not a.failed and a.resources>0]
    if len(targets)!=len(set(targets)):add("unique_targets")
    for a,old in zip(session.agents,before):
        if not (0<=a.resources<=a.capacity) or a.consumed>a.capacity+1e-9:add("resource_bounds",a.id)
        if a.travel_m-old[0]>a.speed_m_s*600+1e-9:add("movement_limit",a.id)
        if not e.traversable[a.position] or (e.state[a.position]==BURNING and not a.failed):add("safe_traversal",a.id)
        if (old[2]>0 or old[3]) and a.consumed>old[1]:add("cooldown_or_failure",a.id)
    return errors

def run_scenario(scenario,planner_config=None,terrain_source:str="synthetic"):
    results=[]
    for strategy in "ABCD":
        s=None
        try:
            s=ScenarioSession(scenario,strategy,planner_config=planner_config,terrain_source=terrain_source)
            for _ in range(scenario.horizon_steps):s.step()
            metrics=s.metrics()
            metrics["adaptation_response_latency_steps"]=float(np.mean(s.response_delays)) if s.response_delays else None
            metrics["unanswered_scheduled_changes"]=len(s.pending_responses)
            metrics["failed_units"]=sum(a.failed for a in s.agents)
            status="constraint_failure" if s.violations else ("contained" if metrics["contained"] else "uncontained")
            results.append(dict(scenario=scenario.name,scenario_id=identity(scenario),category=scenario.category,
                strategy=strategy,seed=scenario.seed,scenario_origin=scenario.origin,
                initial_fingerprint=s.initial_fingerprint,scenario_fingerprint=fingerprint(scenario),
                constraint_violations=s.violations,constraint_violation_count=len(s.violations),
                run_status=status,error=None,**metrics))
        except Exception as exc:
            prov="observed_core_benchmark" if terrain_source=="official" else "synthetic_development"
            results.append(dict(scenario=scenario.name,scenario_id=identity(scenario),category=scenario.category,
                strategy=strategy,seed=scenario.seed,scenario_origin=scenario.origin,
                initial_fingerprint=s.initial_fingerprint if s else None,scenario_fingerprint=fingerprint(scenario),
                constraint_violations=s.violations if s else [],constraint_violation_count=len(s.violations) if s else 0,
                run_status="execution_failure",error=f"{type(exc).__name__}: {exc}",provenance=prov))
    baseline=results[1]
    for row in results:
        for metric in ("burned_area_ha","containment_time_s","resource_consumption","travel_distance_m"):
            value=row.get(metric);base=baseline.get(metric)
            row[metric+"_difference_vs_B"]=value-base if value is not None and base is not None else None
            row[metric+"_improvement_pct_vs_B"]=100*(base-value)/base if value is not None and base is not None and base!=0 else None
    return results

def benchmark(scenarios,planner_config=None,terrain_source:str="synthetic"):
    rows=[r for scenario in scenarios for r in run_scenario(scenario,planner_config=planner_config,terrain_source=terrain_source)]
    aggregates=[]
    for strategy in "ABCD":
        group=[r for r in rows if r["strategy"]==strategy]
        stats={}
        for key in ("burned_area_ha","containment_time_s","resource_consumption","travel_distance_m","peak_fire_intensity","adaptation_response_latency_steps","execution_time_s"):
            values=[r[key] for r in group if r.get(key) is not None]
            stats[key]={"mean":float(np.mean(values)) if values else None,"std":float(np.std(values,ddof=1)) if len(values)>1 else None,"n":len(values)}
        aggregates.append(dict(strategy=strategy,metrics=stats,failures=sum(r["run_status"] in ("execution_failure","constraint_failure") for r in group),uncontained=sum(r["run_status"]=="uncontained" for r in group)))
    prov="observed_core_benchmark_not_real_world_validation" if terrain_source=="official" else "synthetic_development_not_real_world_validation"
    return dict(provenance=prov,scenarios=[s.model_dump() for s in scenarios],runs=rows,aggregates=aggregates)
