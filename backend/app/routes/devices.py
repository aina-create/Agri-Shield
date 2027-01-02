"""IoT device CRUD and Raspberry Pi heartbeat routes."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import get_current_device, get_current_user
from app.core.security import generate_device_api_key
from app.core.time_utils import ensure_utc, utcnow
from app.models import Device, Farm, User
from app.routes.farms import get_owned_farm
from app.schemas.device import (
    DeviceCreate,
    DeviceCreateResponse,
    DeviceResponse,
    DeviceUpdate,
    HeartbeatRequest,
    HeartbeatResponse,
)

router = APIRouter(prefix="/api/devices", tags=["devices"])


def is_device_online(device: Device) -> bool:
    """Return True if the device sent a heartbeat or detection within 5 minutes."""
    if not device.last_seen:
        return False
    settings = get_settings()
    last_seen_utc = ensure_utc(device.last_seen)
    assert last_seen_utc is not None
    cutoff = utcnow() - timedelta(minutes=settings.device_offline_after_minutes)
    return last_seen_utc >= cutoff


def serialize_device(device: Device) -> DeviceResponse:
    return DeviceResponse(
        id=device.id,
        farm_id=device.farm_id,
        name=device.name,
        latitude=device.latitude,
        longitude=device.longitude,
        api_key_prefix=device.api_key_prefix,
        is_active=device.is_active,
        last_seen=device.last_seen,
        is_online=is_device_online(device),
        created_at=device.created_at,
        updated_at=device.updated_at,
    )


def get_owned_device(db: Session, device_id: int, user: User) -> Device:
    device = db.scalar(
        select(Device)
        .join(Farm, Device.farm_id == Farm.id)
        .where(Device.id == device_id, Farm.owner_id == user.id)
    )
    if device is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Device not found.",
        )
    return device


@router.post("/heartbeat", response_model=HeartbeatResponse)
def device_heartbeat(
    payload: HeartbeatRequest | None = None,
    device: Device = Depends(get_current_device),
    db: Session = Depends(get_db),
) -> HeartbeatResponse:
    """Record a Raspberry Pi heartbeat (called every minute by the device)."""
    now = utcnow()
    device.last_seen = now
    if payload is not None:
        if payload.latitude is not None:
            device.latitude = payload.latitude
        if payload.longitude is not None:
            device.longitude = payload.longitude
    db.commit()
    db.refresh(device)
    return HeartbeatResponse(
        status="ok",
        device_id=device.id,
        farm_id=device.farm_id,
        last_seen=device.last_seen or now,
        is_online=True,
    )


@router.post("", response_model=DeviceCreateResponse, status_code=status.HTTP_201_CREATED)
def create_device(
    payload: DeviceCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DeviceCreateResponse:
    farm = get_owned_farm(db, payload.farm_id, current_user)
    raw_key, key_prefix, key_hash = generate_device_api_key()
    device = Device(
        farm_id=farm.id,
        name=payload.name,
        latitude=payload.latitude,
        longitude=payload.longitude,
        api_key_prefix=key_prefix,
        api_key_hash=key_hash,
        is_active=True,
        last_seen=None,
    )
    db.add(device)
    db.commit()
    db.refresh(device)

    base = serialize_device(device)
    return DeviceCreateResponse(**base.model_dump(), api_key=raw_key)


@router.get("", response_model=list[DeviceResponse])
def list_devices(
    farm_id: int | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DeviceResponse]:
    stmt = (
        select(Device)
        .join(Farm, Device.farm_id == Farm.id)
        .where(Farm.owner_id == current_user.id)
        .order_by(Device.created_at.desc(), Device.id.desc())
    )
    if farm_id is not None:
        # Ensure user owns the requested farm filter.
        get_owned_farm(db, farm_id, current_user)
        stmt = stmt.where(Device.farm_id == farm_id)

    devices = db.scalars(stmt).all()
    return [serialize_device(device) for device in devices]


@router.get("/{device_id}", response_model=DeviceResponse)
def get_device(
    device_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DeviceResponse:
    return serialize_device(get_owned_device(db, device_id, current_user))


@router.patch("/{device_id}", response_model=DeviceResponse)
def update_device(
    device_id: int,
    payload: DeviceUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DeviceResponse:
    device = get_owned_device(db, device_id, current_user)
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(device, field, value)
    db.commit()
    db.refresh(device)
    return serialize_device(device)
