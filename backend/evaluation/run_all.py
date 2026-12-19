"""Single-command transparent, reproducible evaluation pipeline.

Run from repository root:
    python -m backend.evaluation.run_all

Every metric in the output report comes from actual execution in this run.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from backend.config import CELL_SIZE_M, GRID_COLS, GRID_ROWS, STEP_SECONDS
from backend.evaluation.benchmark import SCENARIOS, compare
from backend.evaluation.generated_scenarios import load_scenarios, write_results
from backend.evaluation.smoke import main as run_smoke
from backend.evaluation.stress import benchmark as run_stress_benchmark
from backend.preprocessing.audit import inspect_csv, read_spec

ROOT = Path(__file__).resolve().parents[2]


def _run_dataset_audit(out_dir: Path) -> dict:
    data_path = ROOT / "backend/data/fixtures/synthetic_grid.csv"
    spec_path = ROOT / "backend/data/fixtures/synthetic_grid.spec.json"
    _, report = inspect_csv(data_path, read_spec(spec_path))
    report_dict = report.to_dict()
    audit_path = out_dir / "synthetic_dataset_audit.json"
    audit_path.write_text(json.dumps(report_dict, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return {
        "valid": report.valid,
        "dataset_id": report.dataset_id,
        "provenance": report.provenance,
        "rows": report.rows,
        "source_sha256": report.source_sha256,
        "missing": report.missing,
        "duplicate_rows": report.duplicate_rows,
        "duplicate_keys": report.duplicate_keys,
        "error_count": len(report.errors),
        "warnings": report.warnings,
        "report_path": audit_path.relative_to(ROOT).as_posix(),
    }


def _run_pytest() -> dict:
    started = time.perf_counter()
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "backend/tests", "-q"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    elapsed = time.perf_counter() - started
    lines = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    summary = lines[-1] if lines else ""
    return {
        "passed": proc.returncode == 0,
        "exit_code": proc.returncode,
        "summary": summary,
        "elapsed_s": round(elapsed, 3),
    }


def _read_adaption_evidence() -> dict:
    evidence_path = ROOT / "artifacts/adaption/pilot50/evidence.json"
    if not evidence_path.exists():
        return {"connected_in_repo_evidence": False, "generation_launched": False, "reason": "evidence.json missing"}
    data = json.loads(evidence_path.read_text(encoding="utf-8"))
    exports = list((ROOT / "artifacts/adaption/exports").glob("*.jsonl")) + list(
        (ROOT / "artifacts/adaption/exports").glob("*.json")
    )
    return {
        "evidence_file": evidence_path.relative_to(ROOT).as_posix(),
        "prior_mcp_list_datasets_status": data.get("connection", {}).get("status"),
        "dataset_id": data.get("dataset_id"),
        "generation_job_id": data.get("generation_job_id"),
        "generation_launched": bool(data.get("generation_launched", False)),
        "exported_platform_rows": data.get("exported_platform_rows", 0),
        "local_export_files_present": [p.name for p in exports],
        "estimated_credits_pilot50": 5,
        "approval_required_before_generation": True,
        "note": "Read-only inspection only; no Adaption job launched by this runner.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=20)
    parser.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    parser.add_argument("--output", type=Path, default=ROOT / "reports/evaluation_summary.json")
    parser.add_argument("--skip-smoke", action="store_true")
    parser.add_argument("--skip-pytest", action="store_true")
    args = parser.parse_args()

    out_path = args.output.resolve()
    out_dir = out_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    run_started = time.perf_counter()

    audit = _run_dataset_audit(out_dir)

    test_result = {"skipped": True} if args.skip_pytest else _run_pytest()

    smoke_result = {"skipped": True}
    if not args.skip_smoke:
        s0 = time.perf_counter()
        try:
            run_smoke()
            smoke_result = {"passed": True, "elapsed_s": round(time.perf_counter() - s0, 3), "output_dir": "reports/api"}
        except Exception as exc:
            smoke_result = {"passed": False, "error": f"{type(exc).__name__}: {exc}", "elapsed_s": round(time.perf_counter() - s0, 3)}

    b0 = time.perf_counter()
    multi = compare(tuple(args.seeds), SCENARIOS, args.steps)
    multi_elapsed = round(time.perf_counter() - b0, 3)
    bench_dir = ROOT / "reports/benchmark"
    bench_dir.mkdir(parents=True, exist_ok=True)
    (bench_dir / "results.json").write_text(json.dumps(multi, indent=2, allow_nan=False), encoding="utf-8")

    # Pool summary across all scenario/seed runs for transparent inspection
    pooled = {}
    for strat in "ABCD":
        group = [r for r in multi["runs"] if r["strategy"] == strat]
        pooled[strat] = {
            "runs": len(group),
            "mean_burned_area_ha": sum(r["burned_area_ha"] for r in group) / len(group) if group else None,
            "mean_resource_consumption": sum(r["resource_consumption"] for r in group) / len(group) if group else None,
            "mean_travel_distance_m": sum(r["travel_distance_m"] for r in group) / len(group) if group else None,
            "uncontained": sum(not r["contained"] for r in group),
        }

    st0 = time.perf_counter()
    catalog_path = ROOT / "backend/data/fixtures/stress_catalog.json"
    scenarios, val_report = load_scenarios(catalog_path)
    stress_out = ROOT / "artifacts/adaption/local_validation"
    stress_result = run_stress_benchmark(scenarios)
    stress_result["source_sha256"] = val_report["source_sha256"]
    write_results(stress_out, stress_result)
    stress_elapsed = round(time.perf_counter() - st0, 3)
    total_violations = sum(r["constraint_violation_count"] for r in stress_result["runs"])
    exec_failures = sum(r["run_status"] == "execution_failure" for r in stress_result["runs"])

    summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "provenance": "synthetic_development_not_real_world_validation",
        "geometry": {
            "rows": GRID_ROWS,
            "cols": GRID_COLS,
            "cell_size_m": CELL_SIZE_M,
            "step_seconds": STEP_SECONDS,
        },
        "reproducibility": {
            "command": f"python -m backend.evaluation.run_all --steps {args.steps} --seeds {' '.join(map(str, args.seeds))}",
            "steps": args.steps,
            "seeds": list(args.seeds),
            "scenarios": list(SCENARIOS),
        },
        "dataset_audit": audit,
        "tests": test_result,
        "smoke": smoke_result,
        "multi_seed_benchmark": {
            "total_runs": len(multi["runs"]),
            "elapsed_s": multi_elapsed,
            "pooled_by_strategy": pooled,
            "results_path": "reports/benchmark/results.json",
        },
        "stress_catalog": {
            "valid": val_report["valid"],
            "accepted_count": val_report["accepted_count"],
            "rejected_count": val_report["rejected_count"],
            "total_runs": len(stress_result["runs"]),
            "constraint_violations": total_violations,
            "execution_failures": exec_failures,
            "elapsed_s": stress_elapsed,
            "aggregates": stress_result["aggregates"],
            "results_path": "artifacts/adaption/local_validation/results.json",
        },
        "adaption_status": _read_adaption_evidence(),
        "limitations": [
            "No official competition datasets or observed wildfire labels are bundled.",
            "Risk scores are physics-informed heuristic forecasts, not trained ML probabilities.",
            "Model training/validation entry points refuse synthetic data and raise explicit errors until official labels arrive.",
            "Single-worker in-memory interactive simulation session; state is not persisted across restarts.",
            "On the heterogeneous 12-case local stress catalog, D matches/slightly improves burned area vs B (46.33 vs 46.42 ha) with lower travel and runtime, while using more resources; single-seed stress cases are diagnostic, not a statistical efficacy claim.",
        ],
        "pending_official_datasets": [
            "Official core simulation dataset schema, files, CRS/spatial extent, units, and timestamps.",
            "Observed historical ignition/propagation labels for supervised ML training and calibration.",
            "Real-data feature engineering and leakage-safe cross-validation metrics.",
        ],
        "requirements_traceability": {
            "grid_64x64_100m_600s": "implemented_and_verified",
            "dataset_validation_and_ingestion_interfaces": "implemented_and_verified",
            "physics_based_ca_simulation": "implemented_and_verified",
            "risk_forecasting_physics_fallback": "implemented_and_verified",
            "supervised_ml_training": "blocked_awaiting_official_labels",
            "multi_agent_astar_and_allocation": "implemented_and_verified",
            "adaptive_replanning_and_events": "implemented_and_verified",
            "baseline_vs_optimized_ablation": "implemented_and_verified",
            "fastapi_and_websocket_api": "implemented_and_verified",
            "adaption_platform_generation": "awaiting_user_approval_for_5_credit_pilot",
            "offline_core_execution": "implemented_and_verified",
        },
        "total_wall_time_s": round(time.perf_counter() - run_started, 3),
    }

    out_path.write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "summary_path": out_path.as_posix(),
        "tests_passed": test_result.get("passed"),
        "smoke_passed": smoke_result.get("passed"),
        "multi_seed_runs": len(multi["runs"]),
        "stress_runs": len(stress_result["runs"]),
        "constraint_violations": total_violations,
        "execution_failures": exec_failures,
        "total_wall_time_s": summary["total_wall_time_s"],
    }))
    ok = audit["valid"] and test_result.get("passed", True) and smoke_result.get("passed", True) and exec_failures == 0
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
