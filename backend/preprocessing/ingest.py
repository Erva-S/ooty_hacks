"""Configurable, read-only ingestion helpers for future official datasets.

Does not assume official schemas, column names, units, or label availability.
Raw files are never modified.
"""

from __future__ import annotations

import csv
import hashlib
import io
import math
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np

from backend.config import GRID_COLS, GRID_ROWS
from backend.preprocessing.audit import load_csv
from backend.preprocessing.contracts import DatasetSpec
from backend.simulation.inputs import GridInput

DATA_EXTENSIONS = {".csv", ".json", ".jsonl", ".parquet", ".tif", ".tiff", ".geojson", ".nc"}

_LINEAR_TO_SI: dict[tuple[str, str], float] = {
    ("km/h", "m/s"): 1.0 / 3.6,
    ("m/s", "km/h"): 3.6,
    ("mph", "m/s"): 0.44704,
    ("m/s", "mph"): 1.0 / 0.44704,
    ("knots", "m/s"): 0.5144444444444445,
    ("m/s", "knots"): 1.0 / 0.5144444444444445,
    ("km", "m"): 1000.0,
    ("m", "km"): 0.001,
    ("ft", "m"): 0.3048,
    ("m", "ft"): 1.0 / 0.3048,
    ("ha", "m2"): 10000.0,
    ("m2", "ha"): 0.0001,
    ("km2", "m2"): 1_000_000.0,
    ("m2", "km2"): 1e-6,
    ("percent", "fraction"): 0.01,
    ("fraction", "percent"): 100.0,
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def discover_datasets(directory: Path) -> list[dict[str, Any]]:
    """List candidate dataset files with checksums without reading or modifying content."""
    root = directory.resolve()
    if not root.exists():
        raise FileNotFoundError(f"Directory does not exist: {root}")
    found: list[dict[str, Any]] = []
    for path in sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in DATA_EXTENSIONS):
        found.append(
            {
                "relative_path": path.relative_to(root).as_posix(),
                "suffix": path.suffix.lower(),
                "size_bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
        )
    return found


def _infer_scalar_type(value: str) -> str:
    text = value.strip()
    if not text:
        return "empty"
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
    try:
        datetime.fromisoformat(text.replace("Z", "+00:00"))
        return "timestamp"
    except ValueError:
        return "text"


def inspect_csv_schema(path: Path, sample_rows: int = 50, encoding: str = "utf-8-sig") -> dict[str, Any]:
    """Read-only header and coarse type inspection for an arbitrary CSV file."""
    if sample_rows < 1:
        raise ValueError("sample_rows must be >= 1")
    payload = path.read_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    reader = csv.DictReader(io.StringIO(payload.decode(encoding), newline=""))
    if not reader.fieldnames:
        raise ValueError("CSV file has no header row")
    counts: dict[str, dict[str, int]] = {col: {} for col in reader.fieldnames}
    sampled = 0
    for row in reader:
        if sampled >= sample_rows:
            break
        sampled += 1
        for col in reader.fieldnames:
            kind = _infer_scalar_type(row.get(col) or "")
            counts[col][kind] = counts[col].get(kind, 0) + 1
    return {
        "file": path.name,
        "source_sha256": digest,
        "columns": reader.fieldnames,
        "sampled_rows": sampled,
        "inferred_types": counts,
    }


def convert_unit(value: float, from_unit: str, to_unit: str) -> float:
    """Convert a finite numeric measurement between supported physical units."""
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError("Unit conversion requires a finite value")
    if from_unit == to_unit:
        return numeric
    if (from_unit, to_unit) == ("degF", "degC"):
        return (numeric - 32.0) * 5.0 / 9.0
    if (from_unit, to_unit) == ("degC", "degF"):
        return numeric * 9.0 / 5.0 + 32.0
    if (from_unit, to_unit) == ("K", "degC"):
        return numeric - 273.15
    if (from_unit, to_unit) == ("degC", "K"):
        return numeric + 273.15
    factor = _LINEAR_TO_SI.get((from_unit, to_unit))
    if factor is None:
        raise ValueError(f"Unsupported unit conversion: {from_unit!r} -> {to_unit!r}")
    return numeric * factor


def map_records(
    records: list[dict[str, Any]],
    mapping: dict[str, str],
    unit_conversions: dict[str, tuple[str, str]] | None = None,
) -> list[dict[str, Any]]:
    """Rename source columns to canonical names and apply explicit unit conversions."""
    conversions = unit_conversions or {}
    mapped: list[dict[str, Any]] = []
    for row in records:
        out: dict[str, Any] = {}
        for src_col, value in row.items():
            dst_col = mapping.get(src_col, src_col)
            if dst_col in conversions and value is not None:
                from_u, to_u = conversions[dst_col]
                value = convert_unit(value, from_u, to_u)
            out[dst_col] = value
        mapped.append(out)
    return mapped


def build_split_manifest(
    records: list[dict[str, Any]],
    *,
    source_sha256: str,
    origin: str,
    group_key: str | None = None,
    time_key: str | None = None,
    train_ratio: float = 0.7,
    val_ratio: float = 0.15,
) -> dict[str, Any]:
    """Build a leakage-safe deterministic split manifest (chronological or grouped)."""
    if not records:
        raise ValueError("Cannot split empty records")
    if origin not in ("observed", "synthetic"):
        raise ValueError("origin must be 'observed' or 'synthetic'")
    if not (0 < train_ratio < 1 and 0 <= val_ratio < 1 and train_ratio + val_ratio < 1):
        raise ValueError("Ratios must leave a positive test partition")
    if len(source_sha256) != 64 or any(c not in "0123456789abcdef" for c in source_sha256):
        raise ValueError("Valid 64-char hex source_sha256 required")
    if group_key and time_key:
        raise ValueError("Specify at most one of group_key or time_key")

    if time_key:
        ordered = sorted(range(len(records)), key=lambda i: records[i][time_key])
        n = len(ordered)
        t_end = int(n * train_ratio)
        v_end = int(n * (train_ratio + val_ratio))
        splits = {"train": ordered[:t_end], "validation": ordered[t_end:v_end], "test": ordered[v_end:]}
        strategy = f"chronological:{time_key}"
    elif group_key:
        groups = sorted({str(r[group_key]) for r in records})
        if len(groups) < 3:
            raise ValueError("Group split requires at least 3 distinct groups")
        g_t = max(1, int(len(groups) * train_ratio))
        g_v = max(g_t + 1, int(len(groups) * (train_ratio + val_ratio)))
        train_g, val_g, test_g = set(groups[:g_t]), set(groups[g_t:g_v]), set(groups[g_v:])
        if not test_g:
            raise ValueError("Group split produced an empty test partition")
        splits = {
            "train": [i for i, r in enumerate(records) if str(r[group_key]) in train_g],
            "validation": [i for i, r in enumerate(records) if str(r[group_key]) in val_g],
            "test": [i for i, r in enumerate(records) if str(r[group_key]) in test_g],
        }
        strategy = f"group:{group_key}"
    else:
        n = len(records)
        t_end = int(n * train_ratio)
        v_end = int(n * (train_ratio + val_ratio))
        splits = {"train": list(range(t_end)), "validation": list(range(t_end, v_end)), "test": list(range(v_end, n))}
        strategy = "index_order"

    return {
        "source_sha256": source_sha256,
        "origin": origin,
        "strategy": strategy,
        "counts": {k: len(v) for k, v in splits.items()},
        "indices": splits,
    }


def load_grid_from_csv(
    path: Path,
    spec: DatasetSpec,
    *,
    mapping: dict[str, str] | None = None,
    unit_conversions: dict[str, tuple[str, str]] | None = None,
    default_vegetation_factor: float = 1.0,
    allow_synthetic: bool = False,
) -> GridInput:
    """Load an audited CSV with optional column mapping/unit conversion into a canonical GridInput."""
    records, report = load_csv(path, spec, allow_synthetic=allow_synthetic)
    mapped = map_records(records, mapping or {}, unit_conversions)
    arrays = {
        "elevation_m": np.zeros((GRID_ROWS, GRID_COLS), dtype=float),
        "fuel_fraction": np.zeros((GRID_ROWS, GRID_COLS), dtype=float),
        "moisture_fraction": np.zeros((GRID_ROWS, GRID_COLS), dtype=float),
        "vegetation_factor": np.full((GRID_ROWS, GRID_COLS), default_vegetation_factor, dtype=float),
    }
    has_traversable = any("traversable" in rec for rec in mapped)
    traversable = np.ones((GRID_ROWS, GRID_COLS), dtype=bool)
    for rec in mapped:
        r = int(rec["row"])
        c = int(rec["col"])
        for field in ("elevation_m", "fuel_fraction", "moisture_fraction"):
            if field not in rec or rec[field] is None:
                raise ValueError(f"Missing required canonical field {field!r} at ({r}, {c})")
            arrays[field][r, c] = float(rec[field])
        if "vegetation_factor" in rec and rec["vegetation_factor"] is not None:
            arrays["vegetation_factor"][r, c] = float(rec["vegetation_factor"])
        if has_traversable and rec.get("traversable") is not None:
            traversable[r, c] = bool(rec["traversable"])
    origin = "observed" if spec.provenance == "real" else "synthetic"
    return GridInput(
        **arrays,
        traversable=traversable,
        source_id=spec.dataset_id,
        origin=origin,
        source_sha256=report.source_sha256,
        crs=spec.crs,
    )
