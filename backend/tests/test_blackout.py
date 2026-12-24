"""Comprehensive tests for Bonus Mission: THE BLACKOUT."""

import numpy as np
from fastapi.testclient import TestClient

from backend.blackout.data import load_blackout_bundle
from backend.blackout.engine import BlackoutModel
from backend.main import app


def test_blackout_data_cleaning_and_audit():
    b = load_blackout_bundle()
    assert b.elevation_m.shape == (64, 64)
    assert np.isfinite(b.elevation_m).all()
    assert ((b.fuel >= 0.0) & (b.fuel <= 1.0)).all()
    assert ((b.moisture >= 0.0) & (b.moisture <= 1.0)).all()
    assert b.audit["terrain"]["duplicates_removed"] == 90
    assert b.audit["terrain"]["elevation_ft_converted_to_m"] == 180
    assert b.audit["terrain"]["fuel_sentinel_imputed"] >= 60
    assert b.audit["thermal_packets"]["duplicates_removed"] == 1354
    assert b.audit["thermal_packets"]["out_of_range_artifacts_dropped"] > 0
    assert b.audit["weather_packets"]["invalid_wind_direction_dropped"] == 186
    assert len(b.resources) == 6


def test_blackout_strict_causality_and_invariants():
    b = load_blackout_bundle()
    m = BlackoutModel(b)
    m.fit_cal01_models()
    out1 = m.reconstruct_and_forecast("BLIND01", 30)

    # Invariants
    pb, pa, p3, p6 = out1["p_burning_now"], out1["p_affected_now"], out1["p_new_30m"], out1["p_new_60m"]
    for arr in (pb, pa, p3, p6):
        assert arr.shape == (64, 64) and np.isfinite(arr).all()
        assert ((arr >= 0.0) & (arr <= 1.0)).all()
    assert (pa >= pb - 1e-9).all()
    assert (p6 >= p3 - 1e-9).all()
    # Non-burnable cells must have 0 probability
    assert (pb[~b.burnable] == 0.0).all()
    assert (p3[~b.burnable] == 0.0).all()
    # Dispatch assigns unique targets across U1..U6
    assigned = [d["target_cell"] for d in out1["dispatch_plan"] if d["target_cell"] is not None]
    assert len(assigned) == len(set(assigned))

    # Mutate all future packets (available_step > 30) -> output MUST be bit-for-bit identical
    b.thermal_clean.loc[(b.thermal_clean["scenario_id"] == "BLIND01") & (b.thermal_clean["available_step"] > 30), "value"] = 0.999
    b.weather_clean.loc[(b.weather_clean["scenario_id"] == "BLIND01") & (b.weather_clean["available_step"] > 30), "wind_ms"] = 55.0
    out2 = m.reconstruct_and_forecast("BLIND01", 30)
    assert np.array_equal(out1["p_burning_now"], out2["p_burning_now"])
    assert np.array_equal(out1["p_affected_now"], out2["p_affected_now"])
    assert np.array_equal(out1["p_new_30m"], out2["p_new_30m"])
    assert np.array_equal(out1["p_new_60m"], out2["p_new_60m"])


def test_loco_source_reliability_excludes_held_out_checkpoint_labels():
    b = load_blackout_bundle()
    model = BlackoutModel(b)
    train_steps = [18, 30, 42, 54]
    before = model._calibrate_source_reliability(allowed_cutoff_steps=train_steps)
    held_out = (b.cal_truth["scenario_id"] == "CAL01") & (b.cal_truth["cutoff_step"] == 66)
    b.cal_truth.loc[held_out, "burning_now"] = 1 - b.cal_truth.loc[held_out, "burning_now"]
    after = model._calibrate_source_reliability(allowed_cutoff_steps=train_steps)
    assert before == after


def test_blackout_api_endpoints():
    with TestClient(app) as c:
        for path in ("/api/blackout/status", "/api/blackout/audit", "/api/blackout/calibration", "/api/blackout/scenarios"):
            r = c.get(path)
            assert r.status_code == 200, (path, r.status_code, r.text)
        cp = c.get("/api/blackout/checkpoint/BLIND01/30")
        assert cp.status_code == 200
        body = cp.json()
        assert len(body["p_burning_now"]) == 64 and len(body["p_new_60m"][0]) == 64
        assert len(body["dispatch_plan"]) == 6
        disp = c.get("/api/blackout/dispatch/BLIND02/42")
        assert disp.status_code == 200 and len(disp.json()["dispatch_plan"]) == 6
        cell = c.get("/api/blackout/cell/BLIND01/30/32/32")
        assert cell.status_code == 200 and cell.json()["cell_id"] == "C2080"
        assert c.get("/api/blackout/cell/BLIND01/30/64/0").status_code == 422
        exp = c.get("/api/blackout/export/BLIND01/30")
        assert exp.status_code == 200 and "attachment" in exp.headers.get("content-disposition", "")
        assert exp.json()["scenario_id"] == "BLIND01" and exp.json()["cutoff_step"] == 30
        assert c.get("/api/health").status_code == 200
        assert c.get("/api/blackout/checkpoint/BLIND01/99").status_code == 404


def test_blackout_resource_constraints_full_replay():
    b = load_blackout_bundle()
    model = BlackoutModel(b)
    official_caps = {u["unit_id"]: int(u["capacity_cells"]) for u in b.resources}
    assert set(official_caps) == {"U1", "U2", "U3", "U4", "U5", "U6"}
    speed_by_id = {u["unit_id"]: float(u["speed_m_per_min"]) for u in b.resources}

    for sid in ("BLIND01", "BLIND02"):
        prev_rem = dict(official_caps)
        for idx, cp in enumerate([18, 30, 42, 54, 66]):
            res = model.reconstruct_and_forecast(sid, cp)
            plan = res["dispatch_plan"]
            assert [p["unit_id"] for p in plan] == ["U1", "U2", "U3", "U4", "U5", "U6"]
            assigned_targets = []
            interval_min = 120 if idx == 4 else ([18, 30, 42, 54, 66][idx + 1] - cp) * 10
            for p in plan:
                uid = p["unit_id"]
                assert 0 <= p["remaining_capacity"] <= official_caps[uid]
                assert p["remaining_capacity"] <= prev_rem[uid]
                prev_rem[uid] = p["remaining_capacity"]
                assert p["spent_cells"] <= p["remaining_capacity"]
                assert p["step_travel_m"] <= speed_by_id[uid] * interval_min + 1e-6
                if p["status"] in ("COOLDOWN", "DEPLETED", "STANDBY"):
                    assert p["target_cell"] is None and p["spent_cells"] == 0
                if p["status"] == "COOLDOWN":
                    assert p["cooldown_remaining_min"] > 0
                if p["status"] == "DEPLETED":
                    assert p["remaining_capacity"] == 0
                if p["target_cell"] is not None:
                    r, c_idx = divmod(int(p["target_cell"][1:]), 64)
                    assert bool(b.burnable[r, c_idx])
                    assigned_targets.append(p["target_cell"])
            assert len(assigned_targets) == len(set(assigned_targets))
