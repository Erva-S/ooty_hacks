"""Offline audit CLI. Never writes to the input or its directory."""

import argparse
import json
from pathlib import Path

from backend.preprocessing.audit import inspect_csv, read_spec


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    inputs = (args.data.resolve(), args.spec.resolve())
    output = args.report.resolve()
    if output in inputs or any(p.parent == output.parent for p in inputs):
        parser.error("Report must be outside input directories to preserve raw data")
    if {"raw", "fixtures"} & {part.casefold() for part in output.parts}:
        parser.error("Reports must not be written to raw or fixture directories")
    try:
        _, report = inspect_csv(args.data, read_spec(args.spec))
    except (OSError, ValueError) as exc:
        parser.exit(2, f"Audit failed: {exc}\n")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report.to_dict(), indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"dataset_id": report.dataset_id, "valid": report.valid, "rows": report.rows}))
    return 0 if report.valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
