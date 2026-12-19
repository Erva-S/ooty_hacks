"""Dataset inspection CLI for newly released official datasets.

Usage (from repository root):
    python -m backend.preprocessing.inspect_dataset --path <file_or_dir> [--output reports/dataset_inspection.json]

Read-only: never modifies source files and never invents column mappings.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np

from backend.preprocessing.ingest import DATA_EXTENSIONS, sha256_file

_TARGET_HINTS = ("target", "label", "fire", "ignition", "burned", "burn", "spread", "risk", "damage", "class", "outcome")
_COORD_HINTS = ("lat", "latitude", "lon", "lng", "longitude", "row", "col", "x", "y", "easting", "northing")
_TIME_HINTS = ("time", "timestamp", "date", "datetime", "acq_date", "step", "timestep")
_CRS_HINTS = ("crs", "epsg", "projection", "srid")


def _try_float(val: Any) -> float | None:
    if val is None:
        return None
    text = str(val).strip()
    if not text:
        return None
    try:
        num = float(text)
        return num if math.isfinite(num) else None
    except ValueError:
        return None


def _try_timestamp(val: Any) -> str | None:
    if val is None:
        return None
    text = str(val).strip()
    if len(text) < 8:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return dt.isoformat()
    except ValueError:
        return None


def _classify_value(val: Any) -> str:
    if val is None or str(val).strip() == "":
        return "missing"
    text = str(val).strip()
    try:
        int(text)
        return "integer"
    except ValueError:
        pass
    try:
        num = float(text)
        return "number" if math.isfinite(num) else "non_finite"
    except ValueError:
        pass
    if _try_timestamp(text) is not None:
        return "timestamp"
    return "text"


def _analyze_records(records: list[dict[str, Any]], columns: list[str]) -> dict[str, Any]:
    n = len(records)
    seen = set()
    dup_rows = 0
    for rec in records:
        fp = tuple("" if rec.get(c) is None else str(rec.get(c)) for c in columns)
        if fp in seen:
            dup_rows += 1
        seen.add(fp)

    missing_counts: dict[str, int] = {}
    inferred_types: dict[str, str] = {}
    distributions: dict[str, dict[str, float]] = {}
    candidate_targets: list[dict[str, Any]] = []
    spatial_candidates: list[str] = []
    temporal_coverage: dict[str, dict[str, Any]] = {}
    crs_hints: list[str] = []
    warnings: list[str] = []

    for col in columns:
        col_low = col.lower()
        vals = [rec.get(col) for rec in records]
        types = [_classify_value(v) for v in vals]
        miss = sum(t == "missing" for t in types)
        non_finite = sum(t == "non_finite" for t in types)
        missing_counts[col] = miss
        if non_finite:
            warnings.append(f"Column {col!r} contains {non_finite} non-finite values.")

        non_miss = [t for t in types if t not in ("missing", "non_finite")]
        if not non_miss:
            inferred_types[col] = "empty"
        elif all(t == "integer" for t in non_miss):
            inferred_types[col] = "integer"
        elif all(t in ("integer", "number") for t in non_miss):
            inferred_types[col] = "number"
        elif all(t == "timestamp" for t in non_miss):
            inferred_types[col] = "timestamp"
        else:
            inferred_types[col] = "text"

        if inferred_types[col] in ("integer", "number"):
            nums = [x for x in (_try_float(v) for v in vals) if x is not None]
            if nums:
                arr = np.asarray(nums, dtype=float)
                distributions[col] = {
                    "min": float(arr.min()),
                    "max": float(arr.max()),
                    "mean": float(arr.mean()),
                    "std": float(arr.std(ddof=1)) if len(arr) > 1 else 0.0,
                }

        if any(h == col_low or h in col_low.split("_") for h in _COORD_HINTS):
            spatial_candidates.append(col)
        if any(h in col_low for h in _CRS_HINTS):
            unique_crs = sorted({str(v) for v in vals if v is not None and str(v).strip()})[:5]
            crs_hints.extend(f"{col}={u}" for u in unique_crs)

        if inferred_types[col] == "timestamp" or any(h in col_low for h in _TIME_HINTS):
            stamps = [s for s in (_try_timestamp(v) for v in vals) if s is not None]
            if stamps:
                temporal_coverage[col] = {"min": min(stamps), "max": max(stamps), "valid_count": len(stamps)}

        if any(h in col_low for h in _TARGET_HINTS):
            non_empty = [str(v).strip() for v in vals if v is not None and str(v).strip() != ""]
            unique = sorted(set(non_empty))
            info: dict[str, Any] = {
                "column": col,
                "inferred_type": inferred_types[col],
                "unique_count": len(unique),
                "review_note": "Candidate target flagged for human confirmation only; not auto-mapped.",
            }
            if 1 <= len(unique) <= 10:
                counts = {u: sum(x == u for x in non_empty) for u in unique}
                total = sum(counts.values())
                info["class_distribution"] = counts
                info["minority_ratio"] = round(min(counts.values()) / total, 4) if total else 0.0
                if len(counts) >= 2 and info["minority_ratio"] < 0.2:
                    warnings.append(f"Potential class imbalance in candidate target {col!r} (minority_ratio={info['minority_ratio']}).")
            candidate_targets.append(info)

    if dup_rows:
        warnings.append(f"Detected {dup_rows} exact duplicate row(s).")
    high_miss = [c for c, m in missing_counts.items() if n and m / n > 0.2]
    if high_miss:
        warnings.append(f"Columns with >20% missing values: {high_miss}")

    return {
        "rows": n,
        "columns": len(columns),
        "column_names": columns,
        "inferred_types": inferred_types,
        "missing_counts": missing_counts,
        "missing_pct": {c: round(100.0 * m / n, 2) if n else 0.0 for c, m in missing_counts.items()},
        "duplicate_rows": dup_rows,
        "numeric_distributions": distributions,
        "candidate_targets": candidate_targets,
        "spatial_coordinate_candidates": spatial_candidates,
        "temporal_coverage": temporal_coverage,
        "crs_hints": crs_hints,
        "warnings": warnings,
    }


def inspect_file(path: Path, max_rows: int = 50_000) -> dict[str, Any]:
    path = path.resolve()
    base = {
        "file": path.name,
        "format": path.suffix.lower(),
        "size_bytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }
    ext = path.suffix.lower()
    if ext == ".csv":
        payload = path.read_bytes()
        reader = csv.DictReader(io.StringIO(payload.decode("utf-8-sig"), newline=""))
        cols = list(reader.fieldnames or [])
        records = []
        truncated = False
        for i, row in enumerate(reader):
            if i >= max_rows:
                truncated = True
                break
            records.append(row)
        return {**base, "truncated": truncated, **_analyze_records(records, cols)}
    if ext == ".jsonl":
        records = []
        cols_set: list[str] = []
        truncated = False
        for i, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines()):
            if not line.strip():
                continue
            if i >= max_rows:
                truncated = True
                break
            obj = json.loads(line)
            if isinstance(obj, dict):
                records.append(obj)
                for k in obj.keys():
                    if k not in cols_set:
                        cols_set.append(k)
        return {**base, "truncated": truncated, **_analyze_records(records, cols_set)}
    if ext == ".json":
        obj = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(obj, list) and obj and isinstance(obj[0], dict):
            cols_set = []
            for item in obj[:max_rows]:
                if isinstance(item, dict):
                    for k in item.keys():
                        if k not in cols_set:
                            cols_set.append(k)
            return {**base, "truncated": len(obj) > max_rows, **_analyze_records(obj[:max_rows], cols_set)}
        if isinstance(obj, dict):
            crs_val = obj.get("crs")
            return {
                **base,
                "json_type": "object",
                "top_level_keys": list(obj.keys())[:50],
                "crs_hints": [f"crs={crs_val}"] if crs_val is not None else [],
                "warnings": ["Structured JSON object; inspect top-level keys manually before defining a loader."],
            }
    return {
        **base,
        "warnings": [f"Metadata-only inspection for {ext!r}; install format-specific reader if needed for full profiling."],
    }


def inspect_path(target: Path, max_rows: int = 50_000) -> dict[str, Any]:
    target = target.resolve()
    if not target.exists():
        raise FileNotFoundError(f"Path not found: {target}")
    if target.is_file():
        return {"target": target.name, "files": [inspect_file(target, max_rows=max_rows)]}
    files = [
        inspect_file(p, max_rows=max_rows)
        for p in sorted(target.rglob("*"))
        if p.is_file() and p.suffix.lower() in DATA_EXTENSIONS
    ]
    return {"target": target.name, "file_count": len(files), "files": files}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, required=True, help="Dataset file or directory to inspect")
    parser.add_argument("--output", type=Path, default=None, help="Optional JSON report output path")
    parser.add_argument("--max-rows", type=int, default=50_000)
    args = parser.parse_args()
    report = inspect_path(args.path, max_rows=args.max_rows)
    text = json.dumps(report, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
        print(json.dumps({"output": str(args.output), "files_inspected": len(report["files"])}))
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
