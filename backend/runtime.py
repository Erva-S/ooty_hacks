"""Simulation service independent of transport."""
from dataclasses import asdict
from time import perf_counter
import numpy as np
from backend.simulation.engine import Physics,Engine,BURNING,BURNED,UNBURNED,SUPPRESSED,NONBURNABLE
from backend.agents.units import Agent
from backend.agents.planner import PlannerConfig,default_config,allocate as optimized_allocate
from backend.preprocessing.grid_loader import (
    ArrayLoader,
    OfficialTerrainLoader,
    SyntheticFixtureLoader,
    load_official_resources,
    load_official_weather_baseline,
)
from backend.models.predict import PhysicsEstimator

class Session:
    def __init__(self,seed=2026,strategy="optimized",adaptation=True,units=3,budget=10.,ignitions=((32,32),),physics=None,loader=None,estimator=None,planner_config=None,official_weather=False,official_resources=False):
        self.planner_config=PlannerConfig(**planner_config) if planner_config else default_config()
        self.decisions=[]
        if loader is None:
            try:
                off = OfficialTerrainLoader()
                if (off.root / "core_reference" / "terrain.csv").exists():
                    loader = off
            except Exception:
                loader = None
        grid=(loader or SyntheticFixtureLoader()).load()
        self.estimator=estimator or PhysicsEstimator()
        self.initial=dict(seed=seed,strategy=strategy,adaptation=adaptation,units=units,budget=budget,ignitions=ignitions,physics=physics,loader=ArrayLoader(grid),estimator=self.estimator,planner_config=asdict(self.planner_config),official_weather=official_weather,official_resources=official_resources)
        self.engine=Engine(seed,ignitions,Physics(**physics) if physics else None,grid=grid)
        if official_weather:
            wb=load_official_weather_baseline()
            self.engine.weather.temperature_c=wb["temperature_c"]
            self.engine.weather.relative_humidity_pct=wb["relative_humidity_pct"]
            self.engine.weather.wind_speed_m_s=wb["wind_speed_m_s"]
            self.engine.weather.wind_from_degrees=wb["wind_from_degrees"]
        if strategy=="optimized" and (physics is None or "horizon" not in physics):self.engine.physics.horizon=self.planner_config.horizon
        if official_resources:
            res_specs=load_official_resources()
            self.agents=[
                Agent(
                    i,
                    (int(u["start_row"]),int(u["start_col"])),
                    speed_m_s=u["speed_m_s"],
                    capacity=float(u["capacity_cells"]),
                    resources=float(u["capacity_cells"]),
                    cooldown_steps=int(u["cooldown_steps"]),
                )
                for i,u in enumerate(res_specs)
            ]
        else:
            self.agents=[Agent(i,(30,28+i),capacity=budget,resources=budget) for i in range(units)]
        self.strategy=strategy; self.adaptation=adaptation
        self.status="idle"; self.revision=0; self.events=[]
        self.last_weather=asdict(self.engine.weather)
        self.containment=None; self.elapsed=0.; self.reassignments=0
        self.last_risk=self.predict_risk()
        self.prediction_errors=[]
        self.hysteresis=.2
        self.previous_operational=[(a.failed,a.resources) for a in self.agents]
        self.previous_front=(self.engine.state==BURNING).copy()
        self.previous_moisture=float(self.engine.moisture.mean())
    def predict_risk(self):
        result=self.estimator.predict(self.engine)
        values=np.asarray(result["values"],dtype=float)
        if values.shape!=(64,64) or not np.isfinite(values).all() or ((values<0)|(values>1)).any():
            raise ValueError("Estimator returned invalid 64x64 risk scores")
        self.risk_metadata={k:v for k,v in result.items() if k!="values"}
        return values.copy()
    def allocate(self,risk):
        if self.strategy=="optimized":return optimized_allocate(self,risk)
        e=self.engine
        targets=[tuple(map(int,x)) for x in np.argwhere(e.state==BURNING)]
        # Bounded candidate set, deterministic constrained nearest-target baseline.
        targets=sorted(set(targets),key=lambda p:float(risk[p]+e.intensity[p]),reverse=True)[:24]
        used=set(); old={a.id:a.target for a in self.agents}
        for a in self.agents:
            if a.failed or a.resources<=0: a.target=None; a.path=[]; a.status="unavailable"; continue
            choices=[]
            for t in targets:
                if t in used: continue
                route=a.approach(e,t)
                if route is None: continue
                distance=route[0]
                choices.append((-distance,t))
            a.target=max(choices,key=lambda x:x[0])[1] if choices else None
            if a.target: used.add(a.target); a.status="assigned"
            else: a.path=[]; a.status="cooldown" if a.cooldown>0 else "idle"
            if old[a.id] is not None and old[a.id]!=a.target:self.reassignments+=1
        self.decisions=[dict(agent_id=a.id,target=a.target,previous_target=old[a.id],reason="Nearest feasible approach under unchanged baseline allocation",resources=a.resources) for a in self.agents]
        return old,{a.id:a.target for a in self.agents}
    def step(self):
        started=perf_counter(); e=self.engine
        observed_front=(e.state==BURNING).copy()
        previous=self.last_weather; current=asdict(e.weather)
        risk=self.predict_risk(); old={a.id:a.target for a in self.agents}
        changed=current!=previous
        triggers=[]
        if changed:
            delta=abs(current["wind_from_degrees"]-previous["wind_from_degrees"])%360
            triggers.append("wind_reversal" if min(delta,360-delta)>=150 else "weather_change")
        operational=[(a.failed,a.resources) for a in self.agents]
        if any(now[0] and not old[0] for now,old in zip(operational,self.previous_operational)):triggers.append("agent_failure")
        if any(now[1]<=0<old[1] for now,old in zip(operational,self.previous_operational)):triggers.append("resource_depletion")
        if any(any(e.state[tuple(p)]==BURNING for p in a.path) for a in self.agents):triggers.append("unsafe_route")
        if not np.array_equal(e.state==BURNING,self.previous_front):triggers.append("fire_front_change")
        if float(e.moisture.mean())!=self.previous_moisture:triggers.append("fuel_moisture_change")
        if self.strategy!="none":
            if self.strategy=="nearest" or e.timestep==0 or self.adaptation:
                old,new=self.allocate(risk)
            else:new=old
            for a in self.agents:a.execute(e)
        else:new=old
        before=e.state==BURNING
        predicted=e.step()
        outcome=(e.state==BURNING) & ~before
        self.prediction_errors.append(float(np.mean((predicted-outcome)**2)))
        if self.adaptation and (triggers or old!=new):
            self.events.append(dict(event_id=len(self.events)+1,timestep=e.timestep-1,trigger=triggers[0] if triggers else "new_priority",triggers=triggers or ["new_priority"],
                previous_operational_state=self.previous_operational,updated_operational_state=operational,
                previous_environment=previous,updated_environment=current,previous_assignments=old,new_assignments=new,
                affected_predictions="physics forecast",rationale=f"Receding horizon with {self.hysteresis:.0%} incumbent preference",
                measured_outcome=int(outcome.sum()),outcome_provenance="simulated_outcome",input_provenance=e.input_metadata,response_latency_steps=0))
        self.previous_operational=operational
        self.previous_front=observed_front
        self.previous_moisture=float(e.moisture.mean())
        self.last_weather=current; self.last_risk=self.predict_risk()
        if np.any(e.state==BURNING):self.containment=None
        elif self.containment is None:self.containment=e.timestep*600
        for agent in self.agents:
            if e.state[agent.position]==BURNING:
                agent.failed=True;agent.status="unavailable";agent.target=None;agent.path=[]
        self.elapsed+=perf_counter()-started; self.revision+=1
    def metrics(self):
        area=int(self.engine.history.sum())
        spent=sum(a.consumed for a in self.agents)
        st=self.engine.state
        return dict(burned_area_ha=area,burned_area_km2=area*.01,containment_time_s=self.containment,
            contained=self.containment is not None,active_burning_cells=int((st==BURNING).sum()),
            region_counts=dict(unburned=int((st==UNBURNED).sum()),burning=int((st==BURNING).sum()),
                burned=int((st==BURNED).sum()),suppressed=int((st==SUPPRESSED).sum()),
                nonburnable=int((st==NONBURNABLE).sum())),
            peak_fire_intensity=self.engine.peak,resource_consumption=spent,travel_distance_m=sum(a.travel_m for a in self.agents),
            reassignments=self.reassignments,
            adaptation_response_latency_steps=0 if self.events else None,execution_time_s=self.elapsed,
            simulated_prediction_brier=float(np.mean(self.prediction_errors)) if self.prediction_errors else None,
            provenance="synthetic_development" if self.engine.input_metadata["origin"]=="synthetic" else "simulation_from_observed_inputs")
    def snapshot(self):
        e=self.engine
        return dict(revision=self.revision,timestep=e.timestep,simulation_time_s=e.timestep*600,status=self.status,
            provenance="synthetic_development" if self.engine.input_metadata["origin"]=="synthetic" else "simulation_from_observed_inputs",input_metadata=e.input_metadata,grid=dict(states=e.state.tolist(),intensity=e.intensity.tolist(),fuel=e.fuel.tolist(),
            elevation_m=e.elevation.tolist(),moisture=e.moisture.tolist(),suppression=e.suppression.tolist(),traversable=e.traversable.tolist()),
            risk=dict(**self.risk_metadata,values=self.last_risk.tolist()),weather=asdict(e.weather),
            agents=[asdict(a) for a in self.agents],metrics=self.metrics())
