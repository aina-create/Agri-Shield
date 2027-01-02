"""Pydantic schemas for map GeoJSON, dashboard summary, and analytics."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from app.schemas.alert import AlertResponse
from app.schemas.detection import DetectionResponse


class GeoJSONFeature(BaseModel):
    type: str = "Feature"
    geometry: dict[str, Any]
    properties: dict[str, Any]


class GeoJSONFeatureCollection(BaseModel):
    type: str = "FeatureCollection"
    features: list[GeoJSONFeature]


class DashboardSummaryResponse(BaseModel):
    timezone: str
    total_farms: int
    total_devices: int
    online_devices: int
    offline_devices: int
    total_detections: int
    detections_today: int
    verified_detections: int
    mock_detections: int
    active_alerts: int
    new_alerts: int
    critical_alerts: int
    latest_detection: DetectionResponse | None
    recent_alerts: list[AlertResponse]


class SpeciesStat(BaseModel):
    species: str
    count: int
    verified_count: int
    mock_count: int


class HourlyStat(BaseModel):
    hour: int
    count: int
    is_night: bool


class DailyStat(BaseModel):
    date: str
    count: int
    alert_count: int


class AnalyticsResponse(BaseModel):
    timezone: str
    days: int
    total_detections: int
    total_alerts: int
    by_species: list[SpeciesStat]
    by_hour: list[HourlyStat]
    by_day: list[DailyStat]
