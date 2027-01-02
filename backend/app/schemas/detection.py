"""Pydantic schemas for wildlife detections and /api/identify."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class DetectionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    farm_id: int
    device_id: int
    species: str
    confidence: float
    animal_count: int
    image_url: str
    latitude: float | None
    longitude: float | None
    detected_at: datetime
    threat_level: str
    is_mock: bool
    verified: bool
    verification_status: str
    verified_at: datetime | None
    verified_by: int | None
    created_at: datetime


class DetectionCreateResponse(DetectionResponse):
    detector: str
    alert_created: bool
    alert_id: int | None = None
    alert_suppressed: bool = False


class DetectionListResponse(BaseModel):
    items: list[DetectionResponse]
    total: int
    page: int
    page_size: int
    pages: int


class DetectionVerifyRequest(BaseModel):
    status: Literal["verified", "rejected"]


class IdentifyResponse(BaseModel):
    species: str
    confidence: float
    animal_count: int
    threat_level: str
    is_night: bool
    meets_alert_threshold: bool
    is_mock: bool
    detector: str
