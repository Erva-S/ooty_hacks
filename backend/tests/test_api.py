from fastapi.testclient import TestClient
from backend.main import app
def test_lifecycle_websocket_weather_resources():
    with TestClient(app) as c:
        assert c.post("/api/simulation/reset",json={}).status_code==200
        assert c.post("/api/simulation/step",json={}).status_code==409
        response=c.post("/api/simulation/start",json={"seed":1})
        assert response.status_code==200
        rev=response.json()["revision"]
        assert c.post("/api/simulation/step",json={"expected_revision":rev-1}).status_code==409
        with c.websocket_connect("/ws/simulation") as ws:
            initial=ws.receive_json()
            result=c.post("/api/simulation/step",json={"steps":1})
            assert result.status_code==200
            update=ws.receive_json()
            assert update["timestep"]==initial["timestep"]+1
        assert c.post("/api/weather",json={"wind_from_degrees":90}).status_code==200
        assert c.post("/api/resources",json={"agent_id":0,"failed":True}).status_code==200
        assert c.post("/api/weather",json={"relative_humidity_pct":101}).status_code==422
        assert c.post("/api/simulation/pause",json={}).status_code==200
        assert c.post("/api/simulation/step",json={}).status_code==409
        assert c.post("/api/simulation/resume",json={}).status_code==200
        for endpoint in ("grid","risk","agents","metrics","adaptation/events","config"):
            assert c.get("/api/"+endpoint).status_code==200
def test_compare_isolated():
    with TestClient(app) as c:
        before=c.get("/api/grid").json()
        r=c.post("/api/compare",json={"seeds":[1],"horizon_steps":2})
        assert r.status_code==200 and len(r.json()["runs"])==4
        assert c.get("/api/grid").json()==before
