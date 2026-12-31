"""Idempotent seed script for AgriShield demo data (all timestamps UTC)."""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
for path_entry in (str(REPO_ROOT), str(BACKEND_DIR)):
    if path_entry not in sys.path:
        sys.path.insert(0, path_entry)

from app.core.config import get_settings  # noqa: E402
from app.core.database import SessionLocal  # noqa: E402
from app.core.security import generate_device_api_key, hash_password  # noqa: E402
from app.core.time_utils import utcnow  # noqa: E402
from app.models import Alert, AlertStatus, Detection, Device, Farm, User, UserRole  # noqa: E402
from risk_engine import evaluate_detection  # noqa: E402

SAMPLE_BOUNDARY_GEOJSON = {
    "type": "Polygon",
    "coordinates": [
        [
            [76.2650, 10.0150],
            [76.2710, 10.0150],
            [76.2715, 10.0205],
            [76.2645, 10.0200],
            [76.2650, 10.0150],
        ]
    ],
}


def seed_database(db: Session) -> dict[str, object]:
    """Insert demo user, farm, device, and mock detections/alerts if absent."""
    settings = get_settings()
    now = utcnow()
    created_api_key: str | None = None

    user = db.scalar(select(User).where(User.email == settings.seed_demo_email))
    if user is None:
        user = User(
            name="Jane Farmer",
            email=settings.seed_demo_email,
            password_hash=hash_password(settings.seed_demo_password),
            role=UserRole.FARMER.value,
        )
        db.add(user)
        db.flush()

    farm = db.scalar(select(Farm).where(Farm.owner_id == user.id, Farm.name == "Green Valley Farm"))
    if farm is None:
        farm = Farm(
            owner_id=user.id,
            name="Green Valley Farm",
            latitude=10.0175,
            longitude=76.2680,
            boundary_geojson=SAMPLE_BOUNDARY_GEOJSON,
        )
        db.add(farm)
        db.flush()

    device = db.scalar(select(Device).where(Device.farm_id == farm.id, Device.name == "North Border Pi"))
    if device is None:
        raw_key, key_prefix, key_hash = generate_device_api_key()
        created_api_key = raw_key
        device = Device(
            farm_id=farm.id,
            name="North Border Pi",
            latitude=10.0195,
            longitude=76.2675,
            api_key_prefix=key_prefix,
            api_key_hash=key_hash,
            is_active=True,
            last_seen=now,
        )
        db.add(device)
        db.flush()

    existing_detection = db.scalar(select(Detection.id).where(Detection.farm_id == farm.id).limit(1))
    created_detections = 0
    created_alerts = 0

    if existing_detection is None:
        samples = [
            # Daytime UTC (~06:30 UTC == 12:00 IST)
            ("elephant", 0.62, 1, datetime(now.year, now.month, now.day, 6, 30, tzinfo=timezone.utc) - timedelta(days=1)),
            # Nighttime UTC (~16:30 UTC == 22:00 IST) -> escalates high -> critical
            ("wild boar", 0.88, 2, datetime(now.year, now.month, now.day, 16, 30, tzinfo=timezone.utc) - timedelta(days=1)),
            # Daytime deer >= 0.80 -> medium alert
            ("deer", 0.91, 3, datetime(now.year, now.month, now.day, 5, 15, tzinfo=timezone.utc) - timedelta(days=1)),
            # Low confidence monkey < 0.80 -> saved without alert
            ("monkey", 0.64, 2, datetime(now.year, now.month, now.day, 4, 45, tzinfo=timezone.utc) - timedelta(days=1)),
        ]
        for idx, (species, confidence, count, detected_at) in enumerate(samples, start=1):
            evaluation = evaluate_detection(species, confidence, detected_at)
            detection = Detection(
                farm_id=farm.id,
                device_id=device.id,
                species=evaluation.species,
                confidence=confidence,
                animal_count=count,
                image_path=f"seed/mock_{idx}_{evaluation.species.replace(' ', '_')}.jpg",
                latitude=device.latitude,
                longitude=device.longitude,
                detected_at=detected_at,
                threat_level=evaluation.threat_level,
                is_mock=True,
                verified=False,
            )
            db.add(detection)
            db.flush()
            created_detections += 1

            if evaluation.should_alert:
                alert = Alert(
                    farm_id=farm.id,
                    device_id=device.id,
                    detection_id=detection.id,
                    species=evaluation.species,
                    threat_level=evaluation.threat_level,
                    status=AlertStatus.NEW.value,
                    message=f"[MOCK] {evaluation.species.title()} detected ({confidence:.0%} confidence) at {device.name}.",
                    is_mock=True,
                    created_at=detected_at,
                )
                db.add(alert)
                created_alerts += 1

    db.commit()
    return {
        "user_email": user.email,
        "farm_name": farm.name,
        "device_name": device.name,
        "created_api_key": created_api_key,
        "created_detections": created_detections,
        "created_alerts": created_alerts,
    }


def main() -> None:
    db = SessionLocal()
    try:
        summary = seed_database(db)
    finally:
        db.close()

    print("Seed completed:")
    print(f"  Demo user : {summary['user_email']}")
    print(f"  Farm      : {summary['farm_name']}")
    print(f"  Device    : {summary['device_name']}")
    print(f"  New dets  : {summary['created_detections']}")
    print(f"  New alerts: {summary['created_alerts']}")
    if summary["created_api_key"]:
        print(f"  Device API key (shown once): {summary['created_api_key']}")


if __name__ == "__main__":
    main()
