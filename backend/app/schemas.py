"""Pydantic request and validation schemas for FIRELINE AI platform endpoints."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ComparisonCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=160)
    scenario_id: str = Field(default="steady", min_length=1, max_length=80)
    baseline_strategy: Literal["A", "B", "C", "D"] = "A"
    alternative_strategy: Literal["A", "B", "C", "D"] = "D"
    steps: int = Field(default=18, ge=4, le=40)
    terrain_source: Literal["official", "synthetic"] = "official"
    notes: str = Field(default="", max_length=2000)


class ComparisonUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=160)
    notes: str | None = Field(default=None, max_length=2000)


class ReportCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_type: Literal[
        "scenario_summary",
        "model_evaluation",
        "observation_quality",
        "resource_utilisation",
        "blackout_uncertainty",
        "baseline_comparison",
    ]
    title: str | None = Field(default=None, max_length=200)
    scenario_id: str = Field(default="BLIND01", min_length=1, max_length=80)
    cutoff_step: int = Field(default=30, ge=0, le=100)
    notes: str = Field(default="", max_length=2000)


class ResourceReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    unit_id: str = Field(min_length=1, max_length=40)
    review_status: Literal["PENDING_REVIEW", "APPROVED", "REVISION_REQUESTED", "REJECTED"]
    review_notes: str = Field(default="", max_length=1000)


class UserPreferencesUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    theme: Literal["dark", "light"] | None = None
    reduced_motion: bool | None = None
    default_scenario: str | None = Field(default=None, min_length=1, max_length=80)
    playback_speed: float | None = Field(default=None, ge=0.25, le=8.0)
    show_grid_lines: bool | None = None
    offline_mode: bool | None = None
    data_directory: str | None = Field(default=None, min_length=1, max_length=260)
