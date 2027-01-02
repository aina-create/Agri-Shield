"""Phase 5 tests: map GeoJSON, dashboard summary, IST analytics, and CSV report export."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta, timezone

import pytest
from PIL import Image

from app.core.config import get_settings
from app.core.time_utils import utcnow
from risk_engine import to_local_time


def _make_jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), color=(35, 110, 55)).save(buf, format="JPEG")
    return buf.getvalue()


def _register_and_login(client, name: str, email: str) -> dict:
    client.post(
        "/api/auth/register",
        json={"name": name, "email": email, "password": "StrongPassword123!"},
    )
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


@pytest.fixture(autouse=True)
def mock_mode_and_tmp_uploads(tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("AI_DETECTOR_MODE", "mock")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_map_geojson_dashboard_analytics_and_csv_export(client):
    farmer_a = _register_and_login(client, "Farmer M", "map_a@example.com")
    farmer_b = _register_and_login(client, "Farmer Other", "map_b@example.com")

    farm_a = client.post(
        "/api/farms",
        headers=farmer_a,
        json={
            "name": "Riverbend Farm",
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
    ).json()

    device_a = client.post(
        "/api/devices",
        headers=farmer_a,
        json={"farm_id": farm_a["id"], "name": "East Cam", "latitude": 10.019, "longitude": 76.269},
    ).json()

    # Use a UTC timestamp where IST rolls into the next calendar day!
    # Pick yesterday at 19:00 UTC -> today 00:30 IST (hour == 0, night!)
    today_ist = to_local_time(utcnow()).date()
    midnight_ist = datetime(today_ist.year, today_ist.month, today_ist.day, 0, 30, tzinfo=to_local_time(utcnow()).tzinfo)
    t_night_utc = midnight_ist.astimezone(timezone.utc)
    t_day_utc = t_night_utc + timedelta(hours=10)  # 10:30 IST (day)

    r1 = client.post(
        "/api/detections",
        headers={"X-API-Key": device_a["api_key"]},
        data={
            "species": "elephant",
            "confidence": "0.78",
            "detected_at": t_night_utc.isoformat(),
            "is_mock": "true",
        },
        files={"image": ("e.jpg", _make_jpeg(), "image/jpeg")},
    )
    assert r1.status_code == 201
    det1_id = r1.json()["id"]

    r2 = client.post(
        "/api/detections",
        headers={"X-API-Key": device_a["api_key"]},
        data={
            "species": "monkey",
            "confidence": "0.60",  # below 0.80 -> no alert
            "detected_at": t_day_utc.isoformat(),
            "is_mock": "true",
        },
        files={"image": ("m.jpg", _make_jpeg(), "image/jpeg")},
    )
    assert r2.status_code == 201

    # Verify first detection
    assert (
        client.post(
            f"/api/detections/{det1_id}/verify",
            headers=farmer_a,
            json={"status": "verified"},
        ).status_code
        == 200
    )

    # --- Map GeoJSON ---
    map_res = client.get("/api/map", headers=farmer_a)
    assert map_res.status_code == 200
    geojson = map_res.json()
    assert geojson["type"] == "FeatureCollection"
    feature_types = [f["properties"]["feature_type"] for f in geojson["features"]]
    assert feature_types.count("farm_boundary") == 1
    assert feature_types.count("device") == 1
    assert feature_types.count("detection") == 2

    # Isolation: Farmer B sees empty FeatureCollection
    assert client.get("/api/map", headers=farmer_b).json()["features"] == []

    # --- Dashboard Summary ---
    summary = client.get("/api/dashboard/summary", headers=farmer_a).json()
    assert summary["timezone"] == "Asia/Kolkata"
    assert summary["total_farms"] == 1
    assert summary["total_devices"] == 1
    assert summary["online_devices"] == 1
    assert summary["total_detections"] == 2
    assert summary["verified_detections"] == 1
    assert summary["mock_detections"] == 2
    assert summary["active_alerts"] == 1
    assert summary["critical_alerts"] == 1  # elephant at 00:30 IST = critical
    assert summary["latest_detection"] is not None
    assert len(summary["recent_alerts"]) == 1

    # --- Analytics (IST conversion!) ---
    analytics = client.get("/api/analytics?days=30", headers=farmer_a).json()
    assert analytics["timezone"] == "Asia/Kolkata"
    assert analytics["total_detections"] == 2
    assert analytics["total_alerts"] == 1

    hour_map = {h["hour"]: h for h in analytics["by_hour"]}
    assert hour_map[0]["count"] == 1  # 00:30 IST
    assert hour_map[0]["is_night"] is True
    assert hour_map[10]["count"] == 1  # 10:30 IST
    assert hour_map[10]["is_night"] is False

    day_map = {d["date"]: d for d in analytics["by_day"]}
    assert today_ist.isoformat() in day_map
    assert day_map[today_ist.isoformat()]["count"] == 2
    assert day_map[today_ist.isoformat()]["alert_count"] == 1

    # --- CSV Export ---
    csv_res = client.get("/api/reports/export", headers=farmer_a)
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    rows = list(csv.DictReader(io.StringIO(csv_res.text)))
    assert len(rows) == 2
    assert "detected_at_ist" in rows[0]
    assert rows[0]["detected_at_ist"].endswith("IST")
    assert rows[0]["farm_name"] == "Riverbend Farm"

    # Farmer B CSV has only headers
    csv_b = list(csv.DictReader(io.StringIO(client.get("/api/reports/export", headers=farmer_b).text)))
    assert csv_b == []
