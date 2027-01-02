"""Analytics endpoint grouping detections and alerts in Asia/Kolkata time."""

from __future__ import annotations

from collections import defaultdict
from datetime import timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.time_utils import utcnow
from app.models import Alert, Detection, Farm, User
from app.routes.farms import get_owned_farm
from app.schemas.insights import AnalyticsResponse, DailyStat, HourlyStat, SpeciesStat
from risk_engine import config as risk_config, to_local_time

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


def _is_night_hour(hour: int) -> bool:
    start = risk_config.NIGHT_START_HOUR
    end = risk_config.NIGHT_END_HOUR
    if start > end:
        return hour >= start or hour < end
    return start <= hour < end


@router.get("", response_model=AnalyticsResponse)
def get_analytics(
    farm_id: int | None = Query(default=None),
    days: int = Query(default=30, ge=1, le=365),
    is_mock: bool | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalyticsResponse:
    """Return detection & alert aggregations by species, hour, and day (Asia/Kolkata)."""
    farm_stmt = select(Farm.id).where(Farm.owner_id == current_user.id)
    if farm_id is not None:
        get_owned_farm(db, farm_id, current_user)
        farm_stmt = farm_stmt.where(Farm.id == farm_id)
    farm_ids = list(db.scalars(farm_stmt).all())

    cutoff_utc = utcnow() - timedelta(days=days)

    hourly_counts = [0] * 24
    species_totals: dict[str, dict[str, int]] = defaultdict(
        lambda: {"count": 0, "verified_count": 0, "mock_count": 0}
    )
    daily_detections: dict[str, int] = defaultdict(int)
    daily_alerts: dict[str, int] = defaultdict(int)

    total_detections = 0
    total_alerts = 0

    if farm_ids:
        det_stmt = select(Detection).where(
            Detection.farm_id.in_(farm_ids),
            Detection.detected_at >= cutoff_utc,
        )
        alert_stmt = select(Alert).where(
            Alert.farm_id.in_(farm_ids),
            Alert.created_at >= cutoff_utc,
        )
        if is_mock is not None:
            det_stmt = det_stmt.where(Detection.is_mock == is_mock)
            alert_stmt = alert_stmt.where(Alert.is_mock == is_mock)

        detections = db.scalars(det_stmt).all()
        alerts = db.scalars(alert_stmt).all()
        total_detections = len(detections)
        total_alerts = len(alerts)

        for det in detections:
            local_dt = to_local_time(det.detected_at)
            hourly_counts[local_dt.hour] += 1
            date_key = local_dt.date().isoformat()
            daily_detections[date_key] += 1

            bucket = species_totals[det.species]
            bucket["count"] += 1
            if det.verified:
                bucket["verified_count"] += 1
            if det.is_mock:
                bucket["mock_count"] += 1

        for alert in alerts:
            local_dt = to_local_time(alert.created_at)
            daily_alerts[local_dt.date().isoformat()] += 1

    all_dates = sorted(set(daily_detections.keys()) | set(daily_alerts.keys()))

    by_species = [
        SpeciesStat(
            species=species_name,
            count=vals["count"],
            verified_count=vals["verified_count"],
            mock_count=vals["mock_count"],
        )
        for species_name, vals in sorted(
            species_totals.items(),
            key=lambda item: (-item[1]["count"], item[0]),
        )
    ]

    by_hour = [
        HourlyStat(hour=hour, count=hourly_counts[hour], is_night=_is_night_hour(hour))
        for hour in range(24)
    ]

    by_day = [
        DailyStat(
            date=date_key,
            count=daily_detections[date_key],
            alert_count=daily_alerts[date_key],
        )
        for date_key in all_dates
    ]

    return AnalyticsResponse(
        timezone=risk_config.LOCAL_TIMEZONE,
        days=days,
        total_detections=total_detections,
        total_alerts=total_alerts,
        by_species=by_species,
        by_hour=by_hour,
        by_day=by_day,
    )
