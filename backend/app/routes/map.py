"""GeoJSON map endpoint returning farm boundaries, devices, and detections."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.time_utils import ensure_utc
from app.models import Detection, Device, Farm, User
from app.routes.devices import is_device_online
from app.routes.farms import get_owned_farm
from app.schemas.insights import GeoJSONFeature, GeoJSONFeatureCollection
from risk_engine import normalize_species

router = APIRouter(prefix="/api/map", tags=["map"])


@router.get("", response_model=GeoJSONFeatureCollection)
def get_map_geojson(
    farm_id: int | None = Query(default=None),
    species: str | None = Query(default=None),
    threat_level: str | None = Query(default=None),
    is_mock: bool | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GeoJSONFeatureCollection:
    """Return farm boundaries, devices, and detections as a GeoJSON FeatureCollection."""
    farm_stmt = select(Farm).where(Farm.owner_id == current_user.id)
    if farm_id is not None:
        get_owned_farm(db, farm_id, current_user)
        farm_stmt = farm_stmt.where(Farm.id == farm_id)
    farms = db.scalars(farm_stmt).all()
    farm_ids = [farm.id for farm in farms]

    features: list[GeoJSONFeature] = []
    for farm in farms:
        if farm.boundary_geojson:
            features.append(
                GeoJSONFeature(
                    geometry=farm.boundary_geojson,
                    properties={
                        "feature_type": "farm_boundary",
                        "farm_id": farm.id,
                        "name": farm.name,
                        "latitude": farm.latitude,
                        "longitude": farm.longitude,
                    },
                )
            )

    if not farm_ids:
        return GeoJSONFeatureCollection(features=features)

    devices = db.scalars(select(Device).where(Device.farm_id.in_(farm_ids))).all()
    for device in devices:
        if device.latitude is None or device.longitude is None:
            continue
        features.append(
            GeoJSONFeature(
                geometry={
                    "type": "Point",
                    "coordinates": [device.longitude, device.latitude],
                },
                properties={
                    "feature_type": "device",
                    "device_id": device.id,
                    "farm_id": device.farm_id,
                    "name": device.name,
                    "is_active": device.is_active,
                    "is_online": is_device_online(device),
                    "last_seen": device.last_seen.isoformat() if device.last_seen else None,
                },
            )
        )

    det_stmt = select(Detection).where(
        Detection.farm_id.in_(farm_ids),
        Detection.latitude.is_not(None),
        Detection.longitude.is_not(None),
    )
    if species:
        det_stmt = det_stmt.where(Detection.species == normalize_species(species))
    if threat_level:
        det_stmt = det_stmt.where(Detection.threat_level == threat_level.strip().lower())
    if is_mock is not None:
        det_stmt = det_stmt.where(Detection.is_mock == is_mock)
    if date_from is not None:
        det_stmt = det_stmt.where(Detection.detected_at >= ensure_utc(date_from))
    if date_to is not None:
        det_stmt = det_stmt.where(Detection.detected_at <= ensure_utc(date_to))

    detections = db.scalars(
        det_stmt.order_by(Detection.detected_at.desc(), Detection.id.desc()).limit(limit)
    ).all()
    for det in detections:
        features.append(
            GeoJSONFeature(
                geometry={
                    "type": "Point",
                    "coordinates": [det.longitude, det.latitude],
                },
                properties={
                    "feature_type": "detection",
                    "detection_id": det.id,
                    "farm_id": det.farm_id,
                    "device_id": det.device_id,
                    "species": det.species,
                    "confidence": det.confidence,
                    "animal_count": det.animal_count,
                    "threat_level": det.threat_level,
                    "is_mock": det.is_mock,
                    "verified": det.verified,
                    "verification_status": det.verification_status,
                    "detected_at": det.detected_at.isoformat(),
                    "image_url": f"/api/detections/{det.id}/image",
                },
            )
        )

    return GeoJSONFeatureCollection(features=features)
