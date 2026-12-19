"""Internal CSV interface; this is not a claim about the missing core data."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ColumnSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1)
    kind: Literal["number", "integer", "text", "timestamp"]
    unit: str = Field(min_length=1)
    nullable: bool = False
    minimum: float | None = Field(default=None, allow_inf_nan=False)
    maximum: float | None = Field(default=None, allow_inf_nan=False)

    @model_validator(mode="after")
    def bounds(self) -> "ColumnSpec":
        if self.kind not in ("number", "integer") and (self.minimum is not None or self.maximum is not None):
            raise ValueError("Bounds require a numeric column")
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise ValueError("minimum exceeds maximum")
        return self


class DatasetSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dataset_id: str = Field(min_length=1)
    provenance: Literal["real", "synthetic"]
    source: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    format: Literal["csv"] = "csv"
    encoding: Literal["utf-8-sig"] = "utf-8-sig"
    columns: list[ColumnSpec] = Field(min_length=1)
    primary_key: list[str] = Field(min_length=1)
    spatial_mode: Literal["none", "grid", "coordinates"] = "none"
    crs: str | None = None
    coordinate_columns: list[str] = Field(default_factory=list)
    row_column: str | None = None
    col_column: str | None = None
    timestamp_column: str | None = None
    require_complete_grid: bool = False
    missing_tokens: list[str] = Field(default_factory=lambda: [""])

    @model_validator(mode="after")
    def consistency(self) -> "DatasetSpec":
        specs = {c.name: c for c in self.columns}
        if len(specs) != len(self.columns):
            raise ValueError("Column names must be unique")
        if len(set(self.primary_key)) != len(self.primary_key):
            raise ValueError("Primary key columns must be unique")
        refs = self.primary_key + self.coordinate_columns
        refs += [c for c in (self.row_column, self.col_column, self.timestamp_column) if c is not None]
        if not set(refs) <= specs.keys():
            raise ValueError("Referenced columns must be declared")
        if any(specs[k].nullable for k in self.primary_key):
            raise ValueError("Primary key columns cannot be nullable")
        if self.timestamp_column and specs[self.timestamp_column].kind != "timestamp":
            raise ValueError("timestamp_column must have timestamp kind")
        if self.spatial_mode == "grid":
            if not self.row_column or not self.col_column or self.row_column == self.col_column:
                raise ValueError("Grid requires distinct row and column fields")
            if any(specs[k].kind != "integer" or specs[k].nullable for k in (self.row_column, self.col_column)):
                raise ValueError("Grid indices must be non-nullable integers")
        elif self.row_column or self.col_column or self.require_complete_grid:
            raise ValueError("Grid options require grid spatial mode")
        if self.spatial_mode == "coordinates":
            if not self.crs or len(set(self.coordinate_columns)) != 2:
                raise ValueError("Coordinates require a declared CRS and two distinct columns")
            if any(specs[k].kind not in ("number", "integer") or specs[k].nullable for k in self.coordinate_columns):
                raise ValueError("Coordinates must be non-nullable numeric columns")
        elif self.coordinate_columns:
            raise ValueError("Coordinate columns require coordinates spatial mode")
        return self
