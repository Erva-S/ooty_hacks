"""SQLAlchemy ORM entities covering datasets, scenarios, models, resources, comparisons, reports, and settings."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DatasetEntity(Base):
    __tablename__ = "datasets"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    filename: Mapped[str] = mapped_column(String(180), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False, default="OFFICIAL")
    source_path: Mapped[str] = mapped_column(String(260), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    columns_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="VALIDATED")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    versions: Mapped[list["DatasetVersionEntity"]] = relationship(back_populates="dataset", cascade="all, delete-orphan")


class DatasetVersionEntity(Base):
    __tablename__ = "dataset_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), index=True)
    version: Mapped[str] = mapped_column(String(40), nullable=False, default="1.0.0")
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    missing_values: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicates_removed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    validation_summary_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    dataset: Mapped["DatasetEntity"] = relationship(back_populates="versions")


class ScenarioEntity(Base):
    __tablename__ = "scenarios"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)  # blackout | simulation | stress
    split: Mapped[str] = mapped_column(String(40), nullable=False, default="development")
    initial_step: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_truth_step: Mapped[int] = mapped_column(Integer, nullable=False, default=72)
    initial_ignition_cell: Mapped[str] = mapped_column(String(16), nullable=False, default="C2015")
    checkpoints_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    metadata_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")


class TerrainMetadataEntity(Base):
    __tablename__ = "terrain_metadata"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scenario_id: Mapped[str | None] = mapped_column(ForeignKey("scenarios.id", ondelete="SET NULL"), nullable=True, index=True)
    source_name: Mapped[str] = mapped_column(String(80), nullable=False)
    grid_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=64)
    grid_cols: Mapped[int] = mapped_column(Integer, nullable=False, default=64)
    cell_resolution_m: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    min_elevation_m: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    max_elevation_m: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    burnable_cells: Mapped[int] = mapped_column(Integer, nullable=False, default=4096)


class ObservationRecordEntity(Base):
    __tablename__ = "observation_records"
    __table_args__ = (
        Index("ix_obs_scenario_avail", "scenario_id", "available_step"),
        Index("ix_obs_scenario_cell", "scenario_id", "cell_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scenario_id: Mapped[str] = mapped_column(ForeignKey("scenarios.id", ondelete="CASCADE"), nullable=False)
    packet_id: Mapped[str] = mapped_column(String(80), nullable=False)
    source_id: Mapped[str] = mapped_column(String(40), nullable=False)
    cell_id: Mapped[str] = mapped_column(String(16), nullable=False)
    event_step: Mapped[int] = mapped_column(Integer, nullable=False)
    available_step: Mapped[int] = mapped_column(Integer, nullable=False)
    thermal_value: Mapped[float] = mapped_column(Float, nullable=False)
    quality_hint: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)


class ModelMetadataEntity(Base):
    __tablename__ = "model_metadata"

    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    version: Mapped[str] = mapped_column(String(40), nullable=False)
    task: Mapped[str] = mapped_column(String(64), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(64), nullable=False)
    provenance: Mapped[str] = mapped_column(String(64), nullable=False)
    training_dataset: Mapped[str] = mapped_column(String(120), nullable=False)
    evaluation_dataset: Mapped[str] = mapped_column(String(120), nullable=False)
    metrics_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    feature_importance_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    limitations: Mapped[str] = mapped_column(Text, nullable=False, default="")
    last_executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ModelResultEntity(Base):
    __tablename__ = "model_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_id: Mapped[str] = mapped_column(ForeignKey("model_metadata.id", ondelete="CASCADE"), index=True)
    scenario_id: Mapped[str] = mapped_column(ForeignKey("scenarios.id", ondelete="CASCADE"), index=True)
    cutoff_step: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    horizon_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    summary_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    artifact_ref: Mapped[str | None] = mapped_column(String(260), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ResourceRecordEntity(Base):
    __tablename__ = "resource_records"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    unit_type: Mapped[str] = mapped_column(String(64), nullable=False)
    scenario_id: Mapped[str | None] = mapped_column(ForeignKey("scenarios.id", ondelete="SET NULL"), nullable=True, index=True)
    start_cell: Mapped[str] = mapped_column(String(16), nullable=False)
    speed_m_per_min: Mapped[float] = mapped_column(Float, nullable=False)
    capacity_cells: Mapped[int] = mapped_column(Integer, nullable=False)
    cooldown_min: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="READY")
    review_status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING_REVIEW")
    review_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")


class SavedComparisonEntity(Base):
    __tablename__ = "saved_comparisons"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    baseline_strategy: Mapped[str] = mapped_column(String(16), nullable=False, default="A")
    alternative_strategy: Mapped[str] = mapped_column(String(16), nullable=False, default="D")
    scenario_id: Mapped[str] = mapped_column(String(80), nullable=False, default="steady")
    steps: Mapped[int] = mapped_column(Integer, nullable=False, default=18)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    metrics_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class EvaluationResultEntity(Base):
    __tablename__ = "evaluation_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scenario_id: Mapped[str | None] = mapped_column(ForeignKey("scenarios.id", ondelete="SET NULL"), nullable=True, index=True)
    strategy: Mapped[str] = mapped_column(String(32), nullable=False)
    integrity_label: Mapped[str] = mapped_column(String(48), nullable=False, default="Model-estimated")
    metrics_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ReportEntity(Base):
    __tablename__ = "reports"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    report_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    scenario_id: Mapped[str] = mapped_column(String(80), nullable=False)
    integrity_status: Mapped[str] = mapped_column(String(64), nullable=False, default="Decision-support output")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    content_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class UserPreferenceEntity(Base):
    __tablename__ = "user_preferences"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default="default")
    theme: Mapped[str] = mapped_column(String(16), nullable=False, default="dark")
    reduced_motion: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    default_scenario: Mapped[str] = mapped_column(String(80), nullable=False, default="BLIND01")
    playback_speed: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    show_grid_lines: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    offline_mode: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    data_directory: Mapped[str] = mapped_column(String(260), nullable=False, default="backend/data/raw/official/extracted")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class ActivityLogEntity(Base):
    __tablename__ = "activity_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    category: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    message: Mapped[str] = mapped_column(String(320), nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
