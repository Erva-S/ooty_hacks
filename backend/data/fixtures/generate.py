"""Deterministic, non-geographic fixture. Values are invented for testing only."""

import csv
import json
from pathlib import Path
import random

from backend.config import GRID_COLS, GRID_ROWS
from backend.preprocessing.contracts import ColumnSpec, DatasetSpec


def generate(directory: Path, seed: int = 2026) -> tuple[Path, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    data, manifest = directory / "synthetic_grid.csv", directory / "synthetic_grid.spec.json"
    rng = random.Random(seed)
    spec = DatasetSpec(
        dataset_id="synthetic_development_grid_v1", provenance="synthetic",
        source=f"Invented deterministic fixture, seed={seed}",
        purpose="Validate loading and grid coverage only; no wildfire labels or training use",
        columns=[
            ColumnSpec(name="row", kind="integer", unit="index", minimum=0, maximum=63),
            ColumnSpec(name="col", kind="integer", unit="index", minimum=0, maximum=63),
            ColumnSpec(name="elevation_m", kind="number", unit="m", minimum=0),
            ColumnSpec(name="fuel_fraction", kind="number", unit="1", minimum=0, maximum=1),
            ColumnSpec(name="moisture_fraction", kind="number", unit="1", minimum=0, maximum=1),
        ], primary_key=["row", "col"], spatial_mode="grid",
        row_column="row", col_column="col", require_complete_grid=True,
    )
    with data.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow([c.name for c in spec.columns])
        for r in range(GRID_ROWS):
            for c in range(GRID_COLS):
                writer.writerow([r, c, 100 + 2*r + c, round(rng.uniform(.2, .9), 6), round(rng.uniform(.1, .6), 6)])
    manifest.write_text(json.dumps(spec.model_dump(), indent=2) + "\n", encoding="utf-8")
    return data, manifest


if __name__ == "__main__":
    generate(Path(__file__).parent)
