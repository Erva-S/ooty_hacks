"""Tests for modular REST API endpoints, SQLite persistence, CSV upload validation, and strict Blackout causality."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app


def test_platform_rest_endpoints_and_db_persistence(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "test_fireline.db"
    monkeypatch.setenv("FIRELINE_DATABASE_URL", f"sqlite:///{db_file.as_posix()}")

    with TestClient(app) as client:
        assert client.get("/api/health").json()["db_ready"] is True

        scens = client.get("/api/scenarios")
        assert scens.status_code == 200
        ids = {s["scenario_id"] for s in scens.json()["scenarios"]}
        assert {"CAL01", "BLIND01", "BLIND02"}.issubset(ids)
        assert client.get("/api/scenarios/CAL01").status_code == 200
        assert client.get("/api/scenarios/NONEXISTENT").status_code == 404

        ds = client.get("/api/datasets").json()["datasets"]
        assert any(d["id"] == "thermal_packets" for d in ds)

        # Causality protection on packet preview & observations
        prev = client.get("/api/datasets/thermal_packets/preview?scenario_id=BLIND01&cutoff_step=30&limit=30")
        assert prev.status_code == 200
        assert all(r["available_step"] <= 30 for r in prev.json()["rows"])

        obs = client.get("/api/observations?scenario_id=BLIND01&cutoff_step=30&limit=50")
        assert obs.status_code == 200
        obs_body = obs.json()
        assert all(p["available_step"] <= 30 for p in obs_body["thermal_packets"])
        assert len(obs_body["observed_grid"]) == 4096

        # Validation & upload
        assert client.get("/api/datasets/terrain/validation").status_code == 200
        upload = client.post(
            "/api/datasets/upload",
            files={"file": ("sample_weather.csv", b"temp_c,humidity_pct\n30.5,42\n28.1,50\n", "text/csv")},
        )
        assert upload.status_code == 201 and upload.json()["rows"] == 2
        bad_ext = client.post(
            "/api/datasets/upload",
            files={"file": ("bad.exe", b"mz", "application/octet-stream")},
        )
        assert bad_ext.status_code == 422

        # Terrain & checkpoints
        terr = client.get("/api/terrain?source=blackout")
        assert terr.status_code == 200 and len(terr.json()["elevation_m"]) == 4096
        assert client.get("/api/observations/checkpoints").status_code == 200

        # Simulation timeline & state
        tl = client.get("/api/simulation/BLIND01/timeline")
        assert tl.status_code == 200 and len(tl.json()["timeline"]) == 5
        st = client.get("/api/simulation/CAL01/state?step=30")
        assert st.status_code == 200 and st.json()["cal01_truth_burning"] is not None
        st_blind = client.get("/api/simulation/BLIND01/state?step=30")
        assert st_blind.status_code == 200 and st_blind.json()["cal01_truth_burning"] is None

        # Intelligence & explainability
        pred = client.get("/api/intelligence/predictions?scenario_id=BLIND01&cutoff_step=30&horizon_minutes=30&row=31&col=31")
        assert pred.status_code == 200
        pjson = pred.json()
        assert len(pjson["risk_grid"]) == 4096 and pjson["cell_explanation"] is not None
        assert client.get("/api/intelligence/uncertainty?scenario_id=BLIND01&cutoff_step=30").status_code == 200

        # Resources review persistence
        res = client.get("/api/resources?scenario_id=BLIND01&cutoff_step=30")
        assert res.status_code == 200 and len(res.json()["resources"]) == 6
        rev = client.post(
            "/api/resources/review",
            json={"unit_id": "U1", "review_status": "APPROVED", "review_notes": "Verified staging distance"},
        )
        assert rev.status_code == 200 and rev.json()["review_status"] == "APPROVED"
        assert client.get("/api/resources/history?scenario_id=BLIND01").status_code == 200

        # Analytics, models, comparisons, reports, settings
        assert client.get("/api/analytics").status_code == 200
        assert client.get("/api/models").status_code == 200

        comp = client.post(
            "/api/comparisons",
            json={"name": "Steady A vs D", "scenario_id": "steady", "baseline_strategy": "A", "alternative_strategy": "D", "steps": 8, "notes": "Test comparison"},
        )
        assert comp.status_code == 201 and len(comp.json()["metrics"]["baseline_grid"]) == 4096
        comps = client.get("/api/comparisons")
        assert comps.status_code == 200 and len(comps.json()["comparisons"]) >= 1

        rpt = client.post(
            "/api/reports",
            json={"report_type": "blackout_uncertainty", "scenario_id": "BLIND01", "cutoff_step": 30, "notes": "Integration check"},
        )
        assert rpt.status_code == 201
        rid = rpt.json()["id"]
        assert client.get(f"/api/reports/{rid}?format=json").status_code == 200
        csv_resp = client.get(f"/api/reports/{rid}?format=csv")
        assert csv_resp.status_code == 200 and "unit_id,start_cell" in csv_resp.text

        pref = client.put("/api/settings", json={"theme": "light", "playback_speed": 2.0})
        assert pref.status_code == 200 and pref.json()["theme"] == "light"
        assert client.get("/api/settings").json()["theme"] == "light"


def test_audit_phase1_to_phase8_regressions(tmp_path: Path, monkeypatch):
    """Regression suite covering epistemic UNKNOWNs, -999 weather sentinels, steady HTTP 200, stateful units, and CSV safety."""
    from backend.blackout.data import load_blackout_bundle
    from backend.blackout.engine import BlackoutModel

    db_file = tmp_path / "test_regressions.db"
    monkeypatch.setenv("FIRELINE_DATABASE_URL", f"sqlite:///{db_file.as_posix()}")

    # Phase 4: -999 sentinels cleaned from weather_clean
    b = load_blackout_bundle()
    assert b.audit["weather_packets"]["temp_c_sentinel_nulled"] > 0
    assert b.audit["weather_packets"]["humidity_sentinel_nulled"] > 0
    valid_t = b.weather_clean["temp_c"].dropna()
    valid_rh = b.weather_clean["humidity_pct"].dropna()
    assert ((valid_t >= -60.0) & (valid_t <= 65.0)).all()
    assert ((valid_rh >= 0.0) & (valid_rh <= 100.0)).all()

    # Phase 1: Stateful capacity exhaustion / cooldown across BLACKOUT checkpoints
    m = BlackoutModel(b)
    m.fit_cal01_models()
    d18 = {u["unit_id"]: u for u in m.reconstruct_and_forecast("BLIND01", 18)["dispatch_plan"]}
    d54 = {u["unit_id"]: u for u in m.reconstruct_and_forecast("BLIND01", 54)["dispatch_plan"]}
    assert d54["U4"]["remaining_capacity"] < d18["U4"]["remaining_capacity"]

    with TestClient(app) as client:
        # Phase 2: Epistemic UNKNOWN separation (unobserved burnable cells stay unknown, not safe low risk)
        pred_b2 = client.get("/api/intelligence/predictions?scenario_id=BLIND02&cutoff_step=30&horizon_minutes=30").json()
        assert pred_b2["class_counts"]["unknown"] > 500
        unc_b2 = client.get("/api/intelligence/uncertainty?scenario_id=BLIND02&cutoff_step=30").json()
        missing_vals = [u for u, miss in zip(unc_b2["uncertainty_grid"], unc_b2["missing_observation_mask"]) if miss and u > 0]
        assert len(missing_vals) > 500
        assert min(missing_vals) >= 0.65

        # Phase 5: Selecting "steady" works cleanly (200 OK across all global routes; 404 on unknown)
        for url in (
            "/api/observations?scenario_id=steady&cutoff_step=12",
            "/api/resources?scenario_id=steady&cutoff_step=12",
            "/api/resources/history?scenario_id=steady",
            "/api/intelligence/predictions?scenario_id=steady&cutoff_step=6&row=32&col=32",
            "/api/intelligence/uncertainty?scenario_id=steady&cutoff_step=6",
            "/api/simulation/steady/state?step=6",
            "/api/datasets/thermal_packets/preview?scenario_id=steady&cutoff_step=12",
        ):
            r = client.get(url)
            assert r.status_code == 200, (url, r.status_code, r.text)
        assert client.get("/api/observations?scenario_id=DOES_NOT_EXIST").status_code == 404

        # Phase 1: Official core_reference/terrain.csv paired comparison
        cmp_res = client.post(
            "/api/comparisons",
            json={"name": "Official terrain run", "scenario_id": "steady", "baseline_strategy": "A", "alternative_strategy": "D", "steps": 6},
        )
        assert cmp_res.status_code == 201
        assert cmp_res.json()["metrics"]["terrain_source"] == "core_reference/terrain.csv"

        # Phase 8: CSV formula-injection neutralization
        inj = client.post(
            "/api/reports",
            json={"report_type": "scenario_summary", "title": "=cmd|' /C calc'!A0", "scenario_id": "BLIND01", "cutoff_step": 30, "notes": "+SUM(1,1)"},
        )
        assert inj.status_code == 201
        csv_body = client.get(f"/api/reports/{inj.json()['id']}?format=csv").text
        assert "'=cmd" in csv_body
        assert "'+SUM(1,1)" in csv_body

        # Phase 8: Tightened CORS policy blocks arbitrary Vercel apps
        bad_cors = client.options("/api/health", headers={"Origin": "https://evil-app.vercel.app", "Access-Control-Request-Method": "GET"})
        assert bad_cors.headers.get("access-control-allow-origin") is None


def test_blackout_wind_axis_and_bayes_accuracy_floors():
    from pathlib import Path
    from backend.blackout.data import load_blackout_bundle
    from backend.blackout.engine import BlackoutModel, CHECKPOINT_FEATURE_NAMES

    b = load_blackout_bundle()
    m = BlackoutModel(b)
    # 180 deg = from South, blowing North (+dr on North-up r=y_m/100 terrain)
    ep_south = m._edge_probs(wind_ms=10.0, wind_from_deg=180.0)
    assert float(ep_south[(1, 0)].mean()) > float(ep_south[(-1, 0)].mean())
    # 270 deg = from West, blowing East (+dc)
    ep_west = m._edge_probs(wind_ms=10.0, wind_from_deg=270.0)
    assert float(ep_west[(0, 1)].mean()) > float(ep_west[(0, -1)].mean())

    X_cal, _ = m.build_features("CAL01", 30)
    assert X_cal.shape == (4096, len(CHECKPOINT_FEATURE_NAMES))

    cal_eval = json.loads((Path(__file__).resolve().parents[2] / "reports" / "blackout" / "cal01_evaluation.json").read_text(encoding="utf-8"))
    pooled = cal_eval["pooled_loco_cv_metrics"]
    assert pooled["affected_now"]["roc_auc"] >= 0.975
    assert pooled["burning_now"]["roc_auc"] >= 0.88
    assert pooled["burning_now"]["pr_auc"] >= 0.34
    assert pooled["new_affected_3"]["roc_auc"] >= 0.85
    assert pooled["new_affected_6"]["roc_auc"] >= 0.85
    step66 = [s for s in cal_eval["per_checkpoint"] if s["held_out_cutoff_step"] == 66][0]["metrics"]
    assert step66["burning_now"]["roc_auc"] >= 0.80
