import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from backend.main import app
from backend.data.fixtures.make_stress_catalog import build
from backend.evaluation.generated_scenarios import load_scenarios
from backend.evaluation.scenario_schema import SyntheticScenario
from backend.evaluation.stress import ScenarioSession,run_scenario
from backend.agents.units import pathfind

def row():
    x=build()[0];x["horizon_steps"]=4
    return x

def test_actual_invent_columns_and_rejections(tmp_path):
    x=row();x["origin"]="adaption_invent_synthetic"
    bad=dict(x);bad["measurement_units"]={**x["measurement_units"],"wind_speed":"km/h"}
    path=tmp_path/"export.jsonl"
    path.write_text("\n".join([json.dumps({"enhanced_prompt":"case","enhanced_completion":json.dumps(x)}),
        json.dumps({"enhanced_prompt":"bad","enhanced_completion":json.dumps(bad)}),"invalid json"]))
    accepted,report=load_scenarios(path,allow_partial=True)
    assert len(accepted)==1 and report["accepted_count"]==1 and report["rejected_count"]==2
    assert not load_scenarios(path)[0]

def test_duplicate_configuration_ignores_names_and_seeds(tmp_path):
    x=row();y={**x,"name":"renamed","scenario_id":"another","seed":55}
    path=tmp_path/"rows.json";path.write_text(json.dumps([x,y]))
    accepted,report=load_scenarios(path,allow_partial=True)
    assert len(accepted)==1 and "Duplicate" in report["errors"][0]["error"]

def test_inaccessible_terrain():
    x=next(x for x in build() if x["category"]=="inaccessible_terrain")
    session=ScenarioSession(SyntheticScenario.model_validate(x))
    assert pathfind(session.engine,(30,28),(32,32)) is None
    session.step()
    assert not session.violations

def test_fair_input_hashes_and_metrics():
    results=run_scenario(SyntheticScenario.model_validate(row()))
    assert len({r["initial_fingerprint"] for r in results})==1
    assert all(r["run_status"]!="execution_failure" for r in results)
    assert all(r["constraint_violation_count"]==0 for r in results)
    assert results[1]["burned_area_ha_difference_vs_B"]==0

def test_failure_recorded_not_hidden(monkeypatch):
    def broken(self):raise RuntimeError("controlled test failure")
    monkeypatch.setattr(ScenarioSession,"step",broken)
    results=run_scenario(SyntheticScenario.model_validate(row()))
    assert all(r["run_status"]=="execution_failure" and "controlled" in r["error"] for r in results)

def test_stress_api_lifecycle_and_isolation(tmp_path,monkeypatch):
    import backend.main as bm
    prev_session=bm.session
    path=tmp_path/"catalog.json";path.write_text(json.dumps([row()]))
    monkeypatch.setenv("FIRELINE_SCENARIO_FILE",str(path))
    monkeypatch.setenv("FIRELINE_BENCHMARK_DIR",str(tmp_path/"runs"))
    try:
        with TestClient(app) as client:
            client.post("/api/simulation/reset",json={})
            scenarios=client.get("/api/stress/scenarios").json()["scenarios"]
            sid=scenarios[0]["scenario_id"]
            loaded=client.post(f"/api/stress/scenarios/{sid}/load",json={"strategy":"D"})
            assert loaded.status_code==200
            before=client.get("/api/grid").json()
            result=client.post("/api/stress/benchmarks",json={"scenario_ids":[sid]})
            assert result.status_code==200
            assert before==client.get("/api/grid").json()
            bid=result.json()["local_benchmark_id"]
            assert client.get(f"/api/stress/benchmarks/{bid}").status_code==200
            assert client.post("/api/simulation/step",json={"steps":5}).status_code==409
            finished=client.post("/api/simulation/step",json={"steps":4})
            assert finished.status_code==200 and finished.json()["status"]=="completed"
            reset=client.post("/api/simulation/reset",json={})
            assert reset.json()["timestep"]==0
            assert client.get("/api/stress/scenarios/unknown").status_code==404
    finally:
        bm.session=prev_session

def test_stress_runs_offline(monkeypatch):
    import socket
    def blocked(*a,**k):raise AssertionError("Network forbidden")
    monkeypatch.setattr(socket.socket,"connect",blocked)
    assert all(r["run_status"]!="execution_failure" for r in run_scenario(SyntheticScenario.model_validate(row())))

def test_blocked_agent_start_and_extra_outcomes_rejected():
    x=row();x["environment"]["blocked_cells"]=[{"row":30,"col":28}]
    with pytest.raises(ValueError):SyntheticScenario.model_validate(x)
    x=row();x["expected_burned_area"]=10
    with pytest.raises(ValueError):SyntheticScenario.model_validate(x)

def test_constraint_checker_reports_real_violations():
    from backend.evaluation.stress import check_constraints
    s=ScenarioSession(SyntheticScenario.model_validate(row()))
    before=[(a.travel_m,a.consumed,a.cooldown,a.failed) for a in s.agents]
    s.agents[0].resources=-1
    s.agents[0].travel_m=10000
    rules={e["rule"] for e in check_constraints(s,before)}
    assert {"resource_bounds","movement_limit"}<=rules

def test_scheduled_response_latency_and_disabled_mode():
    x=SyntheticScenario.model_validate(row())
    d=ScenarioSession(x,"D");c=ScenarioSession(x,"C")
    for _ in range(x.horizon_steps):d.step();c.step()
    assert d.response_delays==[0]
    assert c.response_delays==[] and len(c.pending_responses)==1
    assert d.engine.weather==c.engine.weather
