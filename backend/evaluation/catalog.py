"""Local-only validated catalog and persisted benchmark evidence."""
import json,os,uuid
from pathlib import Path
from backend.evaluation.generated_scenarios import load_scenarios,write_results
from backend.evaluation.stress import identity,benchmark

ROOT=Path(__file__).resolve().parents[2]
def catalog():
    path=Path(os.getenv("FIRELINE_SCENARIO_FILE",str(ROOT/"backend/data/fixtures/stress_catalog.json")))
    scenarios,report=load_scenarios(path)
    if not report["valid"]:raise ValueError("Scenario catalog is invalid")
    return {identity(s):s for s in scenarios}
def output_root():
    return Path(os.getenv("FIRELINE_BENCHMARK_DIR",str(ROOT/"artifacts/adaption/local_benchmarks")))
def execute(scenarios):
    result=benchmark(scenarios)
    result["local_benchmark_id"]=uuid.uuid4().hex
    result["platform_job_id"]=None
    write_results(output_root()/result["local_benchmark_id"],result)
    return result
def read_result(identifier):
    if len(identifier)!=32 or any(c not in "0123456789abcdef" for c in identifier):raise FileNotFoundError("Unknown local benchmark")
    return json.loads((output_root()/identifier/"results.json").read_text(encoding="utf-8"))
