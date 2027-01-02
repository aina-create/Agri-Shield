"""Wildlife detection ingestion, history, private images, and farmer verification."""

from __future__ import annotations

import math
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import get_current_device, get_current_user
from app.core.time_utils import ensure_utc, utcnow
from app.core.ws_manager import alert_ws_manager
from app.models import Alert, AlertStatus, Detection, Device, Farm, User, VerificationStatus
from app.routes.alerts import serialize_alert
from app.routes.farms import get_owned_farm
from app.schemas.detection import (
    DetectionCreateResponse,
    DetectionListResponse,
    DetectionResponse,
    DetectionVerifyRequest,
)
from app.services.ai_loader import run_wildlife_detection
from app.services.storage import (
    guess_media_type,
    read_and_validate_image,
    resolve_private_image_path,
    save_private_image,
)
from risk_engine import (
    evaluate_detection,
    normalize_species,
    should_suppress_alert,
    threat_rank,
)

router = APIRouter(prefix="/api/detections", tags=["detections"])


def serialize_detection(detection: Detection) -> DetectionResponse:
    return DetectionResponse(
        id=detection.id,
        farm_id=detection.farm_id,
        device_id=detection.device_id,
        species=detection.species,
        confidence=detection.confidence,
        animal_count=detection.animal_count,
        image_url=f"/api/detections/{detection.id}/image",
        latitude=detection.latitude,
        longitude=detection.longitude,
        detected_at=detection.detected_at,
        threat_level=detection.threat_level,
        is_mock=detection.is_mock,
        verified=detection.verified,
        verification_status=detection.verification_status,
        verified_at=detection.verified_at,
        verified_by=detection.verified_by,
        created_at=detection.created_at,
    )


def get_owned_detection(db: Session, detection_id: int, user: User) -> Detection:
    detection = db.scalar(
        select(Detection)
        .join(Farm, Detection.farm_id == Farm.id)
        .where(Detection.id == detection_id, Farm.owner_id == user.id)
    )
    if detection is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Detection not found.",
        )
    return detection


def _validate_coordinates(latitude: float | None, longitude: float | None) -> None:
    if latitude is not None and not -90.0 <= latitude <= 90.0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Latitude must be between -90 and 90.",
        )
    if longitude is not None and not -180.0 <= longitude <= 180.0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Longitude must be between -180 and 180.",
        )


def _parse_detected_at(raw_value: str | None) -> datetime:
    if not raw_value:
        return utcnow()
    normalized = raw_value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="detected_at must be a valid ISO-8601 timestamp.",
        ) from exc
    utc_dt = ensure_utc(parsed)
    assert utc_dt is not None
    return utc_dt


@router.post(
    "",
    response_model=DetectionCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_detection(
    image: UploadFile = File(...),
    latitude: float | None = Form(default=None),
    longitude: float | None = Form(default=None),
    detected_at: str | None = Form(default=None),
    is_mock: bool = Form(default=False),
    species: str | None = Form(default=None),
    confidence: float | None = Form(default=None),
    animal_count: int | None = Form(default=None),
    device: Device = Depends(get_current_device),
    db: Session = Depends(get_db),
) -> DetectionCreateResponse:
    """Ingest a wildlife image from a Raspberry Pi (X-API-Key authenticated)."""
    _validate_coordinates(latitude, longitude)
    detected_at_utc = _parse_detected_at(detected_at)

    raw_bytes, ext, _mime = await read_and_validate_image(image)

    try:
        prediction = run_wildlife_detection(
            raw_bytes,
            filename=image.filename,
            species_hint=species,
            confidence_hint=confidence,
            count_hint=animal_count,
            force_mock=bool(is_mock),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    evaluation = evaluate_detection(
        prediction["species"],
        float(prediction["confidence"]),
        detected_at_utc,
    )

    # Inherit device coordinates if the Pi did not send any.
    final_lat = latitude if latitude is not None else device.latitude
    final_lon = longitude if longitude is not None else device.longitude
    final_is_mock = bool(is_mock or prediction.get("is_mock", False))

    relative_path = save_private_image(device.farm_id, raw_bytes, ext)
    settings = get_settings()

    detection = Detection(
        farm_id=device.farm_id,
        device_id=device.id,
        species=evaluation.species,
        confidence=evaluation.confidence,
        animal_count=int(prediction["animal_count"]),
        image_path=relative_path,
        latitude=final_lat,
        longitude=final_lon,
        detected_at=detected_at_utc,
        threat_level=evaluation.threat_level,
        is_mock=final_is_mock,
        verified=False,
        verification_status=VerificationStatus.PENDING.value,
    )
    device.last_seen = utcnow()

    alert_created = False
    alert_suppressed = False
    created_alert: Alert | None = None

    try:
        db.add(detection)
        db.flush()

        # Alert decision depends strictly on confidence thresholds (never `verified`).
        if evaluation.should_alert:
            cooldown_start = detected_at_utc - timedelta(minutes=settings.alert_cooldown_minutes)
            recent_alerts = db.scalars(
                select(Alert).where(
                    Alert.device_id == device.id,
                    Alert.species == evaluation.species,
                    Alert.created_at >= cooldown_start,
                    Alert.created_at <= detected_at_utc,
                )
            ).all()

            highest_recent: str | None = None
            if recent_alerts:
                highest_recent = max(
                    (item.threat_level for item in recent_alerts),
                    key=threat_rank,
                )

            if should_suppress_alert(highest_recent, evaluation.threat_level):
                alert_suppressed = True
            else:
                prefix = "[MOCK] " if final_is_mock else ""
                created_alert = Alert(
                    farm_id=device.farm_id,
                    device_id=device.id,
                    detection_id=detection.id,
                    species=evaluation.species,
                    threat_level=evaluation.threat_level,
                    status=AlertStatus.NEW.value,
                    message=(
                        f"{prefix}{evaluation.species.title()} detected "
                        f"({evaluation.confidence:.0%} confidence) at {device.name}."
                    ),
                    is_mock=final_is_mock,
                    created_at=detected_at_utc,
                )
                db.add(created_alert)
                db.flush()
                alert_created = True

        db.commit()
    except Exception:
        db.rollback()
        stored_file = resolve_private_image_path(relative_path)
        if stored_file is not None:
            stored_file.unlink(missing_ok=True)
        raise

    db.refresh(detection)

    if alert_created and created_alert is not None:
        owner_id = db.scalar(select(Farm.owner_id).where(Farm.id == device.farm_id))
        if owner_id is not None:
            db.refresh(created_alert)
            await alert_ws_manager.send_to_user(
                owner_id,
                {
                    "type": "alert.created",
                    "alert": serialize_alert(created_alert).model_dump(mode="json"),
                },
            )

    return DetectionCreateResponse(
        **serialize_detection(detection).model_dump(),
        detector=str(prediction.get("detector", "unknown")),
        alert_created=alert_created,
        alert_id=created_alert.id if created_alert is not None else None,
        alert_suppressed=alert_suppressed,
    )


@router.get("", response_model=DetectionListResponse)
def list_detections(
    farm_id: int | None = Query(default=None),
    device_id: int | None = Query(default=None),
    species: str | None = Query(default=None),
    threat_level: str | None = Query(default=None),
    verified: bool | None = Query(default=None),
    verification_status: str | None = Query(default=None),
    is_mock: bool | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DetectionListResponse:
    """List detections belonging to the authenticated farmer with filters & pagination."""
    base_stmt = (
        select(Detection)
        .join(Farm, Detection.farm_id == Farm.id)
        .where(Farm.owner_id == current_user.id)
    )

    if farm_id is not None:
        get_owned_farm(db, farm_id, current_user)
        base_stmt = base_stmt.where(Detection.farm_id == farm_id)
    if device_id is not None:
        base_stmt = base_stmt.where(Detection.device_id == device_id)
    if species:
        base_stmt = base_stmt.where(Detection.species == normalize_species(species))
    if threat_level:
        base_stmt = base_stmt.where(Detection.threat_level == threat_level.strip().lower())
    if verified is not None:
        base_stmt = base_stmt.where(Detection.verified == verified)
    if verification_status:
        base_stmt = base_stmt.where(
            Detection.verification_status == verification_status.strip().lower()
        )
    if is_mock is not None:
        base_stmt = base_stmt.where(Detection.is_mock == is_mock)
    if date_from is not None:
        base_stmt = base_stmt.where(Detection.detected_at >= ensure_utc(date_from))
    if date_to is not None:
        base_stmt = base_stmt.where(Detection.detected_at <= ensure_utc(date_to))

    count_stmt = select(func.count()).select_from(base_stmt.subquery())
    total = int(db.scalar(count_stmt) or 0)
    pages = max(1, math.ceil(total / page_size)) if total > 0 else 0

    rows = db.scalars(
        base_stmt.order_by(Detection.detected_at.desc(), Detection.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return DetectionListResponse(
        items=[serialize_detection(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


@router.get("/{detection_id}", response_model=DetectionResponse)
def get_detection(
    detection_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DetectionResponse:
    return serialize_detection(get_owned_detection(db, detection_id, current_user))


@router.get("/{detection_id}/image")
def get_detection_image(
    detection_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Serve a detection image privately — only accessible to the farm's owner."""
    detection = get_owned_detection(db, detection_id, current_user)
    image_path = resolve_private_image_path(detection.image_path)
    if image_path is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Detection image not found.",
        )

    return FileResponse(
        path=image_path,
        media_type=guess_media_type(image_path),
        headers={"Cache-Control": "private, no-store"},
    )


@router.post("/{detection_id}/verify", response_model=DetectionResponse)
def verify_detection(
    detection_id: int,
    payload: DetectionVerifyRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DetectionResponse:
    """Allow the farm owner to verify or reject a detection."""
    detection = get_owned_detection(db, detection_id, current_user)
    detection.verification_status = payload.status
    detection.verified = payload.status == VerificationStatus.VERIFIED.value
    detection.verified_at = utcnow()
    detection.verified_by = current_user.id
    db.commit()
    db.refresh(detection)
    return serialize_detection(detection)
