"""Phase 3 tests: farms, devices, heartbeat, detections, AI mock, private images, identify."""

from __future__ import annotations

import io
from datetime import datetime, timedelta, timezone

import pytest
from PIL import Image
from sqlalchemy import select

from app.core.config import get_settings
from app.core.time_utils import utcnow
from app.models import Alert, Detection, Device, VerificationStatus


def _make_image_bytes(fmt: str = "JPEG", size: tuple[int, int] = (40, 40)) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", size, color=(30, 120, 60))
    img.save(buf, format=fmt)
    return buf.getvalue()


def _register_and_login(client, name: str, email: str, password: str = "StrongPass123!") -> dict:
    reg = client.post(
        "/api/auth/register",
        json={"name": name, "email": email, "password": password},
    )
    assert reg.status_code == 201
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    body = login.json()
    return {
        "user": body["user"],
        "headers": {"Authorization": f"Bearer {body['access_token']}"},
    }


def _create_farm_and_device(client, headers: dict, farm_name: str = "Green Farm") -> tuple[dict, dict]:
    farm_res = client.post(
        "/api/farms",
        headers=headers,
        json={
            "name": farm_name,
            "latitude": 10.0175,
            "longitude": 76.2680,
            "boundary_geojson": {
                "type": "Polygon",
                "coordinates": [
                    [
                        [76.265, 10.015],
                        [76.271, 10.015],
                        [76.271, 10.020],
                        [76.265, 10.020],
                        [76.265, 10.015],
                    ]
                ],
            },
        },
    )
    assert farm_res.status_code == 201
    farm = farm_res.json()

    device_res = client.post(
        "/api/devices",
        headers=headers,
        json={
            "farm_id": farm["id"],
            "name": "North Gate Pi",
            "latitude": 10.0195,
            "longitude": 76.2675,
        },
    )
    assert device_res.status_code == 201
    device = device_res.json()
    assert "api_key" in device
    assert "api_key_hash" not in device
    return farm, device


@pytest.fixture(autouse=True)
def isolated_upload_dir(tmp_path, monkeypatch):
    """Redirect UPLOAD_DIR to a temporary folder and use mock AI for Phase 3 logic tests."""
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("MAX_IMAGE_SIZE_MB", "1")
    monkeypatch.setenv("AI_DETECTOR_MODE", "mock")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_farmer_isolation_for_farms_devices_detections_and_images(client):
    farmer_a = _register_and_login(client, "Farmer A", "a@example.com")
    farmer_b = _register_and_login(client, "Farmer B", "b@example.com")

    farm_a, device_a = _create_farm_and_device(client, farmer_a["headers"], "Farm A")
    img_bytes = _make_image_bytes("JPEG")

    det_res = client.post(
        "/api/detections",
        headers={"X-API-Key": device_a["api_key"]},
        data={"species": "elephant", "confidence": "0.85", "is_mock": "true"},
        files={"image": ("elephant.jpg", img_bytes, "image/jpeg")},
    )
    assert det_res.status_code == 201
    det_a = det_res.json()

    # Farmer B cannot view/update Farmer A's farm
    assert client.get("/api/farms", headers=farmer_b["headers"]).json() == []
    assert client.get(f"/api/farms/{farm_a['id']}", headers=farmer_b["headers"]).status_code == 404
    assert (
        client.patch(
            f"/api/farms/{farm_a['id']}",
            headers=farmer_b["headers"],
            json={"name": "Stolen Farm"},
        ).status_code
        == 404
    )

    # Farmer B cannot create device on Farmer A's farm or view/update Farmer A's device
    assert (
        client.post(
            "/api/devices",
            headers=farmer_b["headers"],
            json={"farm_id": farm_a["id"], "name": "Rogue Pi"},
        ).status_code
        == 404
    )
    assert client.get("/api/devices", headers=farmer_b["headers"]).json() == []
    assert client.get(f"/api/devices/{device_a['id']}", headers=farmer_b["headers"]).status_code == 404
    assert (
        client.patch(
            f"/api/devices/{device_a['id']}",
            headers=farmer_b["headers"],
            json={"is_active": False},
        ).status_code
        == 404
    )

    # Farmer B cannot view, verify, or fetch image of Farmer A's detection
    assert client.get("/api/detections", headers=farmer_b["headers"]).json()["total"] == 0
    assert (
        client.get(f"/api/detections?farm_id={farm_a['id']}", headers=farmer_b["headers"]).status_code
        == 404
    )
    assert client.get(f"/api/detections/{det_a['id']}", headers=farmer_b["headers"]).status_code == 404
    assert (
        client.post(
            f"/api/detections/{det_a['id']}/verify",
            headers=farmer_b["headers"],
            json={"status": "verified"},
        ).status_code
        == 404
    )
    assert (
        client.get(f"/api/detections/{det_a['id']}/image", headers=farmer_b["headers"]).status_code
        == 404
    )
    # Unauthenticated image access is also rejected
    assert client.get(f"/api/detections/{det_a['id']}/image").status_code == 401

    # Owner CAN access the private image
    img_res = client.get(f"/api/detections/{det_a['id']}/image", headers=farmer_a["headers"])
    assert img_res.status_code == 200
    assert img_res.headers["content-type"] == "image/jpeg"
    assert img_res.content == img_bytes


def test_device_heartbeat_online_status_and_invalid_or_disabled_keys(client, db_session):
    farmer = _register_and_login(client, "Farmer H", "hb@example.com")
    _, device = _create_farm_and_device(client, farmer["headers"])

    # Never seen -> offline
    dev_initial = client.get(f"/api/devices/{device['id']}", headers=farmer["headers"]).json()
    assert dev_initial["is_online"] is False
    assert "api_key" not in dev_initial
    assert "api_key_hash" not in dev_initial

    # Missing or wrong API key rejected
    assert client.post("/api/devices/heartbeat").status_code == 401
    assert (
        client.post("/api/devices/heartbeat", headers={"X-API-Key": "ags_wrong_key_123456"}).status_code
        == 401
    )

    # Valid heartbeat flips device online
    hb = client.post(
        "/api/devices/heartbeat",
        headers={"X-API-Key": device["api_key"]},
        json={"latitude": 10.021, "longitude": 76.269},
    )
    assert hb.status_code == 200
    assert hb.json()["is_online"] is True

    # Simulate stale last_seen (> 5 min ago) -> offline
    db_device = db_session.scalar(select(Device).where(Device.id == device["id"]))
    db_device.last_seen = utcnow() - timedelta(minutes=6)
    db_session.commit()
    dev_stale = client.get(f"/api/devices/{device['id']}", headers=farmer["headers"]).json()
    assert dev_stale["is_online"] is False

    # Disable device -> both heartbeat and detections are rejected (403)
    patch = client.patch(
        f"/api/devices/{device['id']}",
        headers=farmer["headers"],
        json={"is_active": False},
    )
    assert patch.status_code == 200
    assert (
        client.post("/api/devices/heartbeat", headers={"X-API-Key": device["api_key"]}).status_code
        == 403
    )
    assert (
        client.post(
            "/api/detections",
            headers={"X-API-Key": device["api_key"]},
            data={"species": "deer", "confidence": "0.9"},
            files={"image": ("deer.jpg", _make_image_bytes(), "image/jpeg")},
        ).status_code
        == 403
    )


def test_invalid_and_oversized_images_are_rejected(client):
    farmer = _register_and_login(client, "Farmer Img", "img@example.com")
    _, device = _create_farm_and_device(client, farmer["headers"])

    # Unsupported extension
    bad_ext = client.post(
        "/api/detections",
        headers={"X-API-Key": device["api_key"]},
        files={"image": ("notes.txt", b"hello", "text/plain")},
    )
    assert bad_ext.status_code == 400

    # Disguised non-image bytes with .jpg extension
    fake_jpg = client.post(
        "/api/detections",
        headers={"X-API-Key": device["api_key"]},
        files={"image": ("fake.jpg", b"not actually a jpeg", "image/jpeg")},
    )
    assert fake_jpg.status_code == 400

    # Oversized payload (> 1 MB test limit)
    oversized = b"\xff\xd8\xff" + (b"0" * (1024 * 1024 + 50))
    too_big = client.post(
        "/api/detections",
        headers={"X-API-Key": device["api_key"]},
        files={"image": ("big.jpg", oversized, "image/jpeg")},
    )
    assert too_big.status_code == 413


def test_detection_location_fallback_mock_flag_and_verify_workflow(client, db_session):
    farmer = _register_and_login(client, "Farmer Loc", "loc@example.com")
    _, device = _create_farm_and_device(client, farmer["headers"])
    img = _make_image_bytes("PNG")

    # Omit latitude/longitude -> inherits device coordinates
    res = client.post(
        "/api/detections",
        headers={"X-API-Key": device["api_key"]},
        data={"species": "deer", "confidence": "0.91", "is_mock": "true"},
        files={"image": ("deer.png", img, "image/png")},
    )
    assert res.status_code == 201
    det = res.json()
    assert det["latitude"] == pytest.approx(10.0195)
    assert det["longitude"] == pytest.approx(76.2675)
    assert det["is_mock"] is True
    assert det["detector"] == "mock-detector"
    assert det["verified"] is False
    assert det["verification_status"] == VerificationStatus.PENDING.value
    assert det["alert_created"] is True  # threshold met even though verified is False

    # Verify -> verified=True
    verified = client.post(
        f"/api/detections/{det['id']}/verify",
        headers=farmer["headers"],
        json={"status": "verified"},
    )
    assert verified.status_code == 200
    assert verified.json()["verified"] is True
    assert verified.json()["verification_status"] == "verified"
    assert verified.json()["verified_by"] == farmer["user"]["id"]

    # Reject -> verified=False, status=rejected
    rejected = client.post(
        f"/api/detections/{det['id']}/verify",
        headers=farmer["headers"],
        json={"status": "rejected"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["verified"] is False
    assert rejected.json()["verification_status"] == "rejected"


def test_night_time_threat_uses_asia_kolkata_and_alert_cooldown_rules(client, db_session):
    farmer = _register_and_login(client, "Farmer Risk", "risk@example.com")
    _, device = _create_farm_and_device(client, farmer["headers"])
    img = _make_image_bytes("JPEG")

    # 12:28 UTC = 17:58 IST (daytime) -> elephant = high, confidence 0.55 >= 0.50 -> alert created
    t1 = datetime(2026, 12, 31, 12, 28, tzinfo=timezone.utc)
    r1 = client.post(
        "/api/detections",
        headers={"X-API-Key": device["api_key"]},
        data={
            "species": "elephant",
            "confidence": "0.55",
            "detected_at": t1.isoformat(),
            "is_mock": "true",
        },
        files={"image": ("e1.jpg", img, "image/jpeg")},
    )
    assert r1.status_code == 201
    assert r1.json()["threat_level"] == "high"
    assert r1.json()["alert_created"] is True
    assert r1.json()["alert_suppressed"] is False

    # 1 min later (12:29 UTC = 17:59 IST, still daytime high) -> suppressed, detection still saved
    t2 = datetime(2026, 12, 31, 12, 29, tzinfo=timezone.utc)
    r2 = client.post(
        "/api/detections",
        headers={"X-API-Key": device["api_key"]},
        data={
            "species": "elephant",
            "confidence": "0.90",
            "detected_at": t2.isoformat(),
            "is_mock": "true",
        },
        files={"image": ("e2.jpg", img, "image/jpeg")},
    )
    assert r2.status_code == 201
    assert r2.json()["threat_level"] == "high"
    assert r2.json()["alert_created"] is False
    assert r2.json()["alert_suppressed"] is True

    # 12:30 UTC = 18:00 IST (night starts!) -> elephant escalates high -> critical
    # Higher threat within 5 minutes MUST create a new alert!
    t3 = datetime(2026, 12, 31, 12, 30, tzinfo=timezone.utc)
    r3 = client.post(
        "/api/detections",
        headers={"X-API-Key": device["api_key"]},
        data={
            "species": "elephant",
            "confidence": "0.60",
            "detected_at": t3.isoformat(),
            "is_mock": "true",
        },
        files={"image": ("e3.jpg", img, "image/jpeg")},
    )
    assert r3.status_code == 201
    assert r3.json()["threat_level"] == "critical"
    assert r3.json()["alert_created"] is True
    assert r3.json()["alert_suppressed"] is False

    # 2 min later (still critical within 5 min) -> suppressed again
    t4 = datetime(2026, 12, 31, 12, 32, tzinfo=timezone.utc)
    r4 = client.post(
        "/api/detections",
        headers={"X-API-Key": device["api_key"]},
        data={
            "species": "elephant",
            "confidence": "0.95",
            "detected_at": t4.isoformat(),
            "is_mock": "true",
        },
        files={"image": ("e4.jpg", img, "image/jpeg")},
    )
    assert r4.status_code == 201
    assert r4.json()["alert_created"] is False
    assert r4.json()["alert_suppressed"] is True

    # 6 min after t3 (12:36 UTC) -> cooldown expired -> new alert created
    t5 = datetime(2026, 12, 31, 12, 36, tzinfo=timezone.utc)
    r5 = client.post(
        "/api/detections",
        headers={"X-API-Key": device["api_key"]},
        data={
            "species": "elephant",
            "confidence": "0.70",
            "detected_at": t5.isoformat(),
            "is_mock": "true",
        },
        files={"image": ("e5.jpg", img, "image/jpeg")},
    )
    assert r5.status_code == 201
    assert r5.json()["alert_created"] is True

    # All 5 detections saved, exactly 3 alerts created (t1 high, t3 critical, t5 critical)
    assert db_session.query(Detection).count() == 5
    assert db_session.query(Alert).count() == 3


def test_detections_filtering_and_pagination(client):
    farmer = _register_and_login(client, "Farmer Filter", "filter@example.com")
    _, device = _create_farm_and_device(client, farmer["headers"])
    img = _make_image_bytes("JPEG")

    for species, conf in [("elephant", "0.90"), ("wild boar", "0.70"), ("monkey", "0.85")]:
        res = client.post(
            "/api/detections",
            headers={"X-API-Key": device["api_key"]},
            data={"species": species, "confidence": conf, "is_mock": "true"},
            files={"image": ("sample.jpg", img, "image/jpeg")},
        )
        assert res.status_code == 201

    page1 = client.get("/api/detections?page=1&page_size=2", headers=farmer["headers"]).json()
    assert page1["total"] == 3
    assert page1["pages"] == 2
    assert len(page1["items"]) == 2

    filtered = client.get(
        "/api/detections?species=wild%20boar&is_mock=true",
        headers=farmer["headers"],
    ).json()
    assert filtered["total"] == 1
    assert filtered["items"][0]["species"] == "wild boar"


def test_identify_endpoint_creates_no_history_or_alerts(client, db_session):
    farmer = _register_and_login(client, "Farmer Id", "id@example.com")
    img = _make_image_bytes("JPEG")

    # Unauthenticated rejected
    assert (
        client.post("/api/identify", files={"image": ("elephant.jpg", img, "image/jpeg")}).status_code
        == 401
    )

    res = client.post(
        "/api/identify",
        headers=farmer["headers"],
        files={"image": ("spotted_deer.jpg", img, "image/jpeg")},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["species"] == "deer"
    assert body["is_mock"] is True
    assert body["detector"] == "mock-detector"
    assert "threat_level" in body

    assert db_session.query(Detection).count() == 0
    assert db_session.query(Alert).count() == 0
