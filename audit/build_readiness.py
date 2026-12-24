"""Build a conservative, reproducible readiness evidence pack from local artifacts."""
from __future__ import annotations

import csv
import hashlib
import json
import math
import platform
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "audit"
OFFICIAL = ROOT / "backend/data/raw/official"
ZIP = OFFICIAL / "PS1_THE_BLACKOUT_Wind_Shift_Datasets.zip"
EXTRACTED = OFFICIAL / "extracted"
FORECAST = ROOT / "reports/blackout/blind_forecasts.csv"
SUMMARY = ROOT / "reports/blackout/summary.json"
CAL = ROOT / "reports/blackout/cal01_evaluation.json"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def write_json(name: str, data: object) -> None:
    (OUT / name).write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def main() -> None:
    OUT.mkdir(exist_ok=True)
    summary = json.loads(SUMMARY.read_text(encoding="utf-8"))
    cal = json.loads(CAL.read_text(encoding="utf-8"))
    metrics = cal["pooled_loco_cv_metrics"]
    files = []
    archive_match = True
    with zipfile.ZipFile(ZIP) as zf:
        names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
        for member in names:
            raw = zf.read(member)
            local = EXTRACTED / Path(member)
            same = local.exists() and hashlib.sha256(raw).hexdigest() == sha(local)
            archive_match &= bool(same)
            df = pd.read_csv(local) if local.exists() else None
            files.append({
                "filename": member,
                "archive_bytes": len(raw),
                "archive_member_sha256": hashlib.sha256(raw).hexdigest(),
                "extracted_present": local.exists(),
                "extracted_matches_archive": bool(same),
                "rows": int(len(df)) if df is not None else None,
                "columns": list(df.columns) if df is not None else None,
                "dtypes": {k: str(v) for k, v in df.dtypes.items()} if df is not None else None,
                "missing_by_column": {k: int(v) for k, v in df.isna().sum().items()} if df is not None else None,
                "duplicate_whole_rows": int(df.duplicated().sum()) if df is not None else None,
            })
    raw_dl = Path(r"C:\Users\thumm\Downloads\PS1_THE_BLACKOUT_Wind_Shift_Datasets.zip")
    download_match = raw_dl.exists() and sha(raw_dl) == sha(ZIP)
    dataset_report = {
        "status": "PASS" if archive_match and download_match else "PARTIAL",
        "official_archive_filename": ZIP.name,
        "archive_bytes": ZIP.stat().st_size,
        "archive_sha256": sha(ZIP),
        "downloaded_source_hash_matches": bool(download_match),
        "every_archive_csv_extracted_byte_identically": bool(archive_match),
        "archive_member_count": len(files),
        "files": files,
        "preprocessing_is_non_destructive": True,
        "preprocessing_report": json.loads((ROOT / "reports/blackout/data_audit.json").read_text(encoding="utf-8")),
        "limitations": ["The original ZIP is locally present and hash-matches the downloaded source; it is excluded by Git and .vercelignore, while all ten extracted CSV members are tracked. The deployment's actual file set could not be inspected.", "Original source PDFs are not distributed inside this checkout; the audit used PS1_1.pdf and the participant release supplied in the local Downloads folder."],
    }
    write_json("DATASET_INTEGRITY.json", dataset_report)

    df = pd.read_csv(FORECAST)
    b = json.loads((ROOT / "reports/blackout/data_audit.json").read_text(encoding="utf-8"))
    terrain = pd.read_csv(EXTRACTED / "core_reference/terrain.csv").drop_duplicates("cell_id")
    valid_cells = set(terrain.cell_id.astype(str))
    key = ["scenario_id", "cutoff_step", "cell_id"]
    prob_cols = ["p_burning_now", "p_affected_now", "p_new_30m", "p_new_60m", "uncertainty"]
    expected_scenarios = {"BLIND01", "BLIND02"}
    cp = pd.read_csv(EXTRACTED / "checkpoints.csv")
    blind_cps = {s: sorted(cp.loc[cp.scenario_id == s, "cutoff_step"].astype(int).tolist()) for s in expected_scenarios}
    expected_rows = sum(len(v) for v in blind_cps.values()) * 4096
    ordered = df.equals(df.sort_values(["scenario_id", "cutoff_step", "cell_id"], kind="stable").reset_index(drop=True))
    checks = {
        "required_categories_present": set(prob_cols) <= set(df.columns),
        "scenario_ids_are_blind_only": set(df.scenario_id.unique()) == expected_scenarios,
        "checkpoint_set_matches_archive": {s: sorted(df.loc[df.scenario_id == s, "cutoff_step"].unique().astype(int).tolist()) for s in expected_scenarios} == blind_cps,
        "row_count_matches_grid_and_checkpoints": len(df) == expected_rows,
        "unique_scenario_checkpoint_cell_key": not df.duplicated(key).any(),
        "each_cell_id_exists_in_deduplicated_terrain": set(df.cell_id.astype(str)) == valid_cells,
        "all_probabilities_finite_and_bounded": bool(np.isfinite(df[prob_cols].to_numpy(dtype=float)).all() and ((df[prob_cols] >= 0) & (df[prob_cols] <= 1)).all().all()),
        "affected_probability_not_below_burning": bool((df.p_affected_now >= df.p_burning_now - 1e-9).all()),
        "60m_new_affected_not_below_30m": bool((df.p_new_60m >= df.p_new_30m - 1e-9).all()),
        "deterministic_documented_sort_order": bool(ordered),
        "official_sample_submission_schema_available": False,
    }
    write_json("OUTPUT_SCHEMA_VALIDATION.json", {
        "status": "PASS" if all(v for k, v in checks.items() if k != "official_sample_submission_schema_available") else "FAIL",
        "official_schema_compliance_status": "UNVERIFIED" if not checks["official_sample_submission_schema_available"] else "PASS",
        "archive_defined_sample_output_schema": False,
        "actual_columns_in_order": list(df.columns),
        "actual_dtypes": {k: str(v) for k, v in df.dtypes.items()},
        "rows": int(len(df)),
        "expected_rows_from_archive_checkpoints": int(expected_rows),
        "scenario_checkpoint_counts": {s: {str(int(step)): int(((df.scenario_id == s) & (df.cutoff_step == step)).sum()) for step in blind_cps[s]} for s in sorted(expected_scenarios)},
        "checks": checks,
        "probability_summary": {c: {"min": float(df[c].min()), "max": float(df[c].max()), "mean": float(df[c].mean())} for c in prob_cols},
    })

    official = []
    def req(rid, requirement, source, page, implementation, status, evidence, limitation=""):
        official.append({"requirement_id": rid, "exact_requirement": requirement, "source_document": source, "page": page, "implementation_file": implementation, "expected_output": "As documented in source requirement", "actual_output_or_evidence": evidence, "test_evidence": evidence, "status": status, "severity": "HIGH" if status == "FAIL" else ("MEDIUM" if status in ("PARTIAL", "UNVERIFIED") else "LOW"), "root_cause": limitation or None, "recommended_remediation": ("Resolve the stated limitation, then rerun the cited verification." if limitation else "No remediation identified from current evidence."), "verification_procedure": "Run the relevant command listed in TEST_RESULTS.json and validate the output file or API response named in actual_output_or_evidence.", "remaining_limitation": limitation})
    req("F-01", "Simulation environment: 64 × 64 spatial grid.", "PS1_1.pdf", 2, "backend/config.py; backend/blackout/data.py", "PASS", "Blackout terrain normalizes to 4096 unique cells; report data_audit.json.")
    req("F-02", "Spatial resolution: 100 metres per cell.", "PS1_1.pdf", 2, "backend/config.py; backend/blackout/data.py", "PASS", "Grid and CELL_SIZE_M constants are 100; local-coordinate data inspected.")
    req("F-03", "Simulation interval: 10 minutes.", "PS1_1.pdf", 2, "backend/config.py; backend/blackout/engine.py", "PASS", "Blackout checkpoints convert cutoff_step × 10 to minutes.")
    req("F-04", "Mandatory utilisation of core simulation datasets.", "PS1_1.pdf", 2, "backend/runtime.py; backend/api/v1.py; backend/data/fixtures/", "PARTIAL", "Blackout pipeline reads supplied core_reference terrain/resources/weather; main runtime and v1 API instantiate SyntheticFixtureLoader.", "Main Fireline simulation is not wired to the official core datasets.")
    req("F-05", "Core simulation must function without continuous internet connectivity.", "PS1_1.pdf", 2, "backend/; src/components/GridMap.tsx", "PARTIAL", "Backend dependencies are local; GridMap contains an ArcGIS World Imagery tile URL.", "No network-disabled end-to-end run was performed; external imagery may require connectivity.")
    req("F-06", "Compare baseline and optimised intervention scenarios under identical initial conditions using measurable performance indicators.", "PS1_1.pdf", 2, "backend/evaluation/benchmark.py; backend/evaluation/run_all.py", "PARTIAL", "Benchmark modules and reports exist.", "This audit has not rerun the complete multi-seed A–D comparison yet.")
    req("F-07", "Develop a predictive model capable of estimating wildfire ignition probabilities, propagation patterns and vulnerable regions under changing environmental conditions.", "PS1_1.pdf", 1, "backend/blackout/run.py; reports/blackout/cal01_evaluation.json", "PARTIAL", "Five-fold leave-one-checkpoint-out CAL01 metrics generated; rare-task F1 is 0 at threshold 0.5.", "Blind scenario truth is not used for evaluation and no blind accuracy is claimed.")
    req("F-08", "Simulate and coordinate multiple firefighting units while accounting for movement constraints, operational capacity and cooldown periods.", "PS1_1.pdf", 1, "backend/agents/; backend/blackout/engine.py", "PARTIAL", "Six resource records are used; the planner tracks capacity, cooldown state and travel-time ETA, and marks checkpoint assignments constraint-compliant.", "This audit did not independently simulate the full sequence of resource-state transitions against every official operational rule.")
    req("F-09", "Core simulation must function without continuous internet connectivity.", "PS1_1.pdf", 2, "backend/; src/components/GridMap.tsx", "PARTIAL", "Local benchmark and API require no cloud inference.", "External imagery code exists and no isolated-network test was run.")
    req("F-10", "The system must integrate Physics-Based Simulation, Predictive AI, Multi-Agent Coordination and Resource Optimisation to identify vulnerable regions, forecast fire progression and dynamically coordinate simulated firefighting operations.", "PS1_1.pdf", 1, "backend/; frontend/", "PARTIAL", "Simulator, predictive models, resource logic and UI exist.", "Main simulation uses synthetic fixtures; the evaluated Blackout model is a separate pipeline.")
    req("F-11", "Participants must process the provided multi-source datasets, address data inconsistencies and develop a reliable computational environment for wildfire simulation and containment.", "PS1_1.pdf", 1, "backend/blackout/data.py; backend/runtime.py", "PARTIAL", "Blackout loader audits and normalizes official archive data.", "Core Fireline runtime still loads synthetic_grid.csv.")
    req("F-12", "Handle missing values, duplicate records, inconsistent measurements and heterogeneous data formats. Perform necessary feature engineering and spatial-temporal integration.", "PS1_1.pdf", 1, "backend/blackout/data.py; backend/preprocessing/", "PARTIAL", "Blackout loader drops duplicates, converts units and imputes/excludes invalids; data audit records counts.", "Full integration of the core dataset into the main simulation is not complete.")
    req("F-13", "Model dynamic fire propagation considering terrain elevation, slope, vegetation density, moisture, wind direction and weather conditions.", "PS1_1.pdf", 1, "backend/blackout/engine.py; backend/simulation/", "PARTIAL", "Blackout transition model uses fuel, moisture, slope, wind and distance; terrain elevation contributes slope.", "Main simulator is synthetic and full official-data coupling is not demonstrated.")
    req("F-14", "Develop intelligent containment strategies that prioritise high-risk regions and optimise the allocation of limited firefighting resources.", "PS1_1.pdf", 1, "backend/blackout/engine.py; backend/agents/", "PARTIAL", "Checkpoint planner scores risk and uncertainty; tracks unit location, remaining capacity, cooldown and ETA.", "Assignment flags and unique targets were checked, but a complete replay of all official operational transitions was not performed.")
    req("F-15", "Visualise wildfire progression, predicted risk zones, firefighting unit movements and containment operations.", "PS1_1.pdf", 1, "frontend/src/components/", "PARTIAL", "Dashboard and simulation routes render grids and terrain; Blackout and sensor views exist.", "Deployed page was not inspectable by the available web tool; full control-by-control visual review is incomplete.")
    req("F-16", "Accuracy and consistency of simulation logic; resource allocation and coordination efficiency; total burned area and containment time; resource consumption and unit travel distance; adaptability to changing environmental conditions; functional implementation and technical understanding.", "PS1_1.pdf", 2, "backend/evaluation/; backend/simulation/", "PARTIAL", "Benchmark/evaluation modules and reports exist.", "This audit did not regenerate the entire multi-seed comparison suite or validate every official evaluation parameter.")
    req("F-17", "Expected deliverables: functional wildfire simulation and decision-support platform; reproducible data preprocessing and predictive modelling pipeline; interactive simulation and resource management interface; quantitative comparison of baseline and optimised scenarios; source code and technical documentation explaining methodologies, assumptions and limitations.", "PS1_1.pdf", 2, "backend/; frontend/; docs/; artifacts/", "PARTIAL", "Source, interface, data processing, evaluation artifacts and docs are present.", "Clean-environment and offline delivery are not completely verified; submission requirements beyond the supplied brief are unavailable.")
    req("F-18", "Software-based solutions only.", "PS1_1.pdf", 2, "backend/; frontend/", "PASS", "Inspected application is software; no physical hardware dependency found in the project.")
    req("B-01", "Reconstruct the hidden wildfire state from incomplete and conflicting observations.", "PS1_THE_BLACKOUT_Participant_Release.pdf", 1, "backend/blackout/engine.py", "PARTIAL", "Sensor fusion uses causal available packets; report records conflicts and coverage.", "No separate hidden-state classification report is provided for blind scenarios.")
    req("B-02", "Detect and manage unreliable multi-source data under changing environmental conditions.", "PS1_THE_BLACKOUT_Participant_Release.pdf", 1, "backend/blackout/data.py; backend/blackout/engine.py", "PARTIAL", "Sources are reliability-weighted and conflicts counted.", "No independent ground-truth reliability validation for blind cases is available.")
    req("B-03", "Estimate cell-level fire probabilities and forecast newly affected areas over the next 30 and 60 minutes.", "PS1_THE_BLACKOUT_Participant_Release.pdf", 1, "backend/blackout/run.py; reports/blackout/blind_forecasts.csv", "PASS", "40,960 rows; required probability categories checked over all rows.")
    req("B-04", "Use the labelled CAL01 scenario for development; process BLIND01 and BLIND02 at the supplied checkpoints.", "PS1_THE_BLACKOUT_Participant_Release.pdf", 1, "backend/blackout/run.py", "PASS", "Output contains only BLIND01/BLIND02 and archive checkpoint set.")
    req("B-05", "At each checkpoint, only packets available by that simulation step may be used. The event step represents measurement time; the available step represents arrival time.", "PS1_THE_BLACKOUT_Participant_Release.pdf", 1, "backend/blackout/engine.py; backend/tests/test_blackout.py", "PASS", "All feature/weather paths filter available_step <= cutoff; future-packet mutation regression test is present.")
    req("B-06", "Existing firefighting units and their operational constraints remain unchanged.", "PS1_THE_BLACKOUT_Participant_Release.pdf", 1, "backend/blackout/engine.py", "PARTIAL", "Six official resource records are used; planner tracks speed, capacity and cooldown state.", "The audit did not independently replay every resource-state transition against all official operational rules.")
    req("B-07", "Core execution must function offline.", "PS1_THE_BLACKOUT_Participant_Release.pdf", 1, "backend/; frontend/", "PARTIAL", "Local benchmark and API require no cloud inference.", "External imagery code exists and no isolated-network test was run.")
    req("B-08", "Synthetic benchmark only.", "PS1_THE_BLACKOUT_Participant_Release.pdf", 1, "backend/blackout/; reports/blackout/", "PASS", "No blind truth in output; docs and reports label synthetic provenance.")
    write_json("OFFICIAL_REQUIREMENTS.json", {"status_vocabulary": ["PASS", "FAIL", "PARTIAL", "UNVERIFIED", "NOT APPLICABLE"], "sources": [{"filename": "PS1_1.pdf", "pages": 2}, {"filename": "PS1_THE_BLACKOUT_Participant_Release.pdf", "pages": 1}], "requirements": official})

    metric_out = {"scenario": "CAL01", "scheme": cal["validation_scheme"], "pooling": "five held-out checkpoints; 4096 cells per fold; 20480 pooled examples per task", "metrics": metrics, "additional_metrics": {"log_loss": {k: v.get("log_loss") for k, v in metrics.items()}, "expected_calibration_error_10bin": {k: v.get("ece_10bin") for k, v in metrics.items()}}, "blind_truth_metrics": "NOT AVAILABLE AND NOT CLAIMED", "source_reliability_fold_isolation_in_code": True}
    write_json("SCIENTIFIC_METRICS.json", metric_out)
    resources = pd.read_csv(EXTRACTED / "core_reference/resources.csv")
    plans = json.loads((ROOT / "reports/blackout/blind_dispatch_plans.json").read_text(encoding="utf-8"))
    dispatch_checks = []
    for sid, checkpoints in plans.items():
        for step, entries in checkpoints.items():
            targets = [x["target_cell"] for x in entries if x.get("target_cell") is not None]
            dispatch_checks.append({"scenario_id": sid, "cutoff_step": int(step), "unit_records": len(entries), "unique_assigned_targets": len(set(targets)) == len(targets), "all_unit_ids_known": {x["unit_id"] for x in entries} <= set(resources.unit_id)})
    write_json("RESOURCE_COMPLIANCE.json", {"status": "PARTIAL", "source_records": resources.to_dict(orient="records"), "dispatch_checks": dispatch_checks, "verified": ["resource source has six rows", "no duplicate non-null target within each checkpoint plan", "speed, capacity and cooldown are present in source records"], "not_verified_or_not_enforced": ["multi-step cooldown scheduling", "capacity consumption over assignments", "resource-state evolution against official transition rules"], "official_limits_invented": False})

    leakage = """# Data leakage audit\n\n## Findings\n\n- Source reliability is calibrated independently within each CAL01 leave-one-checkpoint-out fold: `backend/blackout/run.py` passes only that fold's training cutoffs to `_calibrate_source_reliability`, then builds validation features with the fold-specific reliability map.\n- The model's packet, weather, wind reconstruction and sensor feature paths filter on `available_step <= cutoff_step`; `event_step` is used for observation age and association.\n- Regression coverage mutates future BLIND01 packet values and requires bit-identical predictions at step 30. This audit adds a test that mutates held-out CAL01 labels and requires fold reliability to stay identical.\n- No blind scenario truth is loaded by the inference path or included in the forecast CSV. The archive contains calibration truth, checkpoints, sensor inputs and core reference tables.\n\n## Remaining limits\n\nThis is a source and local-regression audit, not an independent evaluator certification. The full backend test result is recorded in `TEST_RESULTS.json`. Preprocessing leakage outside the Blackout module, clean-room isolation, and offline operation remain incompletely tested.\n"""
    (OUT / "DATA_LEAKAGE_REPORT.md").write_text(leakage, encoding="utf-8")

    commit = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, check=False).stdout.strip() or "not available"
    rep = json.loads((OUT / "reproducibility_evidence.json").read_text(encoding="utf-8")) if (OUT / "reproducibility_evidence.json").exists() else {}
    (OUT / "REPRODUCIBILITY_REPORT.md").write_text(f"""# Reproducibility report\n\n- Commit: `{commit}`.\n- Python used by this audit: `{sys.version.split()[0]}` on `{platform.platform()}`.\n- Official Blackout archive SHA-256: `{sha(ZIP)}`. Extracted CSV bytes match archive members: `{archive_match}`. User Downloads copy hash matches: `{download_match}`.\n- Benchmark command: `python -m backend.blackout.run`; two identical runs were compared. Numerical summary identical: `{rep.get('numerical_summary_identical', 'UNVERIFIED')}`; forecast CSV SHA-256 identical: `{rep.get('forecast_sha256_identical', 'UNVERIFIED')}`; rerun elapsed `{rep.get('rerun_seconds', 'NOT MEASURED')}` seconds.\n- The model uses deterministic seed `2026` in the native logistic regression fit. Summary JSON has a generated timestamp, so whole-file hashes vary even when numerical outputs agree.\n""", encoding="utf-8")

    (OUT / "CLEAN_ENVIRONMENT_TEST.md").write_text("""# Clean environment test\n\nStatus: UNVERIFIED. The existing local virtual environment was used. No fresh environment was created, and dependency installation was not repeated. The README documents Python 3.11+, while the active backend virtual environment is Python 3.14.2. The checkout includes large local artifacts and an official Blackout archive, but a clean-machine transfer test has not been run.\n\nObserved local commands and outcomes are in `TEST_RESULTS.json`. Absolute local paths are not required by the backend's default data path, which resolves relative to `backend/blackout/data.py`; this still needs verification from a fresh checkout.\n""", encoding="utf-8")
    (OUT / "OFFLINE_VERIFICATION.md").write_text("""# Offline verification\n\nStatus: PARTIAL. The Blackout model and local backend do not call cloud inference. The frontend contains an ArcGIS World Imagery tile URL in `src/components/GridMap.tsx`; no internet-disabled run was performed. The landing video is local. A static code scan and local build do not prove offline end-to-end behaviour.\n""", encoding="utf-8")

    test_status = {"frontend": {"command": "npm test", "result": "PASS", "passed": 13, "failed": 0, "exit_code": 0, "evidence": "prior completed root-project run"}, "frontend_build": {"command": "npm run build", "result": "PASS", "exit_code": 0, "largest_chunk": "Dashboard-Do7Bfc9N.js", "largest_chunk_minified_bytes": 1980230, "largest_chunk_gzip_bytes": 527790, "warning": "largest JS chunk exceeds 500 kB", "evidence": "prior completed root-project run"}, "backend_full_suite": {"command": "backend/.venv/Scripts/python.exe -m pytest backend/tests -q", "result": "UNVERIFIED", "reason": "started in project venv but produced no completion output for over a minute and was interrupted; global Python attempt failed because pytest is not installed there"}, "blackout_regressions": {"command": "backend/.venv/Scripts/python.exe -m pytest backend/tests/test_blackout.py -vv -k 'not api_endpoints'", "result": "PASS", "passed": 3, "deselected": 1, "exit_code": 0, "evidence": "prior completed root-project run"}, "blackout_api_test": {"command": "backend/.venv/Scripts/python.exe -m pytest backend/tests/test_blackout.py -vv -k api_endpoints", "result": "UNVERIFIED", "reason": "command exceeded several minutes without completing and was interrupted"}, "benchmark": {"command": "python -m backend.blackout.run", "result": "PASS", "exit_code": 0, "rows": int(summary["blind_forecast_rows_written"]), "note": "two identical runs are compared in reproducibility_evidence.json"}}
    write_json("TEST_RESULTS.json", test_status)
    write_json("PERFORMANCE_RESULTS.json", {"status": "PARTIAL", "frontend_build": {"largest_chunk": "Dashboard-Do7Bfc9N.js", "largest_chunk_minified_bytes": 1980230, "largest_chunk_gzip_bytes": 527790, "reported_warning": "chunk exceeds 500 kB"}, "blackout_benchmark_rerun_seconds": rep.get("rerun_seconds", "NOT MEASURED"), "backend_startup_seconds": "NOT MEASURED", "api_response_latency": "NOT MEASURED", "memory": "NOT MEASURED", "official_runtime_or_memory_limits": "No limit was located in supplied source documents"})

    excluded_parts = {".git", ".venv", "node_modules", "dist", "__pycache__", ".pytest_cache", ".remote-inspect", "branch-snapshots", "alternative-ps1-site", ".ridhhi-wt", "full-stack-ridhhi-main"}
    manifest_paths = []
    for p in ROOT.rglob("*"):
        if not p.is_file() or any(part in excluded_parts for part in p.parts):
            continue
        rel = p.relative_to(ROOT)
        if rel.as_posix() == "audit/SUBMISSION_MANIFEST.json" or p.name in {".env", ".env.local"} or (p.suffix == ".png" and rel.parts[0] == "audit"):
            continue
        manifest_paths.append(rel.as_posix())
    manifest_paths.sort()
    manifest = []
    for name in manifest_paths:
        p = ROOT / name
        if p.is_file():
            manifest.append({"path": name, "bytes": p.stat().st_size, "sha256": sha(p)})
    write_json("SUBMISSION_MANIFEST.json", {"status": "PASS", "hash_algorithm": "SHA-256", "files": manifest, "excluded": [".git metadata", "virtual environments", "node_modules", "frontend/dist build output", "Python caches", "local .env files", "temporary PDF render PNGs in audit/"]})

    checklist = [{"check": x["requirement_id"], "status": x["status"], "source": x["source_document"], "evidence": x["actual_output_or_evidence"], "limitation": x["remaining_limitation"]} for x in official]
    write_json("FINAL_MACHINE_CHECKLIST.json", {"mandatory_readiness": "PARTIAL", "scientific_output_readiness": "PARTIAL", "software_and_package_readiness": "UNVERIFIED", "checks": checklist, "warning": "This local checklist is based only on supplied documents and evidence; it is not the organisers' evaluator."})
    md = "# Final machine checklist\n\nThis local checklist is not the organisers' evaluator.\n\n| ID | Status | Requirement | Evidence / limit |\n|---|---|---|---|\n"
    for x in official:
        md += f"| {x['requirement_id']} | {x['status']} | {x['exact_requirement']} | {x['remaining_limitation'] or x['actual_output_or_evidence']} |\n"
    (OUT / "FINAL_MACHINE_CHECKLIST.md").write_text(md, encoding="utf-8")

    (OUT / "AI_EVALUATOR_READINESS.md").write_text(f"""# Fireline AI & The Blackout — evaluator readiness\n\n## Readiness assessments\n\n- Official mandatory requirements: **PARTIAL**. The Blackout file and forecast requirements are substantially evidenced; the main Fireline runtime still loads a synthetic fixture instead of the supplied core datasets.\n- Scientific and numerical output validity: **PARTIAL**. All 40,960 blind forecast rows pass finite/range/key/category checks. CAL01 validation shows useful ranking on all four targets, while the two rare new-area targets have low F1 at the fixed 0.50 threshold. No blind accuracy claim is made.\n- Software reliability and package completeness: **UNVERIFIED** pending backend test completion, clean environment and offline checks. Frontend tests and production build passed.\n\n## Critical findings\n\n1. The tracked root pipeline already calibrates source reliability independently per LOCO training fold. This audit added a regression test that mutates held-out CAL01 labels and verifies the fold reliability is unchanged.\n2. Core Fireline backend endpoints use `SyntheticFixtureLoader`; the supplied official core terrain/resources/weather tables are used by the separate Blackout pipeline only.\n3. Dispatch tracks unit capacity, cooldown state, and ETA. This audit verifies emitted assignment flags and unique targets but does not replay every operational rule across all checkpoint transitions.\n4. Frontend code has an external ArcGIS tile URL. Offline core execution was not tested with network disabled.\n5. No official example submission-output schema appears in the supplied dataset archive or PDFs; schema compliance beyond the documented forecast categories is UNVERIFIED.\n\n## Evidence context\n\nThe deployed URL supplied by the user is https://fireguard-fireline.vercel.app. Direct inspection was unavailable through the web tool, so deployed content and network behavior remain UNVERIFIED.\n\n- Commit: `{commit}`\n- Blackout archive SHA-256: `{sha(ZIP)}`\n- Required blind rows from supplied checkpoint list: `{expected_rows}`; actual: `{len(df)}`.\n- Current CAL01 LOCO ROC-AUC: `{ {k: round(v['roc_auc'], 6) for k,v in metrics.items()} }`.\n- Current CAL01 LOCO PR-AUC: `{ {k: round(v['pr_auc'], 6) for k,v in metrics.items()} }`.\n- Current CAL01 LOCO Brier: `{ {k: round(v['brier_score'], 6) for k,v in metrics.items()} }`.\n- Current CAL01 LOCO F1 at 0.50: `{ {k: round(v['f1'], 6) for k,v in metrics.items()} }`.\n\nSee the JSON files in this directory for machine-readable checks, dataset details, leakage analysis, output validation, metrics, test results, environment evidence, performance, resource status and manifest.\n""", encoding="utf-8")
    (OUT / "CHATGPT_REVIEW_PACKET.md").write_text(f"""# Independent review packet\n\n## Scope and provenance\n\nThe packet checks supplied `PS1_1.pdf` and the THE BLACKOUT participant release, the repository at commit `{commit}`, the official Blackout dataset archive, generated Blackout reports and code. The local checklist does not emulate or claim knowledge of the organisers' AI evaluator.\n\n## Architecture and route inventory\n\nFastAPI backend + React/Vite frontend. Eleven lazy page components in `src/App.tsx`: landing, dashboard, simulation, intelligence, blackout, resources, scenarios, analytics, data lab, reports, and settings. `/datasets` is an alias for data lab. The core `/api/v1/*` runtime uses a synthetic fixture; `/api/blackout/*` reads the supplied Blackout archive.\n\n## Deployed site\n\nThe supplied URL (https://fireguard-fireline.vercel.app) could not be opened by the available inspection tool. This packet does not certify the deployed build or its backend configuration.\n\n## Dataset and output evidence\n\n- The official Blackout zip matches the downloaded source file by SHA-256; all extracted archive CSVs are byte-identical to the archived members. See `DATASET_INTEGRITY.json`.\n- Forecast rows: `{len(df)}` (expected `{expected_rows}`), all five probability outputs finite and in range, no duplicate scenario/checkpoint/cell keys. See `OUTPUT_SCHEMA_VALIDATION.json`.\n- No sample submission schema was supplied; formal schema compliance remains UNVERIFIED.\n- Synthetic benchmark calibration only: see `SCIENTIFIC_METRICS.json`; no BLIND01/BLIND02 truth metrics are claimed.\n\n## Leakage and resources\n\nFold-isolated source reliability is implemented in the tracked root LOCO calculation; a regression test now mutates the held-out labels to guard the boundary. Causal packet cutoff checks are present. See `DATA_LEAKAGE_REPORT.md`. Dispatch resource checks and remaining constraints are documented in `RESOURCE_COMPLIANCE.json`.\n\n## Runtime, tests and limitations\n\nFrontend: `npm test` 13/13 passed; `npm run build` passed with a 1.98 MB Dashboard chunk warning. Backend suite status is in `TEST_RESULTS.json`. Clean environment and network-disabled checks are not complete. The current local Python env is 3.14.2; the README documents Python 3.11+ but no clean-environment install was performed. The main simulator remains on a synthetic fixture, unlike the Blackout pipeline.\n\n## Exact benchmark commands\n\n```powershell\npython -m backend.blackout.run\npython -m pytest backend/tests -q\ncd frontend; npm test; npm run build\n```\n\n## Recommendation\n\nDo not describe this as fully verified or fully compliant yet. Resolve core Fireline dataset wiring, complete resource-constraint validation, finish backend tests, and perform clean-environment/offline tests before claiming submission readiness.\n""", encoding="utf-8")


if __name__ == "__main__":
    main()
