"""Reproducible downloader for legitimate public external wildfire datasets.

Stores raw downloads untouched under backend/data/raw/external/ (gitignored)
and writes provenance metadata (URL, licence, size, SHA256).

Usage (from repository root):
    python -m backend.preprocessing.acquire_external
"""

from __future__ import annotations

import hashlib
import io
import json
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW_EXTERNAL = ROOT / "backend" / "data" / "raw" / "external"

# Direct official public archives from UCI Machine Learning Repository (CC BY 4.0)
SOURCES = [
    {
        "dataset_id": "uci_algerian_forest_fires",
        "name": "Algerian Forest Fires (UCI #547)",
        "url": "https://archive.ics.uci.edu/static/public/547/algerian+forest+fires+dataset.zip",
        "licence": "CC BY 4.0",
        "doi": "https://doi.org/10.24432/C5KW4N",
        "task": "ignition_probability",
        "geographic_coverage": "Bejaia & Sidi-Bel Abbes, Algeria (June-Sept 2012)",
    },
    {
        "dataset_id": "uci_forest_fires",
        "name": "Forest Fires (UCI #162)",
        "url": "https://archive.ics.uci.edu/static/public/162/forest+fires.zip",
        "licence": "CC BY 4.0",
        "doi": "https://doi.org/10.24432/C5D88D",
        "task": "burned_area_regression",
        "geographic_coverage": "Montesinho Natural Park, NE Portugal (2000-2003)",
    },
]


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def acquire(target_dir: Path = RAW_EXTERNAL) -> dict:
    target_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "acquired_at_utc": datetime.now(timezone.utc).isoformat(),
        "datasets": [],
        "manual_datasets_pending": [
            {
                "dataset_id": "next_day_wildfire_spread",
                "name": "Google Research Next Day Wildfire Spread (Kaggle)",
                "url": "https://www.kaggle.com/datasets/fantineh/next-day-wildfire-spread",
                "licence": "CC BY 4.0",
                "approx_size": "~1-2 GB TFRecords",
                "reason_manual": "Requires Kaggle account/API token (kaggle.json).",
                "spatial_temporal_note": "64x64 grid at 1 km resolution, daily horizon (NOT 100 m / 10 min).",
            },
            {
                "dataset_id": "nasa_firms",
                "name": "NASA FIRMS Active Fire Detections",
                "url": "https://firms.modaps.eosdis.nasa.gov/active_fire/",
                "licence": "NASA Open Data",
                "approx_size": "Variable by region/year",
                "reason_manual": "Historical API queries require free MAP_KEY; regional CSV archives can be downloaded manually.",
            },
        ],
    }

    for src in SOURCES:
        ds_dir = target_dir / src["dataset_id"]
        ds_dir.mkdir(parents=True, exist_ok=True)
        entry = {**src, "files": [], "status": "pending"}
        try:
            req = urllib.request.Request(src["url"], headers={"User-Agent": "Fireline-Research-Downloader/1.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                payload = resp.read()
            archive_path = ds_dir / "archive.zip"
            archive_path.write_bytes(payload)
            entry["archive_sha256"] = _sha256(payload)
            entry["archive_size_bytes"] = len(payload)
            with zipfile.ZipFile(io.BytesIO(payload)) as zf:
                for name in zf.namelist():
                    if name.endswith("/"):
                        continue
                    data = zf.read(name)
                    safe_name = Path(name).name
                    out_file = ds_dir / safe_name
                    out_file.write_bytes(data)
                    entry["files"].append({
                        "file": safe_name,
                        "size_bytes": len(data),
                        "sha256": _sha256(data),
                    })
            entry["status"] = "downloaded"
        except Exception as exc:
            entry["status"] = "failed"
            entry["error"] = f"{type(exc).__name__}: {exc}"
        manifest["datasets"].append(entry)

    manifest_path = target_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    manifest = acquire()
    print(json.dumps(manifest, indent=2))
    return 0 if all(d["status"] == "downloaded" for d in manifest["datasets"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
