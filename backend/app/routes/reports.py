"""CSV report export endpoint with UTC and Asia/Kolkata timestamps."""

from __future__ import annotations

import csv
import io
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.time_utils import ensure_utc
from app.models import Detection, Farm, User
from app.routes.farms import get_owned_farm
from risk_engine import normalize_species, to_local_time

router = APIRouter(prefix="/api/reports", tags=["reports"])

CSV_HEADERS = [
    "detection_id",
    "detected_at_utc",
    "detected_at_ist",
    "farm_name",
    "device_name",
    "species",
    "confidence",
    "animal_count",
    "threat_level",
    "is_mock",
    "verified",
    "verification_status",
    "latitude",
    "longitude",
    "alert_status",
]


@router.get("/export")
def export_report_csv(
    farm_id: int | None = Query(default=None),
    species: str | None = Query(default=None),
    threat_level: str | None = Query(default=None),
    is_mock: bool | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Export filtered detections for the authenticated farmer as a CSV download."""
    stmt = (
        select(Detection)
        .join(Farm, Detection.farm_id == Farm.id)
        .options(
            joinedload(Detection.farm),
            joinedload(Detection.device),
            joinedload(Detection.alert),
        )
        .where(Farm.owner_id == current_user.id)
    )

    if farm_id is not None:
        get_owned_farm(db, farm_id, current_user)
        stmt = stmt.where(Detection.farm_id == farm_id)
    if species:
        stmt = stmt.where(Detection.species == normalize_species(species))
    if threat_level:
        stmt = stmt.where(Detection.threat_level == threat_level.strip().lower())
    if is_mock is not None:
        stmt = stmt.where(Detection.is_mock == is_mock)
    if date_from is not None:
        stmt = stmt.where(Detection.detected_at >= ensure_utc(date_from))
    if date_to is not None:
        stmt = stmt.where(Detection.detected_at <= ensure_utc(date_to))

    rows = db.scalars(stmt.order_by(Detection.detected_at.desc(), Detection.id.desc())).all()

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(CSV_HEADERS)

    for det in rows:
        utc_iso = det.detected_at.isoformat()
        ist_iso = to_local_time(det.detected_at).strftime("%Y-%m-%d %H:%M:%S IST")
        writer.writerow(
            [
                det.id,
                utc_iso,
                ist_iso,
                det.farm.name if det.farm is not None else "",
                det.device.name if det.device is not None else "",
                det.species,
                f"{det.confidence:.4f}",
                det.animal_count,
                det.threat_level,
                "true" if det.is_mock else "false",
                "true" if det.verified else "false",
                det.verification_status,
                "" if det.latitude is None else det.latitude,
                "" if det.longitude is None else det.longitude,
                det.alert.status if det.alert is not None else "none",
            ]
        )

    buffer.seek(0)
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="agrishield_detections_report.csv"',
            "Cache-Control": "private, no-store",
        },
    )
