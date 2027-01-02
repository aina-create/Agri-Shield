"""Pydantic schemas for IoT devices and heartbeats."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DeviceCreate(BaseModel):
    farm_id: int
    name: str = Field(..., min_length=1, max_length=120)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Device name cannot be blank.")
        return cleaned


class DeviceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Device name cannot be blank.")
        return cleaned


class DeviceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    farm_id: int
    name: str
    latitude: float | None
    longitude: float | None
    api_key_prefix: str
    is_active: bool
    last_seen: datetime | None
    is_online: bool
    created_at: datetime
    updated_at: datetime


class DeviceCreateResponse(DeviceResponse):
    """Includes the plaintext API key ONCE at creation time."""

    api_key: str


class HeartbeatRequest(BaseModel):
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)


class HeartbeatResponse(BaseModel):
    status: str = "ok"
    device_id: int
    farm_id: int
    last_seen: datetime
    is_online: bool = True
