"""Tests for modular REST API endpoints, SQLite persistence, CSV upload validation, and strict Blackout causality."""

from __future__ import annotations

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
