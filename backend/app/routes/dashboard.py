"""Dashboard summary endpoint scoped to the authenticated farmer."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.time_utils import utcnow
from app.models import Alert, AlertStatus, Detection, Device, Farm, ThreatLevel, User
from app.routes.alerts import serialize_alert
from app.routes.detections import serialize_detection
from app.routes.devices import is_device_online
from app.routes.farms import get_owned_farm
from app.schemas.insights import DashboardSummaryResponse
from risk_engine import config as risk_config, to_local_time

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummaryResponse)
def dashboard_summary(
    farm_id: int | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardSummaryResponse:
    """Return KPI counts, latest detection, and recent alerts for the farmer's farms."""
    farm_stmt = select(Farm).where(Farm.owner_id == current_user.id)
    if farm_id is not None:
        get_owned_farm(db, farm_id, current_user)
        farm_stmt = farm_stmt.where(Farm.id == farm_id)
    farms = db.scalars(farm_stmt).all()
    farm_ids = [farm.id for farm in farms]

    if not farm_ids:
        return DashboardSummaryResponse(
            timezone=risk_config.LOCAL_TIMEZONE,
            total_farms=0,
            total_devices=0,
            online_devices=0,
            offline_devices=0,
            total_detections=0,
            detections_today=0,
            verified_detections=0,
            mock_detections=0,
            active_alerts=0,
            new_alerts=0,
            critical_alerts=0,
            latest_detection=None,
            recent_alerts=[],
        )

    devices = db.scalars(select(Device).where(Device.farm_id.in_(farm_ids))).all()
    online_devices = sum(1 for d in devices if is_device_online(d))
    offline_devices = len(devices) - online_devices

    detections = db.scalars(
        select(Detection)
        .where(Detection.farm_id.in_(farm_ids))
        .order_by(Detection.detected_at.desc(), Detection.id.desc())
    ).all()

    today_ist = to_local_time(utcnow()).date()
    detections_today = sum(1 for d in detections if to_local_time(d.detected_at).date() == today_ist)
    verified_detections = sum(1 for d in detections if d.verified)
    mock_detections = sum(1 for d in detections if d.is_mock)

    alerts = db.scalars(
        select(Alert)
        .options(joinedload(Alert.farm), joinedload(Alert.device), joinedload(Alert.detection))
        .where(Alert.farm_id.in_(farm_ids))
        .order_by(Alert.created_at.desc(), Alert.id.desc())
    ).all()

    active_statuses = {AlertStatus.NEW.value, AlertStatus.ACKNOWLEDGED.value}
    active_alerts = sum(1 for a in alerts if a.status in active_statuses)
    new_alerts = sum(1 for a in alerts if a.status == AlertStatus.NEW.value)
    critical_alerts = sum(
        1
        for a in alerts
        if a.status in active_statuses and a.threat_level == ThreatLevel.CRITICAL.value
    )

    latest_detection = serialize_detection(detections[0]) if detections else None
    recent_alerts = [serialize_alert(a) for a in alerts[:5]]

    return DashboardSummaryResponse(
        timezone=risk_config.LOCAL_TIMEZONE,
        total_farms=len(farms),
        total_devices=len(devices),
        online_devices=online_devices,
        offline_devices=offline_devices,
        total_detections=len(detections),
        detections_today=detections_today,
        verified_detections=verified_detections,
        mock_detections=mock_detections,
        active_alerts=active_alerts,
        new_alerts=new_alerts,
        critical_alerts=critical_alerts,
        latest_detection=latest_detection,
        recent_alerts=recent_alerts,
    )
