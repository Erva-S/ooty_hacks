import copy,json
import numpy as np
import pytest
from backend.preprocessing.grid_loader import SyntheticFixtureLoader,ArrayLoader
from backend.simulation.inputs import GridInput
from backend.simulation.engine import Engine
from backend.runtime import Session
from backend.evaluation.generated_scenarios import load_scenarios,run_scenario
from backend.evaluation.scenario_schema import SyntheticScenario

def example():
    return dict(name="local",origin="local_authored_synthetic",seed=1,ignitions=[dict(row=32,col=32)],
        horizon_steps=4,units=2,budget_per_unit=2.,weather=dict(temperature_c=30.,relative_humidity_pct=35.,wind_speed_m_s=4.,wind_from_degrees=270.),
        weather_events=[dict(timestep=2,weather=dict(temperature_c=30.,relative_humidity_pct=20.,wind_speed_m_s=9.,wind_from_degrees=90.))],
        failures=[dict(timestep=1,agent_id=0)])

def test_engine_never_loads_files(monkeypatch):
    from pathlib import Path
    grid=SyntheticFixtureLoader().load()
    def forbidden(*a,**k):raise AssertionError("Engine must not read files")
    monkeypatch.setattr(Path,"read_bytes",forbidden)
    engine=Engine(grid=grid)
    engine.forecast();engine.step()
    assert engine.timestep==1

def test_arrays_are_isolated_and_reset_preserves_source():
    grid=SyntheticFixtureLoader().load()
    s=Session(loader=ArrayLoader(grid))
    initial=s.engine.fuel.copy()
    s.engine.fuel[:]=0
    again=Session(**s.initial)
    assert np.array_equal(again.engine.fuel,initial)
    assert grid.fuel_fraction.max()>0
    assert again.snapshot()["input_metadata"]["origin"]=="synthetic"

@pytest.mark.parametrize("value",[np.zeros((63,64)),np.full((64,64),np.nan),np.full((64,64),1.1)])
def test_invalid_grid_rejected(value):
    grid=SyntheticFixtureLoader().load()
    with pytest.raises(ValueError):
        GridInput(grid.elevation_m,value,grid.moisture_fraction,grid.vegetation_factor,"bad","synthetic","a"*64)

def test_observed_source_metadata_is_preserved():
    g=SyntheticFixtureLoader().load()
    # Contract test only: synthetic arrays relabelled to exercise metadata plumbing.
    observed=GridInput(g.elevation_m,g.fuel_fraction,g.moisture_fraction,g.vegetation_factor,"contract-test","observed","a"*64)
    s=Session(loader=ArrayLoader(observed))
    assert s.snapshot()["provenance"]=="simulation_from_observed_inputs"
    assert s.snapshot()["risk"]["input_provenance"]["origin"]=="observed"

def test_estimator_injection_and_output_validation():
    class Scores:
        def predict(self,engine):return dict(kind="test_double",values=np.zeros((64,64)))
    s=Session(estimator=Scores())
    assert s.snapshot()["risk"]["kind"]=="test_double"
    class Invalid:
        def predict(self,engine):return dict(kind="test_double",values=np.full((64,64),np.nan))
    with pytest.raises(ValueError):Session(estimator=Invalid())

def test_scenario_rejects_bad_schedule_and_failure():
    x=example();x["weather_events"][0]["timestep"]=4
    with pytest.raises(ValueError):SyntheticScenario.model_validate(x)
    x=example();x["failures"][0]["agent_id"]=2
    with pytest.raises(ValueError):SyntheticScenario.model_validate(x)
    x=example();x["seed"]="1"
    with pytest.raises(ValueError):SyntheticScenario.model_validate(x)

def test_batch_fail_closed_and_no_input_changes(tmp_path):
    path=tmp_path/"scenarios.json"
    x=example();bad=example();bad["ignitions"][0]["row"]=64
    path.write_text(json.dumps([x,bad]));before=path.read_bytes()
    rows,report=load_scenarios(path)
    assert not rows and not report["valid"] and path.read_bytes()==before

def test_export_wrapper_and_paired_replay(tmp_path):
    path=tmp_path/"rows.jsonl"
    path.write_text(json.dumps(dict(prompt="stress",completion=json.dumps(example())))+"\n")
    rows,report=load_scenarios(path)
    assert report["valid"]
    first=run_scenario(rows[0]);second=run_scenario(rows[0])
    for a,b in zip(first,second):
        a.pop("execution_time_s");b.pop("execution_time_s")
        assert a==b
    assert {r["strategy"] for r in first}==set("ABCD")
    assert all(r["provenance"]=="synthetic_development" for r in first)
