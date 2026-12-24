"""Local-only validated catalog and persisted benchmark evidence."""
import json
import os
import tempfile
import uuid
from pathlib import Path
from backend.evaluation.generated_scenarios import load_scenarios, write_results
from backend.evaluation.stress import benchmark, identity

ROOT = Path(__file__).resolve().parents[2]
_BUNDLED_BENCHMARKS = ROOT / "artifacts/adaption/local_benchmarks"


def catalog():
    path = Path(os.getenv("FIRELINE_SCENARIO_FILE", str(ROOT / "backend/data/fixtures/stress_catalog.json")))
    scenarios, report = load_scenarios(path)
    if not report["valid"]:
        raise ValueError("Scenario catalog is invalid")
    return {identity(s): s for s in scenarios}


def output_root():
    env_dir = os.getenv("FIRELINE_BENCHMARK_DIR")
    if env_dir:
        return Path(env_dir)
    if os.getenv("VERCEL"):
        return Path(tempfile.gettempdir()) / "fireline_benchmarks"
    return _BUNDLED_BENCHMARKS


def execute(scenarios):
    result = benchmark(scenarios)
    result["local_benchmark_id"] = uuid.uuid4().hex
    result["platform_job_id"] = None
    write_results(output_root() / result["local_benchmark_id"], result)
    return result


def read_result(identifier):
    if len(identifier) != 32 or any(c not in "0123456789abcdef" for c in identifier):
        raise FileNotFoundError("Unknown local benchmark")
    for base in (output_root(), _BUNDLED_BENCHMARKS):
        candidate = base / identifier / "results.json"
        if candidate.exists():
            return json.loads(candidate.read_text(encoding="utf-8"))
    raise FileNotFoundError("Unknown local benchmark")
