"""Integration tests for the /api/v1 frontend compatibility router."""

from fastapi.testclient import TestClient

from backend.main import app


def test_v1_endpoints_and_state_mapping():
    with TestClient(app) as client:
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        h = health.json()
        assert h["gridSize"] == 64 and h["cellResolutionM"] == 100 and h["intervalMinutes"] == 10

        grid = client.get("/api/v1/gis/grid")
        assert grid.status_code == 200
        g = grid.json()
        assert len(g["elevation"]) == 4096 and len(g["fuelLabels"]) == 4096

        ds = client.get("/api/v1/datasets").json()
        assert len(ds) >= 3
        assert any("core_reference/terrain.csv" in d["source"] for d in ds)
        assert any("UCI #547" in d["name"] for d in ds)

        # In-distribution weather should return valid simulation & evaluation
        run = client.post(
            "/api/v1/simulations/run",
            json={
                "temperatureC": 32,
                "humidityPct": 50,
                "windKph": 15,
                "windDirection": "SW",
                "ignitionRow": 32,
                "ignitionCol": 32,
                "steps": 10,
            },
        )
        assert run.status_code == 200
        body = run.json()
        assert len(body["prediction"]["riskGrid"]) == 4096
        assert len(body["evaluation"]["timeline"]) == 11
        assert len(body["baselineFrames"]) == 11
        assert len(body["optimizedFrames"]) == 11
        assert len(body["evaluation"]["baselineFinalStateGrid"]) == 4096
        assert len(body["evaluation"]["optimizedFinalStateGrid"]) == 4096

        # Cell query matches grid geometry and returns valid label
        cell = client.get("/api/v1/gis/cell/32/32?scenario=optimized&frame=0")
        assert cell.status_code == 200
        assert cell.json()["state"] in ("UNBURNED", "BURNING", "CONTAINED", "BURNED")

        # Out-of-bounds cell rejected
        assert client.get("/api/v1/gis/cell/64/0").status_code == 422

        # Resources match official core_reference/resources.csv (6 units: U1..U6)
        res = client.get("/api/v1/resources?scenario=optimized&frame=0")
        assert res.status_code == 200 and len(res.json()) == 6
        assert {u["id"] for u in res.json()} == {"U1", "U2", "U3", "U4", "U5", "U6"}

        # CORS allows 127.0.0.1:5173 and localhost:5180
        cors = client.options(
            "/api/v1/health",
            headers={"Origin": "http://127.0.0.1:5173", "Access-Control-Request-Method": "GET"},
        )
        assert cors.headers.get("access-control-allow-origin") == "http://127.0.0.1:5173"

        cors5180 = client.options(
            "/api/v1/health",
            headers={"Origin": "http://localhost:5180", "Access-Control-Request-Method": "GET"},
        )
        assert cors5180.headers.get("access-control-allow-origin") == "http://localhost:5180"

        # Pipeline report, ML validation, dynamic weather shift, and export endpoints
        rep = client.get("/api/v1/pipeline/report")
        assert rep.status_code == 200
        rep_json = rep.json()
        assert rep_json["modelValidation"]["rocAuc"] > 0.8
        assert len(rep_json["modelValidation"]["featureImportances"]) >= 4

        dyn = client.post(
            "/api/v1/simulations/run",
            json={
                "temperatureC": 32,
                "humidityPct": 35,
                "windKph": 20,
                "windDirection": "NW",
                "ignitionRow": 31,
                "ignitionCol": 36,
                "steps": 12,
                "dynamicWeather": True,
            },
        )
        assert dyn.status_code == 200
        assert dyn.json()["environment"]["dynamicWeather"] is True

        exp = client.get("/api/v1/evaluations/latest/export")
        assert exp.status_code == 200
        assert "attachment;" in exp.headers.get("content-disposition", "")
        assert "evaluation" in exp.json()

        cfg = client.get("/api/config").json()
        assert cfg["provenance"]["origin"] == "observed"
        assert cfg["provenance"]["source_id"] == "core_reference/terrain.csv"
        h_main = client.get("/api/health").json()
        assert h_main["data"] == "observed"
        assert min(g["elevation"]) > 1400 and max(g["elevation"]) > 2300
