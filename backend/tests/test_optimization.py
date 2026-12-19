import importlib.util,itertools
from pathlib import Path
import numpy as np
from fastapi.testclient import TestClient
from backend.main import app
from backend.agents.planner import assign,routes_to_targets
from backend.agents.units import pathfind
from backend.preprocessing.grid_loader import SyntheticFixtureLoader
from backend.simulation.engine import Engine

def test_assignment_matches_exhaustive_oracle():
    scores=np.array([[5.,4.,-np.inf],[5.,1.,2.]])
    got=assign(scores)
    actual=sum(scores[a,t] for a,t in got.items())
    expected=max(scores[0,x]+scores[1,y] for x,y in itertools.permutations(range(3),2))
    assert actual==expected
    assert assign(np.full((2,3),-np.inf))=={}

def test_shortest_path_tree_matches_astar_cost():
    e=Engine(grid=SyntheticFixtureLoader().load())
    start=(30,28);target=(32,32)
    result=routes_to_targets(e,start,[target])[target]
    possible=[]
    for dr,dc in ((1,0),(-1,0),(0,1),(0,-1)):
        path=pathfind(e,start,(target[0]+dr,target[1]+dc))
        if path is not None:
            nodes=[start]+path
            possible.append(sum(100+abs(e.elevation[b]-e.elevation[a]) for a,b in zip(nodes,nodes[1:])))
    assert result[0]==min(possible)

def test_physics_matches_archived_preoptimization_engine():
    path=Path("artifacts/evaluation/before/source/engine.py")
    spec=importlib.util.spec_from_file_location("physics_reference",path)
    reference=importlib.util.module_from_spec(spec)
    import sys
    sys.modules[spec.name]=reference;spec.loader.exec_module(reference)
    grid=SyntheticFixtureLoader().load()
    old=reference.Engine(seed=812,grid=grid);new=Engine(seed=812,grid=grid)
    old.weather.wind_speed_m_s=new.weather.wind_speed_m_s=17
    for _ in range(10):
        assert np.array_equal(old.forecast(),new.forecast())
        old.step();new.step()
        for key in ("state","fuel","intensity","history","suppression"):
            assert np.array_equal(getattr(old,key),getattr(new,key))

def test_numerical_explanation_endpoints():
    with TestClient(app) as client:
        client.post("/api/simulation/reset",json={})
        client.post("/api/simulation/start",json={})
        r=client.get("/api/explanations/risk/32/33")
        assert r.status_code==200 and r.json()["kind"]=="physics_informed_score"
        client.post("/api/simulation/step",json={})
        d=client.get("/api/explanations/decisions").json()
        assert d["assignments"]
        for decision in d["assignments"]:
            if decision["target"] is not None:assert "utility" in decision and "terrain_travel_cost_m" in decision
        assert client.get("/api/explanations/risk/64/0").status_code==422
