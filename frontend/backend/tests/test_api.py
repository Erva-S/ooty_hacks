from pathlib import Path

from fastapi.testclient import TestClient

from app.main import FRONTEND_ASSETS_DIR, app

client = TestClient(app)


def test_health_and_operational_constraints() -> None:
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["gridSize"] == 64
    assert data["cellResolutionM"] == 100
    assert data["intervalMinutes"] == 10
    assert data["offlineCapable"] is True


def test_datasets_include_preprocessing_qa() -> None:
    res = client.get("/api/v1/datasets")
    assert res.status_code == 200
    items = res.json()
    ids = {item["id"] for item in items}
    assert {"DEM-01", "FUEL-01", "WX-01", "SAT-01", "HIST-01"}.issubset(ids)
    dem = next(item for item in items if item["id"] == "DEM-01")
    assert dem["recordsTotal"] == 4096
    assert dem["missingImputed"] >= 1
    assert dem["duplicatesRemoved"] >= 1


def test_gis_grid_and_offline_rasters() -> None:
    res = client.get("/api/v1/gis/grid")
    assert res.status_code == 200
    grid = res.json()
    assert grid["rows"] == 64
    assert grid["cols"] == 64
    assert grid["cellResolutionM"] == 100
    assert len(grid["elevation"]) == 4096
    assert len(grid["slope"]) == 4096
    assert len(grid["moisture"]) == 4096
    assert len(grid["vegetation"]) == 4096
    assert len(grid["fuelLabels"]) == 4096
    assert len(grid["bounds"]) == 4

    for asset_name in ("satellite_ortho.png", "dem_hillshade.png"):
        r = client.get(f"/api/v1/gis/raster/{asset_name}")
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("image/png")
        assert len(r.content) > 10_000
        assert (FRONTEND_ASSETS_DIR / asset_name).exists()


def test_simulation_frames_baseline_vs_optimized() -> None:
    base_res = client.get("/api/v1/simulations/baseline/frames")
    opt_res = client.get("/api/v1/simulations/optimized/frames")
    assert base_res.status_code == 200
    assert opt_res.status_code == 200

    base_frames = base_res.json()
    opt_frames = opt_res.json()
    assert len(base_frames) == 13
    assert len(opt_frames) == 13

    for i, frame in enumerate(opt_frames):
        assert frame["index"] == i
        assert frame["elapsedMinutes"] == i * 10
        assert len(frame["stateGrid"]) == 4096
        assert len(frame["riskGrid"]) == 4096
        assert len(frame["intensityGrid"]) == 4096
        for unit in frame["resources"]:
            assert 0 <= unit["row"] < 64
            assert 0 <= unit["col"] < 64
            assert 0 <= unit["capacityPct"] <= 100
            assert unit["distanceKm"] >= 0

    assert opt_frames[-1]["burnedHectares"] <= base_frames[-1]["burnedHectares"]
    assert opt_frames[-1]["containedCells"] > 0
    assert base_frames[-1]["containedCells"] == 0


def test_cell_inspection_and_bounds_validation() -> None:
    ok = client.get("/api/v1/gis/cell/31/36?scenario=optimized&frame=6")
    assert ok.status_code == 200
    cell = ok.json()
    assert cell["id"] == "31-36"
    assert cell["row"] == 31
    assert cell["col"] == 36
    assert 0 <= cell["risk"] <= 100
    assert cell["state"] in ("UNBURNED", "BURNING", "CONTAINED", "BURNED")

    bad = client.get("/api/v1/gis/cell/64/0")
    assert bad.status_code == 422


def test_prediction_evaluation_and_custom_run() -> None:
    pred = client.get("/api/v1/predictions/latest")
    assert pred.status_code == 200
    pred_data = pred.json()
    assert len(pred_data["riskGrid"]) == 4096
    assert len(pred_data["vulnerableZones"]) == 5

    ev = client.get("/api/v1/evaluations/latest")
    assert ev.status_code == 200
    ev_data = ev.json()
    assert ev_data["areaSavedHa"] >= 0
    assert len(ev_data["timeline"]) == 13
    assert len(ev_data["unitMetrics"]) == 4
    assert ev_data["totalTravelKm"] > 0

    run_res = client.post(
        "/api/v1/simulations/run",
        json={
            "temperatureC": 36.0,
            "humidityPct": 16.0,
            "windKph": 34.0,
            "windDirection": "SW",
            "ignitionRow": 24,
            "ignitionCol": 26,
            "steps": 10,
        },
    )
    assert run_res.status_code == 200
    run_data = run_res.json()
    assert run_data["environment"]["windDirection"] == "SW"
    assert run_data["environment"]["ignitionRow"] == 24
    assert len(run_data["evaluation"]["timeline"]) == 10

    frames_after = client.get("/api/v1/simulations/optimized/frames").json()
    assert len(frames_after) == 10

    # Reset back to default baseline environment for predictable interactive startup
    reset_res = client.post(
        "/api/v1/simulations/run",
        json={
            "temperatureC": 31.4,
            "humidityPct": 24.0,
            "windKph": 18.0,
            "windDirection": "NW",
            "ignitionRow": 31,
            "ignitionCol": 36,
            "steps": 13,
            "dynamicWeather": False,
        },
    )
    assert reset_res.status_code == 200


def test_preprocessing_pipeline_model_validation_and_dynamic_weather() -> None:
    rep = client.get("/api/v1/pipeline/report")
    assert rep.status_code == 200
    data = rep.json()
    prep = data["preprocessing"]
    assert prep["sourcesProcessed"] == 4
    assert prep["totalMissingImputed"] > 0
    assert prep["totalDuplicatesRemoved"] > 0
    assert prep["totalUnitConversions"] > 0
    assert prep["totalOutliersFlagged"] > 0
    assert "topographicWetness" in prep["engineeredFeatures"]

    val = data["modelValidation"]
    assert val["trainSamples"] + val["validationSamples"] == 420
    assert val["rocAuc"] >= 0.70
    assert 0.0 < val["f1Score"] <= 1.0
    assert len(val["featureImportances"]) == 8

    pred = client.get("/api/v1/predictions/latest").json()
    assert pred["validation"]["rocAuc"] == val["rocAuc"]

    # Dynamic weather shift adaptability test
    dyn = client.post(
        "/api/v1/simulations/run",
        json={
            "temperatureC": 31.4,
            "humidityPct": 24.0,
            "windKph": 20.0,
            "windDirection": "NW",
            "ignitionRow": 31,
            "ignitionCol": 36,
            "steps": 13,
            "dynamicWeather": True,
        },
    )
    assert dyn.status_code == 200
    dyn_frames = client.get("/api/v1/simulations/optimized/frames").json()
    assert any("Wind shifted" in ev["message"] for ev in dyn_frames[-1]["events"])

    exp = client.get("/api/v1/evaluations/latest/export")
    assert exp.status_code == 200
    assert "attachment;" in exp.headers.get("content-disposition", "")
    assert "evaluation" in exp.json()

    # Reset back to default baseline environment
    client.post(
        "/api/v1/simulations/run",
        json={
            "temperatureC": 31.4,
            "humidityPct": 24.0,
            "windKph": 18.0,
            "windDirection": "NW",
            "ignitionRow": 31,
            "ignitionCol": 36,
            "steps": 13,
            "dynamicWeather": False,
        },
    )
