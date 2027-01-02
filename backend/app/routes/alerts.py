"""Alert management routes and JWT-authenticated live WebSocket."""

from __future__ import annotations

import math

import jwt
from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.security import decode_access_token
from app.core.time_utils import utcnow
from app.core.ws_manager import alert_ws_manager
from app.models import Alert, AlertStatus, Farm, User
from app.routes.farms import get_owned_farm
from app.schemas.alert import AlertListResponse, AlertResponse
from risk_engine import normalize_species

router = APIRouter(tags=["alerts"])


def serialize_alert(alert: Alert) -> AlertResponse:
    return AlertResponse(
        id=alert.id,
        farm_id=alert.farm_id,
        device_id=alert.device_id,
        detection_id=alert.detection_id,
        species=alert.species,
        threat_level=alert.threat_level,
        status=alert.status,
        message=alert.message,
        is_mock=alert.is_mock,
        created_at=alert.created_at,
        acknowledged_at=alert.acknowledged_at,
        resolved_at=alert.resolved_at,
        image_url=f"/api/detections/{alert.detection_id}/image",
        farm_name=alert.farm.name if alert.farm is not None else None,
        device_name=alert.device.name if alert.device is not None else None,
        confidence=alert.detection.confidence if alert.detection is not None else None,
    )


def _get_owned_alert(db: Session, alert_id: int, user: User) -> Alert:
    alert = db.scalar(
        select(Alert)
        .join(Farm, Alert.farm_id == Farm.id)
        .options(joinedload(Alert.farm), joinedload(Alert.device), joinedload(Alert.detection))
        .where(Alert.id == alert_id, Farm.owner_id == user.id)
    )
    if alert is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Alert not found.",
        )
    return alert


@router.get("/api/alerts", response_model=AlertListResponse)
def list_alerts(
    farm_id: int | None = Query(default=None),
    alert_status: str | None = Query(default=None, alias="status"),
    threat_level: str | None = Query(default=None),
    species: str | None = Query(default=None),
    is_mock: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlertListResponse:
    """List alerts scoped strictly to the authenticated farmer's farms."""
    base_stmt = (
        select(Alert)
        .join(Farm, Alert.farm_id == Farm.id)
        .where(Farm.owner_id == current_user.id)
    )

    if farm_id is not None:
        get_owned_farm(db, farm_id, current_user)
        base_stmt = base_stmt.where(Alert.farm_id == farm_id)
    if alert_status:
        base_stmt = base_stmt.where(Alert.status == alert_status.strip().lower())
    if threat_level:
        base_stmt = base_stmt.where(Alert.threat_level == threat_level.strip().lower())
    if species:
        base_stmt = base_stmt.where(Alert.species == normalize_species(species))
    if is_mock is not None:
        base_stmt = base_stmt.where(Alert.is_mock == is_mock)

    count_stmt = select(func.count()).select_from(base_stmt.subquery())
    total = int(db.scalar(count_stmt) or 0)
    pages = max(1, math.ceil(total / page_size)) if total > 0 else 0

    rows = db.scalars(
        base_stmt.options(
            joinedload(Alert.farm),
            joinedload(Alert.device),
            joinedload(Alert.detection),
        )
        .order_by(Alert.created_at.desc(), Alert.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return AlertListResponse(
        items=[serialize_alert(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


@router.get("/api/alerts/{alert_id}", response_model=AlertResponse)
def get_alert(
    alert_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlertResponse:
    return serialize_alert(_get_owned_alert(db, alert_id, current_user))


@router.post("/api/alerts/{alert_id}/acknowledge", response_model=AlertResponse)
async def acknowledge_alert(
    alert_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlertResponse:
    """Move a new alert into 'acknowledged' status."""
    alert = _get_owned_alert(db, alert_id, current_user)
    if alert.status == AlertStatus.RESOLVED.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot acknowledge an alert that is already resolved.",
        )

    if alert.status == AlertStatus.NEW.value:
        alert.status = AlertStatus.ACKNOWLEDGED.value
        alert.acknowledged_at = utcnow()
        db.commit()
        db.refresh(alert)

    payload = serialize_alert(alert)
    await alert_ws_manager.send_to_user(
        current_user.id,
        {"type": "alert.updated", "alert": payload.model_dump(mode="json")},
    )
    return payload


@router.post("/api/alerts/{alert_id}/resolve", response_model=AlertResponse)
async def resolve_alert(
    alert_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlertResponse:
    """Move a new or acknowledged alert into 'resolved' status."""
    alert = _get_owned_alert(db, alert_id, current_user)
    if alert.status != AlertStatus.RESOLVED.value:
        now = utcnow()
        if alert.acknowledged_at is None:
            alert.acknowledged_at = now
        alert.status = AlertStatus.RESOLVED.value
        alert.resolved_at = now
        db.commit()
        db.refresh(alert)

    payload = serialize_alert(alert)
    await alert_ws_manager.send_to_user(
        current_user.id,
        {"type": "alert.updated", "alert": payload.model_dump(mode="json")},
    )
    return payload


@router.websocket("/api/ws/alerts")
async def alerts_websocket(
    websocket: WebSocket,
    token: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> None:
    """Live per-farmer WebSocket feed for newly created and updated alerts."""
    if not token:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Missing token")
        return

    try:
        payload = decode_access_token(token)
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, TypeError, ValueError):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid token")
        return

    user = db.scalar(select(User).where(User.id == user_id))
    if user is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="User not found")
        return

    await alert_ws_manager.connect(user.id, websocket)
    try:
        await websocket.send_json({"type": "connected", "user_id": user.id})
        while True:
            message = await websocket.receive_text()
            if message.strip().lower() == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        pass
    finally:
        await alert_ws_manager.disconnect(user.id, websocket)
