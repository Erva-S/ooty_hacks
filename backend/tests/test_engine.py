import copy
import numpy as np
import pytest
from backend.simulation.engine import Engine,BURNING,BURNED,SUPPRESSED
from backend.agents.units import Agent,pathfind
from backend.runtime import Session
from backend.preprocessing.grid_loader import SyntheticFixtureLoader
from backend.models.predict import features,PhysicsEstimator
from backend.models.train import train

def uniform(seed=1,ignitions=((32,32),)):
    e=Engine(seed,ignitions,grid=SyntheticFixtureLoader().load());e.elevation[:]=0;e.fuel[:]=1;e.moisture[:]=0;e.intensity[e.state==BURNING]=1
    e.weather.wind_speed_m_s=0;e.weather.relative_humidity_pct=0
    return e

def test_synchronous_and_boundaries():
    e=uniform(ignitions=((0,0),));e.physics.base_rate_m_s=100
    e.step()
    assert e.state[1,1]==BURNING
    assert e.state[2,2]!=BURNING and e.state[-1,-1]!=BURNING
    assert e.state.shape==(64,64)
def test_replay_forecast_isolation():
    a=uniform();b=copy.deepcopy(a)
    before=copy.deepcopy(a)
    assert a.forecast().shape==(64,64)
    assert a.timestep==0 and np.array_equal(a.fuel,before.fuel)
    for _ in range(8):a.step();b.step()
    assert np.array_equal(a.state,b.state)
def test_wind_moisture_fuel_and_diagonal():
    e=uniform();e.weather.wind_speed_m_s=10;e.weather.wind_from_degrees=270
    p=e.risk();assert p[32,33]>p[32,31]
    e.weather.wind_speed_m_s=0
    p=e.risk();assert p[32,33]>p[33,33]
    e.moisture[:]=1;assert e.risk().sum()==0
    e.moisture[:]=0;e.fuel[:]=0;assert e.risk().sum()==0
def test_exhaustion_suppression():
    e=uniform();e.physics.fuel_consumption_per_s=1;e.step()
    assert e.state[32,32]==BURNED and e.fuel.min()>=0
    e=uniform();e.suppress((32,32),1)
    assert e.state[32,32]==SUPPRESSED and e.intensity[32,32]==0
def test_pathfinding_movement_resources_cooldown_failure():
    e=uniform()
    a=Agent(0,(32,29),speed_m_s=.2,resources=1,capacity=1)
    a.target=(32,32)
    a.execute(e)
    assert a.travel_m<=120 and a.position!=(32,32)
    a.execute(e);assert a.resources==0 and a.consumed==1
    a.execute(e);assert a.status=="unavailable"
    b=Agent(1,(32,31));b.target=(32,32);b.execute(e)
    spent=b.consumed;b.execute(e);assert b.status=="cooldown" and b.consumed==spent
    b.failed=True;b.execute(e);assert b.status=="unavailable"
    e.state[10,:]=BURNING
    assert pathfind(e,(0,0),(20,0)) is None
def test_modes_same_environment_and_events():
    c=Session(strategy="optimized",adaptation=False)
    d=Session(strategy="optimized",adaptation=True)
    for s in (c,d):s.step();s.engine.weather.wind_from_degrees=90;s.step()
    assert c.engine.weather==d.engine.weather
    assert not c.events and any(x["trigger"]=="wind_reversal" for x in d.events)
def test_no_duplicate_assignments():
    s=Session();s.allocate(s.last_risk)
    targets=[a.target for a in s.agents if a.target is not None]
    assert len(targets)==len(set(targets))
def test_interfaces():
    e=uniform();assert features(e).shape==(4096,10)
    assert PhysicsEstimator().predict(e)["kind"]=="physics_informed_score"
    with pytest.raises(ValueError):train()

def test_temperature_humidity_slope_vegetation():
    e=uniform();base=e.risk()[32,33]
    e.weather.temperature_c=45;assert e.risk()[32,33]>base
    e.weather.relative_humidity_pct=100;assert e.risk().sum()==0
    e.weather.relative_humidity_pct=0;e.weather.temperature_c=30
    e.elevation[32,33]=30;assert e.risk()[32,33]>base
    e.vegetation[:]=0;assert e.risk().sum()==0

def test_adaptation_failure_and_depletion():
    s=Session();s.step()
    s.agents[0].failed=True;s.agents[1].resources=0
    s.step()
    triggers=s.events[-1]["triggers"]
    assert "agent_failure" in triggers and "resource_depletion" in triggers
    assert s.agents[0].target is None and s.agents[1].target is None

def test_offline_execution(monkeypatch):
    import socket
    def forbidden(*args,**kwargs):raise AssertionError("Unexpected network access")
    monkeypatch.setattr(socket.socket,"connect",forbidden)
    s=Session()
    for _ in range(4):s.step()
    assert s.engine.timestep==4

def test_fair_benchmarks():
    from backend.evaluation.benchmark import compare
    results=compare([2],["wind_reversal"],4)["runs"]
    assert all(r["initial"]==results[0]["initial"] for r in results)
    assert len({r["strategy"] for r in results})==4
    assert all(r["resource_consumption"]<=30 for r in results)

def test_multiple_ignitions_and_nonburnable():
    e=uniform(ignitions=((5,5),(50,50)))
    assert e.history.sum()==2
    e.state[5,6]=4;e.fuel[5,6]=0
    e.physics.base_rate_m_s=100;e.step()
    assert e.state[5,6]==4

def test_lineage_and_scenario_validation():
    from backend.preprocessing.lineage import Lineage,validate_export
    from backend.evaluation.scenario_schema import SyntheticScenario
    from pydantic import ValidationError
    record=Lineage(source_id="one",source_sha256="a"*64,origin="observed",partition="validation",transformation="none")
    with pytest.raises(ValueError):validate_export([record])
    with pytest.raises(ValidationError):
        SyntheticScenario(name="invalid",seed=1,ignitions=[{"row":64,"col":0}],horizon_steps=20,units=2,budget_per_unit=4,weather={})

def test_suppression_on_irrelevant_target_costs_nothing():
    e=uniform();a=Agent(0,(0,0));a.target=(0,1)
    a.execute(e)
    assert a.consumed==0 and a.resources==10

def test_unsafe_route_replans_without_entering_fire():
    e=uniform();a=Agent(0,(32,28));a.target=(32,32);a.path=[(32,29)]
    e.state[32,29]=BURNING
    a.execute(e)
    assert a.position!=(32,29) and all(e.state[tuple(p)]!=BURNING for p in a.path)
