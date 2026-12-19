import csv
import json
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.config import CELL_SIZE_M, GRID_COLS, GRID_ROWS, STEP_SECONDS
from backend.data.fixtures.generate import generate
from backend.preprocessing.audit import DatasetValidationError, inspect_csv, load_csv, read_spec
from backend.preprocessing.contracts import ColumnSpec, DatasetSpec


def simple_spec(**updates):
    args = dict(
        dataset_id="test", provenance="real", source="test input",
        purpose="validation test",
        columns=[ColumnSpec(name="id", kind="integer", unit="1"),
                 ColumnSpec(name="value", kind="number", unit="degC", minimum=-100, maximum=100)],
        primary_key=["id"],
    )
    args.update(updates)
    return DatasetSpec(**args)


def write_csv(tmp_path, text):
    path = tmp_path / "input.csv"
    path.write_text(text, encoding="utf-8")
    return path


def test_fixture_reproducible_and_grid_constants(tmp_path):
    a, sa = generate(tmp_path / "a")
    b, sb = generate(tmp_path / "b")
    assert a.read_bytes() == b.read_bytes()
    assert sa.read_bytes() == sb.read_bytes()
    assert (GRID_ROWS, GRID_COLS, CELL_SIZE_M, STEP_SECONDS) == (64, 64, 100, 600)
    with pytest.raises(ValueError, match="Synthetic"):
        load_csv(a, read_spec(sa))
    records, report = load_csv(a, read_spec(sa), allow_synthetic=True)
    assert len(records) == 4096 and report.valid
    assert report.provenance == "synthetic" and report.warnings
    assert len({(r["row"], r["col"]) for r in records}) == 4096


def test_raw_unchanged_and_manifest_fingerprint(tmp_path):
    path = write_csv(tmp_path, "id,value\n1,20\n2,30\n")
    before = path.read_bytes()
    records, first = load_csv(path, simple_spec())
    _, second = inspect_csv(path, simple_spec(purpose="different contract"))
    assert path.read_bytes() == before
    assert first.source_sha256 == second.source_sha256
    assert first.contract_sha256 != second.contract_sha256
    assert records[0]["value"] == 20


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity", "101", "-101", "oops", ""])
def test_invalid_measurements_fail_closed(tmp_path, value):
    path = write_csv(tmp_path, f"id,value\n1,20\n2,{value}\n")
    records, report = inspect_csv(path, simple_spec())
    assert not records and not report.valid
    assert any(e["code"] == "invalid_value" for e in report.errors)
    with pytest.raises(DatasetValidationError) as exc:
        load_csv(path, simple_spec())
    assert exc.value.report.rows == 2


@pytest.mark.parametrize("text,code", [
    ("id,value\n1,2\n1,2\n", "duplicate_row"),
    ("id,value\n1,2\n1,3\n", "duplicate_key"),
    ("id,value\n1.5,2\n", "invalid_value"),
    ("id,other\n1,2\n", "schema"),
    ("id,id\n1,2\n", "schema"),
    ("id,value\n1,2,3\n", "row_width"),
    ("id,value\n", "empty"),
    ('id,value\n1,"unterminated', "file_format"),
])
def test_structural_errors(tmp_path, text, code):
    records, report = inspect_csv(write_csv(tmp_path, text), simple_spec())
    assert records == []
    assert code in {e["code"] for e in report.errors}


def test_nullable_missing_is_preserved(tmp_path):
    spec = simple_spec(columns=[
        ColumnSpec(name="id", kind="integer", unit="1"),
        ColumnSpec(name="value", kind="number", unit="degC", nullable=True)])
    records, report = load_csv(write_csv(tmp_path, "id,value\n1,\n"), spec)
    assert records[0]["value"] is None
    assert report.missing["value"] == 1 and report.valid


def test_time_offsets_normalize_and_reveal_duplicate_instants(tmp_path):
    spec = simple_spec(columns=[
        ColumnSpec(name="id", kind="integer", unit="1"),
        ColumnSpec(name="at", kind="timestamp", unit="ISO8601")],
        primary_key=["at"], timestamp_column="at")
    path = write_csv(tmp_path, "id,at\n1,2026-01-01T05:30:00+05:30\n")
    records, _ = load_csv(path, spec)
    assert records[0]["at"].isoformat() == "2026-01-01T00:00:00+00:00"
    path.write_text("id,at\n1,2026-01-01T05:30:00+05:30\n2,2026-01-01T00:00:00Z\n")
    _, report = inspect_csv(path, spec)
    assert report.duplicate_keys == 1
    path.write_text("id,at\n1,2026-01-01T00:00:00\n")
    assert not inspect_csv(path, spec)[1].valid


@pytest.mark.parametrize("mutation,code", [
    ("missing", "grid_coverage"), ("outside", "grid_bounds"), ("duplicate", "duplicate_cell")])
def test_grid_defects(tmp_path, mutation, code):
    path, manifest = generate(tmp_path)
    rows = list(csv.reader(path.open(newline="", encoding="utf-8")))
    if mutation == "missing":
        rows.pop()
    elif mutation == "outside":
        rows[1][0] = "64"
    else:
        rows.append(rows[1])
    with path.open("w", newline="", encoding="utf-8") as stream:
        csv.writer(stream).writerows(rows)
    spec = read_spec(manifest)
    # Remove declared row maximum so geometry independently catches out-of-bounds.
    if mutation == "outside":
        spec.columns[0].maximum = None
    assert code in {e["code"] for e in inspect_csv(path, spec)[1].errors}


def test_complete_grid_required_per_snapshot(tmp_path):
    path = write_csv(tmp_path, "row,col,at\n0,0,2026-01-01T00:00:00Z\n1,0,2026-01-01T00:10:00Z\n")
    spec = DatasetSpec(dataset_id="snapshots", provenance="real", source="test", purpose="test",
        columns=[ColumnSpec(name="row", kind="integer", unit="index"),
                 ColumnSpec(name="col", kind="integer", unit="index"),
                 ColumnSpec(name="at", kind="timestamp", unit="ISO8601")],
        primary_key=["row", "col", "at"], spatial_mode="grid", row_column="row",
        col_column="col", timestamp_column="at", require_complete_grid=True)
    _, report = inspect_csv(path, spec)
    assert sum(e["code"] == "grid_coverage" for e in report.errors) == 2


def test_contract_errors():
    with pytest.raises(ValidationError):
        simple_spec(primary_key=["absent"])
    with pytest.raises(ValidationError):
        simple_spec(spatial_mode="coordinates", coordinate_columns=["id", "value"])
    with pytest.raises(ValidationError):
        ColumnSpec(name="x", kind="number", unit="1", minimum=2, maximum=1)
    with pytest.raises(ValidationError):
        simple_spec(require_complete_grid=True)
    with pytest.raises(ValidationError):
        simple_spec(unknown="field")
    with pytest.raises(ValidationError):
        simple_spec(timestamp_column="value")


def test_invalid_utf8(tmp_path):
    path = tmp_path / "input.csv"
    path.write_bytes(b"\xff")
    assert inspect_csv(path, simple_spec())[1].errors[0]["code"] == "file_format"


def test_cli_report_and_preservation(tmp_path):
    data, manifest = generate(tmp_path / "fixtures")
    before = data.read_bytes()
    report = tmp_path / "reports" / "audit.json"
    args = [sys.executable, "-m", "backend.preprocessing", "--data", str(data),
            "--spec", str(manifest), "--report", str(report)]
    result = subprocess.run(args, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert json.loads(report.read_text())["valid"]
    args[-1] = str(data)
    assert subprocess.run(args, capture_output=True).returncode == 2
    assert data.read_bytes() == before
    data.write_text("wrong\n1\n")
    args[-1] = str(report)
    assert subprocess.run(args, capture_output=True).returncode == 1
    assert not json.loads(report.read_text())["valid"]
