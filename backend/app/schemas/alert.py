"""Pydantic schemas for alerts and WebSocket events."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    farm_id: int
    device_id: int
    detection_id: int
    species: str
    threat_level: str
    status: str
    message: str
    is_mock: bool
    created_at: datetime
    acknowledged_at: datetime | None
    resolved_at: datetime | None
    image_url: str
    farm_name: str | None = None
    device_name: str | None = None
    confidence: float | None = None


class AlertListResponse(BaseModel):
    items: list[AlertResponse]
    total: int
    page: int
    page_size: int
    pages: int
