"""Phase 5 edge-case, concurrency, regression, and ingestion-readiness tests."""

from __future__ import annotations

import concurrent.futures
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.preprocessing.audit import read_spec
from backend.preprocessing.ingest import (
    build_split_manifest,
    convert_unit,
    discover_datasets,
    inspect_csv_schema,
    load_grid_from_csv,
    map_records,
)
from backend.runtime import Session
from backend.simulation.engine import BURNING, Engine, Weather
from backend.simulation.inputs import GridInput


def test_zero_units_and_zero_budget():
    for units, budget in ((0, 10.0), (3, 0.0)):
        s = Session(seed=42, strategy="optimized", adaptation=True, units=units, budget=budget, ignitions=((32, 32),))
        for _ in range(5):
            s.step()
        m = s.metrics()
        assert m["resource_consumption"] == 0.0
        assert m["travel_distance_m"] == 0.0
        assert sum(m["region_counts"].values()) == 64 * 64
        assert np.isfinite(s.last_risk).all()


def test_fire_at_grid_boundaries_does_not_wrap():
    s = Session(seed=7, strategy="optimized", ignitions=((0, 0), (63, 63)), units=2, budget=5.0)
    s.engine.weather = Weather(temperature_c=40.0, relative_humidity_pct=10.0, wind_speed_m_s=60.0, wind_from_degrees=270.0)
    for _ in range(6):
        s.step()
        assert (s.engine.fuel >= 0).all()
        assert np.isfinite(s.engine.intensity).all()
        assert np.isfinite(s.last_risk).all()
        assert ((s.last_risk >= 0) & (s.last_risk <= 1)).all()
    assert sum(s.metrics()["region_counts"].values()) == 64 * 64


def test_completely_contained_fire_and_region_counts():
    s = Session(seed=1, strategy="optimized", units=3, budget=10.0, ignitions=((32, 32),))
    s.engine.moisture[:] = 0.99
    s.engine.fuel[:] = 0.05
    s.engine.state[:] = 0
    s.engine.state[32, 32] = BURNING
    s.engine.intensity[32, 32] = 0.05
    s.engine.history[32, 32] = True
    for _ in range(5):
        s.step()
    m = s.metrics()
    assert m["contained"] is True
    assert m["containment_time_s"] is not None
    assert m["active_burning_cells"] == 0
    assert m["region_counts"]["burning"] == 0
    assert sum(m["region_counts"].values()) == 64 * 64


def test_explicit_physics_horizon_respected_for_optimized():
    s = Session(seed=3, strategy="optimized", physics={"horizon": 4})
    assert s.engine.physics.horizon == 4


def test_execute_clears_stale_target_on_irrelevant_cell():
    s = Session(seed=5, strategy="optimized", units=1, ignitions=((32, 32),))
    agent = s.agents[0]
    agent.target = (10, 10)  # unburned, far from fire, near-zero risk
    agent.path = [(30, 29), (29, 29)]
    agent.execute(s.engine)
    assert agent.target is None
    assert agent.path == []
    assert agent.status == "idle"


def test_repeated_resets_concurrent_reads_and_ws_reconnect():
    with TestClient(app) as client:
        revisions = []
        for _ in range(3):
            r = client.post("/api/simulation/reset", json={})
            assert r.status_code == 200
            revisions.append(r.json()["revision"])
            assert r.json()["timestep"] == 0
            assert r.json()["status"] == "idle"
        assert revisions == sorted(revisions) and len(set(revisions)) == 3

        start = client.post("/api/simulation/start", json={"seed": 11, "units": 3, "budget": 10.0})
        assert start.status_code == 200

        # Immediate status update on failure / zero resources
        res = client.post("/api/resources", json={"agent_id": 0, "failed": True})
        assert res.status_code == 200
        a0 = res.json()["agents"][0]
        assert a0["failed"] is True and a0["status"] == "unavailable" and a0["target"] is None and a0["path"] == []

        # Concurrent read requests must all succeed without corrupting state
        def fetch(path: str):
            return client.get(path).status_code

        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            codes = list(pool.map(fetch, ["/health", "/api/grid", "/api/risk", "/api/agents", "/api/metrics", "/api/config"]))
        assert all(c == 200 for c in codes)

        # WebSocket disconnect and reconnect
        with client.websocket_connect("/ws/simulation") as ws1:
            msg1 = ws1.receive_json()
            assert msg1["type"] == "snapshot"
        assert client.post("/api/simulation/step", json={"steps": 1}).status_code == 200
        with client.websocket_connect("/ws/simulation") as ws2:
            msg2 = ws2.receive_json()
            assert msg2["type"] == "snapshot"
            assert msg2["timestep"] == msg1["timestep"] + 1
            assert msg2["revision"] > msg1["revision"]
            assert "region_counts" in msg2["metrics"]


def test_dataset_ingestion_helpers_and_split_manifest():
    fixtures_dir = Path("backend/data/fixtures")
    discovered = discover_datasets(fixtures_dir)
    names = [d["relative_path"] for d in discovered]
    assert "synthetic_grid.csv" in names

    schema = inspect_csv_schema(fixtures_dir / "synthetic_grid.csv", sample_rows=20)
    assert schema["sampled_rows"] == 20
    assert len(schema["sha256"]) == 64 if "sha256" in schema else len(schema["source_sha256"]) == 64
    assert "row" in schema["columns"] and "elevation_m" in schema["columns"]

    assert convert_unit(36.0, "km/h", "m/s") == pytest.approx(10.0)
    assert convert_unit(32.0, "degF", "degC") == pytest.approx(0.0)
    assert convert_unit(273.15, "K", "degC") == pytest.approx(0.0)
    assert convert_unit(50.0, "percent", "fraction") == pytest.approx(0.5)
    with pytest.raises(ValueError):
        convert_unit(1.0, "parsecs", "m")

    mapped = map_records([{"wind_kmh": 18.0, "rh": 40.0}], {"wind_kmh": "wind_speed_m_s", "rh": "humidity"}, {"wind_speed_m_s": ("km/h", "m/s"), "humidity": ("percent", "fraction")})
    assert mapped[0]["wind_speed_m_s"] == pytest.approx(5.0)
    assert mapped[0]["humidity"] == pytest.approx(0.4)

    rows = [{"g": f"site_{i // 2}", "t": i} for i in range(10)]
    manifest = build_split_manifest(rows, source_sha256="a" * 64, origin="synthetic", group_key="g")
    assert sum(manifest["counts"].values()) == 10
    assert all(manifest["counts"][k] > 0 for k in ("train", "validation", "test"))

    tmanifest = build_split_manifest(rows, source_sha256="a" * 64, origin="synthetic", time_key="t")
    assert max(tmanifest["indices"]["train"]) < min(tmanifest["indices"]["validation"]) < min(tmanifest["indices"]["test"])

    spec = read_spec(fixtures_dir / "synthetic_grid.spec.json")
    grid = load_grid_from_csv(fixtures_dir / "synthetic_grid.csv", spec, allow_synthetic=True)
    assert isinstance(grid, GridInput)
    assert grid.elevation_m.shape == (64, 64)
    assert grid.origin == "synthetic"
