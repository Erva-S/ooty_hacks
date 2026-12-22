"""Live HTTP acceptance test covering Original (/api/*), Frontend (/api/v1/*),
and Bonus Mission (/api/blackout/*) endpoints against a real Uvicorn process.

Usage (from repository root):
    python -m backend.evaluation.acceptance_smoke
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE = "http://127.0.0.1:8766"
OUT = Path("reports/api/acceptance_results.json")


def _req(method: str, path: str, body: dict | None = None) -> tuple[int, dict | list | None]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = Request(BASE + path, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=30) as resp:
            return resp.status, json.load(resp)
    except HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode("utf-8"))
        except Exception:
            payload = None
        return exc.code, payload


def main() -> int:
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", "8766"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    checks: list[dict] = []

    def check(name: str, method: str, path: str, expect: int, body: dict | None = None):
        t0 = time.perf_counter()
        code, payload = _req(method, path, body)
        ms = round((time.perf_counter() - t0) * 1000.0, 2)
        ok = code == expect
        checks.append({"name": name, "method": method, "path": path, "expected": expect, "status": code, "latency_ms": ms, "passed": ok})
        return payload

    try:
        for _ in range(100):
            if proc.poll() is not None:
                raise RuntimeError("Uvicorn exited unexpectedly")
            try:
                code, _ = _req("GET", "/health")
                if code == 200:
                    break
            except URLError:
                time.sleep(0.1)
        else:
            raise RuntimeError("Backend startup timed out")

        # Core original endpoints & lifecycle
        check("health", "GET", "/health", 200)
        check("config", "GET", "/api/config", 200)
        check("ml_status", "GET", "/api/ml/status", 200)
        check("reset_idle", "POST", "/api/simulation/reset", 200, {})
        check("step_while_idle_409", "POST", "/api/simulation/step", 409, {"steps": 1})
        st = check("start", "POST", "/api/simulation/start", 200, {"seed": 2026})
        rev = st["revision"] if isinstance(st, dict) else 0
        check("step_stale_rev_409", "POST", "/api/simulation/step", 409, {"steps": 1, "expected_revision": rev - 1})
        check("step_valid", "POST", "/api/simulation/step", 200, {"steps": 2, "expected_revision": rev})
        check("grid", "GET", "/api/grid", 200)
        check("risk", "GET", "/api/risk", 200)
        check("agents", "GET", "/api/agents", 200)
        check("metrics", "GET", "/api/metrics", 200)
        check("weather_update", "POST", "/api/weather", 200, {"temperature_c": 34, "relative_humidity_pct": 25, "wind_speed_m_s": 8, "wind_from_degrees": 180})
        check("resources_update", "POST", "/api/resources", 200, {"agent_id": 0, "failed": True})
        check("explain_risk", "GET", "/api/explanations/risk/32/32", 200)
        check("explain_decisions", "GET", "/api/explanations/decisions", 200)
        check("pause", "POST", "/api/simulation/pause", 200, {})
        check("resume", "POST", "/api/simulation/resume", 200, {})
        check("compare", "POST", "/api/compare", 200, {"seeds": [1], "scenarios": ["steady"], "horizon_steps": 3})
        check("stress_scenarios", "GET", "/api/stress/scenarios", 200)

        # Frontend /api/v1/* endpoints
        check("v1_health", "GET", "/api/v1/health", 200)
        check("v1_environment", "GET", "/api/v1/environment", 200)
        check("v1_datasets", "GET", "/api/v1/datasets", 200)
        check("v1_gis_grid", "GET", "/api/v1/gis/grid", 200)
        check("v1_gis_cell", "GET", "/api/v1/gis/cell/32/32?scenario=optimized&frame=0", 200)
        check("v1_gis_cell_422", "GET", "/api/v1/gis/cell/64/0", 422)
        check("v1_resources", "GET", "/api/v1/resources?scenario=optimized&frame=0", 200)
        check("v1_predictions", "GET", "/api/v1/predictions/latest", 200)
        check("v1_evaluations", "GET", "/api/v1/evaluations/latest", 200)
        check("v1_run", "POST", "/api/v1/simulations/run", 200, {
            "temperatureC": 32, "humidityPct": 50, "windKph": 15, "windDirection": "SW",
            "ignitionRow": 32, "ignitionCol": 32, "steps": 6,
        })

        # Bonus Mission THE BLACKOUT /api/blackout/* endpoints
        check("blackout_status", "GET", "/api/blackout/status", 200)
        check("blackout_audit", "GET", "/api/blackout/audit", 200)
        check("blackout_calibration", "GET", "/api/blackout/calibration", 200)
        check("blackout_scenarios", "GET", "/api/blackout/scenarios", 200)
        check("blackout_checkpoint", "GET", "/api/blackout/checkpoint/BLIND01/30", 200)
        check("blackout_dispatch", "GET", "/api/blackout/dispatch/BLIND02/42", 200)
        check("blackout_bad_step_404", "GET", "/api/blackout/checkpoint/BLIND01/99", 404)

        passed = sum(c["passed"] for c in checks)
        failed = len(checks) - passed
        report = {"total": len(checks), "passed": passed, "failed": failed, "checks": checks}
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"total": len(checks), "passed": passed, "failed": failed, "output": str(OUT)}))
        return 0 if failed == 0 else 1
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


if __name__ == "__main__":
    raise SystemExit(main())
