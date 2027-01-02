"""Pydantic schemas for farms."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _validate_boundary_geojson(value: dict[str, Any] | None) -> dict[str, Any] | None:
    if value is None:
        return None
    geom_type = value.get("type")
    if geom_type not in {"Polygon", "MultiPolygon"}:
        raise ValueError("boundary_geojson type must be 'Polygon' or 'MultiPolygon'.")
    coords = value.get("coordinates")
    if not isinstance(coords, list) or len(coords) == 0:
        raise ValueError("boundary_geojson must include a non-empty 'coordinates' list.")
    return value


class FarmCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    boundary_geojson: dict[str, Any] | None = None

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Farm name cannot be blank.")
        return cleaned

    @field_validator("boundary_geojson")
    @classmethod
    def check_geojson(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        return _validate_boundary_geojson(value)


class FarmUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    boundary_geojson: dict[str, Any] | None = None

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Farm name cannot be blank.")
        return cleaned

    @field_validator("boundary_geojson")
    @classmethod
    def check_geojson(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        return _validate_boundary_geojson(value)


class FarmResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    owner_id: int
    name: str
    latitude: float | None
    longitude: float | None
    boundary_geojson: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime
