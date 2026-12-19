"""Lightweight local model registry with integrity and schema verification."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

DEFAULT_REGISTRY_DIR = Path(__file__).resolve().parents[2] / "artifacts" / "models"


@dataclass
class ModelRecord:
    model_id: str
    version: str
    task: str
    task_type: str
    algorithm: str
    prediction_source: str
    dataset_sha256: str
    feature_names: list[str]
    training_config: dict[str, Any]
    validation_metrics: dict[str, Any]
    artifact_file: str
    artifact_sha256: str
    trained_at_utc: str
    provenance: str
    feature_importance: dict[str, float] | None = None


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _index_path(registry_dir: Path) -> Path:
    return registry_dir / "registry.json"


def list_models(registry_dir: Path | None = None) -> list[dict[str, Any]]:
    root = registry_dir or DEFAULT_REGISTRY_DIR
    idx = _index_path(root)
    if not idx.exists():
        return []
    try:
        data = json.loads(idx.read_text(encoding="utf-8"))
        return data.get("models", []) if isinstance(data, dict) else []
    except (OSError, json.JSONDecodeError):
        return []


def register_numpy_model(
    model_obj,
    *,
    model_id: str,
    version: str,
    task: str,
    dataset_sha256: str,
    feature_names: list[str],
    training_config: dict[str, Any],
    validation_metrics: dict[str, Any],
    provenance: str,
    feature_importance: dict[str, float] | None = None,
    registry_dir: Path | None = None,
) -> ModelRecord:
    """Persist a native NumPy model as NPZ + JSON metadata (no pickle)."""
    if provenance not in ("observed", "synthetic_software_test"):
        raise ValueError("provenance must be 'observed' or 'synthetic_software_test'")
    root = registry_dir or DEFAULT_REGISTRY_DIR
    model_dir = root / f"{model_id}_{version}"
    model_dir.mkdir(parents=True, exist_ok=True)
    artifact_path = model_dir / "weights.npz"
    state = model_obj.get_state()
    np.savez(artifact_path, **{k: np.asarray(v) for k, v in state.items()})
    record = ModelRecord(
        model_id=model_id,
        version=version,
        task=task,
        task_type=state_task_type(model_obj),
        algorithm=training_config.get("algorithm", type(model_obj).__name__),
        prediction_source="trained_ml" if provenance == "observed" else "synthetic_software_test",
        dataset_sha256=dataset_sha256,
        feature_names=list(feature_names),
        training_config=training_config,
        validation_metrics=validation_metrics,
        artifact_file=str(artifact_path.relative_to(root).as_posix()),
        artifact_sha256=_sha256(artifact_path),
        trained_at_utc=datetime.now(timezone.utc).isoformat(),
        provenance=provenance,
        feature_importance=feature_importance,
    )
    (model_dir / "manifest.json").write_text(json.dumps(asdict(record), indent=2, allow_nan=False) + "\n", encoding="utf-8")
    existing = [m for m in list_models(root) if not (m.get("model_id") == model_id and m.get("version") == version)]
    existing.append(asdict(record))
    _index_path(root).write_text(json.dumps({"models": existing}, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return record


def state_task_type(model_obj) -> str:
    return getattr(model_obj, "task_type", "classification")


def load_registered_numpy_model(
    model_id: str,
    version: str | None = None,
    *,
    expected_features: list[str] | None = None,
    allow_synthetic_test: bool = False,
    registry_dir: Path | None = None,
) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    """Safely load NPZ weights and manifest with hash, provenance, and schema checks."""
    root = registry_dir or DEFAULT_REGISTRY_DIR
    candidates = [m for m in list_models(root) if m.get("model_id") == model_id]
    if version is not None:
        candidates = [m for m in candidates if m.get("version") == version]
    if not candidates:
        raise FileNotFoundError(f"Model {model_id!r} (version={version!r}) not found in registry")
    manifest = candidates[-1]
    if manifest.get("provenance") != "observed" and not allow_synthetic_test:
        raise ValueError("Refusing to load non-observed model into production inference")
    if expected_features is not None and manifest.get("feature_names") != list(expected_features):
        raise ValueError("Model feature schema does not match runtime extractor")
    artifact_path = root / manifest["artifact_file"]
    if not artifact_path.exists():
        raise FileNotFoundError(f"Model artifact missing: {artifact_path}")
    if _sha256(artifact_path) != manifest.get("artifact_sha256"):
        raise ValueError("Model artifact checksum mismatch (corrupted or modified file)")
    with np.load(artifact_path, allow_pickle=False) as data:
        weights = {k: data[k].copy() for k in data.files}
    return weights, manifest
