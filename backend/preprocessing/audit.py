"""Read-only CSV audit with explicit units, types, keys and provenance."""

import csv
import hashlib
import io
import logging
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from backend.config import GRID_COLS, GRID_ROWS
from backend.preprocessing.contracts import ColumnSpec, DatasetSpec

logger = logging.getLogger(__name__)


@dataclass
class AuditReport:
    dataset_id: str
    provenance: str
    source_sha256: str
    contract_sha256: str
    rows: int = 0
    missing: dict[str, int] = field(default_factory=dict)
    duplicate_rows: int = 0
    duplicate_keys: int = 0
    errors: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    transformations: list[str] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return not self.errors

    def to_dict(self) -> dict:
        return {**asdict(self), "valid": self.valid}


class DatasetValidationError(ValueError):
    def __init__(self, report: AuditReport):
        self.report = report
        super().__init__(f"Dataset {report.dataset_id!r} failed validation; inspect report.errors")


def read_spec(path: Path) -> DatasetSpec:
    return DatasetSpec.model_validate_json(path.read_text(encoding="utf-8"))


def _parse(raw: str, spec: ColumnSpec, missing_tokens: list[str]):
    if raw in missing_tokens:
        if not spec.nullable:
            raise ValueError("required value is missing")
        return None
    if spec.kind == "text":
        return raw
    if spec.kind == "timestamp":
        value = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timestamp requires an explicit UTC offset")
        return value.astimezone(timezone.utc)
    try:
        numeric = Decimal(raw)
    except InvalidOperation as exc:
        raise ValueError("invalid numeric value") from exc
    if not numeric.is_finite():
        raise ValueError("numeric value must be finite")
    if spec.kind == "integer" and numeric != numeric.to_integral_value():
        raise ValueError("expected an integer")
    if spec.minimum is not None and numeric < Decimal(str(spec.minimum)):
        raise ValueError("value below minimum")
    if spec.maximum is not None and numeric > Decimal(str(spec.maximum)):
        raise ValueError("value above maximum")
    value = int(numeric) if spec.kind == "integer" else float(numeric)
    if spec.kind == "number" and (value == float("inf") or value == float("-inf")):
        raise ValueError("number exceeds supported finite range")
    return value


def inspect_csv(path: Path, spec: DatasetSpec) -> tuple[list[dict], AuditReport]:
    """Parse without cleaning; invalid input never yields usable partial records."""
    payload = path.read_bytes()
    contract = spec.model_dump_json().encode()
    report = AuditReport(spec.dataset_id, spec.provenance, hashlib.sha256(payload).hexdigest(), hashlib.sha256(contract).hexdigest())
    report.missing = {c.name: 0 for c in spec.columns}
    report.transformations = ["Declared numeric types parsed; aware timestamps represented in UTC. Raw bytes unchanged."]
    if spec.provenance == "synthetic":
        report.warnings.append("SYNTHETIC DEVELOPMENT DATA: not suitable for training claims or real-world validation.")
    if spec.spatial_mode == "coordinates":
        report.warnings.append("CRS declaration recorded only; reprojection, extent and spatial alignment are not implemented.")
    if any(c.kind == "timestamp" for c in spec.columns):
        report.warnings.append("Temporal coverage and cross-dataset alignment require source-specific specifications.")
    records, seen_rows, seen_keys, coverage = [], set(), set(), {}

    def error(code: str, row: int | None = None, column: str | None = None, message: str = ""):
        report.errors.append(dict(code=code, row=row, column=column, message=message))

    try:
        reader = csv.reader(io.StringIO(payload.decode(spec.encoding), newline=""), strict=True)
        header = next(reader, [])
        expected = [c.name for c in spec.columns]
        if len(header) != len(set(header)) or set(header) != set(expected):
            error("schema", message=f"Expected exactly columns {expected}; got {header}")
            return [], report
        for line, values in enumerate(reader, start=2):
            report.rows += 1
            if len(values) != len(header):
                error("row_width", line, message="Field count differs from header")
                continue
            raw = dict(zip(header, values))
            fingerprint = tuple(raw[c] for c in expected)
            if fingerprint in seen_rows:
                report.duplicate_rows += 1
                error("duplicate_row", line)
            seen_rows.add(fingerprint)
            record = {}
            for column in spec.columns:
                if raw[column.name] in spec.missing_tokens:
                    report.missing[column.name] += 1
                try:
                    record[column.name] = _parse(raw[column.name], column, spec.missing_tokens)
                except (ValueError, OverflowError) as exc:
                    error("invalid_value", line, column.name, str(exc))
            if len(record) != len(expected):
                continue
            key = tuple(record[k] for k in spec.primary_key)
            if key in seen_keys:
                report.duplicate_keys += 1
                error("duplicate_key", line)
            seen_keys.add(key)
            if spec.spatial_mode == "grid":
                r, c = record[spec.row_column], record[spec.col_column]
                if not (0 <= r < GRID_ROWS and 0 <= c < GRID_COLS):
                    error("grid_bounds", line, message="Indices must lie in [0, 63]")
                instant = record.get(spec.timestamp_column)
                cells = coverage.setdefault(instant, set())
                if (r, c) in cells:
                    error("duplicate_cell", line, message="Repeated cell within a snapshot")
                cells.add((r, c))
            records.append(record)
    except (UnicodeError, csv.Error) as exc:
        error("file_format", message=str(exc))
    if report.rows == 0:
        error("empty", message="At least one data row is required")
    if spec.require_complete_grid:
        for instant, cells in coverage.items():
            if len(cells) != GRID_ROWS * GRID_COLS:
                error("grid_coverage", message=f"Snapshot {instant}: expected 4096 unique cells, got {len(cells)}")
    logger.info("dataset_audit", extra={"dataset_id": spec.dataset_id, "rows": report.rows, "valid": report.valid})
    return (records if report.valid else []), report


def load_csv(path: Path, spec: DatasetSpec, *, allow_synthetic: bool = False) -> tuple[list[dict], AuditReport]:
    """Reject synthetic data by default and fail closed on any invalid record."""
    if spec.provenance == "synthetic" and not allow_synthetic:
        raise ValueError("Synthetic data requires explicit allow_synthetic=True")
    records, report = inspect_csv(path, spec)
    if not report.valid:
        raise DatasetValidationError(report)
    return records, report
