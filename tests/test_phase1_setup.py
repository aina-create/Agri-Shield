"""Phase 1 tests: health check, risk engine rules, schema defaults, UTC, seeding."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import inspect, select

from app.core.security import generate_device_api_key, hash_password, verify_api_key, verify_password
from app.models import Alert, AlertStatus, Detection, Device, Farm, User, VerificationStatus
from database.seed import seed_database
from risk_engine import (
    config as risk_config,
    evaluate_detection,
    is_night_time,
    normalize_species,
    should_suppress_alert,
)


def test_health_endpoint(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["timezone"] == "Asia/Kolkata"
    parsed = datetime.fromisoformat(data["timestamp_utc"])
    assert parsed.tzinfo is not None
    assert parsed.utcoffset().total_seconds() == 0


def test_migrations_created_all_required_tables(test_engine):
    tables = set(inspect(test_engine).get_table_names())
    assert {"users", "farms", "devices", "detections", "alerts"}.issubset(tables)

    device_cols = {col["name"] for col in inspect(test_engine).get_columns("devices")}
    assert {"latitude", "longitude", "last_seen", "api_key_hash", "api_key_prefix"}.issubset(device_cols)

    detection_cols = {col["name"] for col in inspect(test_engine).get_columns("detections")}
    assert {
        "verified",
        "verification_status",
        "verified_at",
        "verified_by",
        "is_mock",
        "threat_level",
        "detected_at",
        "latitude",
        "longitude",
    }.issubset(detection_cols)


def test_risk_engine_day_and_night_ist_conversion():
    assert risk_config.LOCAL_TIMEZONE == "Asia/Kolkata"

    # 12:29 UTC == 17:59 IST (daytime)
    day_utc = datetime(2026, 12, 31, 12, 29, tzinfo=timezone.utc)
    assert is_night_time(day_utc) is False

    # 12:30 UTC == 18:00 IST (nighttime starts)
    night_start_utc = datetime(2026, 12, 31, 12, 30, tzinfo=timezone.utc)
    assert is_night_time(night_start_utc) is True

    # 00:29 UTC == 05:59 IST (still nighttime)
    before_dawn_utc = datetime(2026, 12, 31, 0, 29, tzinfo=timezone.utc)
    assert is_night_time(before_dawn_utc) is True

    # 00:30 UTC == 06:00 IST (daytime resumes)
    dawn_utc = datetime(2026, 12, 31, 0, 30, tzinfo=timezone.utc)
    assert is_night_time(dawn_utc) is False

    # Elephant: high day, critical night; threshold 0.50
    ev_day = evaluate_detection("Elephant", 0.50, day_utc)
    assert ev_day.species == "elephant"
    assert ev_day.threat_level == "high"
    assert ev_day.should_alert is True

    ev_day_low = evaluate_detection("elephant", 0.49, day_utc)
    assert ev_day_low.should_alert is False

    ev_night = evaluate_detection("elephant", 0.60, night_start_utc)
    assert ev_night.threat_level == "critical"
    assert ev_night.should_alert is True

    # Wild boar: high day, critical night; threshold 0.80
    boar_below = evaluate_detection("Wild_Boar", 0.79, day_utc)
    assert boar_below.species == "wild boar"
    assert boar_below.should_alert is False

    boar_night = evaluate_detection("wild boar", 0.80, night_start_utc)
    assert boar_night.threat_level == "critical"
    assert boar_night.should_alert is True

    # Monkey & deer: medium day, high night; threshold 0.80
    monkey_day = evaluate_detection("monkey", 0.85, day_utc)
    assert monkey_day.threat_level == "medium"
    assert monkey_day.should_alert is True

    deer_night = evaluate_detection("deer", 0.82, night_start_utc)
    assert deer_night.threat_level == "high"
    assert deer_night.should_alert is True

    deer_below = evaluate_detection("deer", 0.79, night_start_utc)
    assert deer_below.should_alert is False


def test_alert_cooldown_suppression_rules():
    assert should_suppress_alert(None, "medium") is False
    assert should_suppress_alert("high", "high") is True
    assert should_suppress_alert("high", "medium") is True
    assert should_suppress_alert("high", "critical") is False
    assert normalize_species("  Wild-Boar  ") == "wild boar"


def test_security_hashing_and_api_key_verification():
    pw_hash = hash_password("StrongPass123!")
    assert pw_hash != "StrongPass123!"
    assert verify_password("StrongPass123!", pw_hash) is True
    assert verify_password("WrongPass!", pw_hash) is False

    raw_key, prefix, key_hash = generate_device_api_key()
    assert raw_key.startswith(prefix)
    assert key_hash != raw_key
    assert verify_api_key(raw_key, key_hash) is True
    assert verify_api_key("ags_invalid", key_hash) is False


def test_models_defaults_and_utc_roundtrip(db_session):
    user = User(
        name="Test Farmer",
        email="utc@example.com",
        password_hash=hash_password("Password123!"),
    )
    db_session.add(user)
    db_session.flush()

    farm = Farm(
        owner_id=user.id,
        name="Test Farm",
        latitude=10.0,
        longitude=76.0,
        boundary_geojson={"type": "Polygon", "coordinates": []},
    )
    db_session.add(farm)
    db_session.flush()

    _, prefix, key_hash = generate_device_api_key()
    device = Device(
        farm_id=farm.id,
        name="Gate Cam",
        latitude=10.001,
        longitude=76.002,
        api_key_prefix=prefix,
        api_key_hash=key_hash,
    )
    db_session.add(device)
    db_session.flush()

    detected_at = datetime(2026, 12, 31, 14, 0, tzinfo=timezone.utc)
    detection = Detection(
        farm_id=farm.id,
        device_id=device.id,
        species="elephant",
        confidence=0.92,
        image_path="farm1/img.jpg",
        latitude=device.latitude,
        longitude=device.longitude,
        detected_at=detected_at,
        threat_level="critical",
        is_mock=True,
    )
    db_session.add(detection)
    db_session.flush()

    alert = Alert(
        farm_id=farm.id,
        device_id=device.id,
        detection_id=detection.id,
        species="elephant",
        threat_level="critical",
        message="Mock elephant alert",
        is_mock=True,
    )
    db_session.add(alert)
    db_session.commit()
    db_session.expire_all()

    loaded_detection = db_session.scalar(select(Detection).where(Detection.id == detection.id))
    loaded_alert = db_session.scalar(select(Alert).where(Alert.id == alert.id))

    assert loaded_detection is not None
    assert loaded_detection.verified is False
    assert loaded_detection.verification_status == VerificationStatus.PENDING.value
    assert loaded_detection.is_mock is True
    assert loaded_detection.detected_at.tzinfo is not None
    assert loaded_detection.detected_at.utcoffset().total_seconds() == 0
    assert loaded_detection.detected_at == detected_at

    assert loaded_alert is not None
    assert loaded_alert.status == AlertStatus.NEW.value


def test_seed_script_is_idempotent(db_session):
    first = seed_database(db_session)
    assert first["created_api_key"] is not None
    assert first["created_detections"] == 4
    # Elephant 0.62 (>=0.50), wild boar 0.88 (>=0.80), deer 0.91 (>=0.80) -> 3 alerts
    # Monkey 0.64 (<0.80) -> 0 alert
    assert first["created_alerts"] == 3

    second = seed_database(db_session)
    assert second["created_api_key"] is None
    assert second["created_detections"] == 0
    assert second["created_alerts"] == 0
