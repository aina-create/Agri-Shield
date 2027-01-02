"""Phase 4 tests: alerts list, acknowledge/resolve lifecycle, isolation, and WebSocket."""

from __future__ import annotations

import io
from datetime import datetime, timedelta, timezone

import pytest
from PIL import Image
from starlette.websockets import WebSocketDisconnect

from app.core.config import get_settings


def _make_jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), color=(40, 100, 60)).save(buf, format="JPEG")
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
    body = login.json()
    return {
        "user": body["user"],
        "token": body["access_token"],
        "headers": {"Authorization": f"Bearer {body['access_token']}"},
    }


def _create_farm_and_device(client, headers: dict, name: str = "Farm") -> tuple[dict, dict]:
    farm = client.post(
        "/api/farms",
        headers=headers,
        json={"name": name, "latitude": 10.0, "longitude": 76.0},
    ).json()
    device = client.post(
        "/api/devices",
        headers=headers,
        json={"farm_id": farm["id"], "name": f"{name} Pi", "latitude": 10.01, "longitude": 76.01},
    ).json()
    return farm, device


@pytest.fixture(autouse=True)
def mock_mode_and_tmp_uploads(tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("AI_DETECTOR_MODE", "mock")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_alerts_list_acknowledge_resolve_and_isolation(client):
    farmer_a = _register_and_login(client, "Farmer A", "alert_a@example.com")
    farmer_b = _register_and_login(client, "Farmer B", "alert_b@example.com")
    _, device_a = _create_farm_and_device(client, farmer_a["headers"], "Farm A")

    det_res = client.post(
        "/api/detections",
        headers={"X-API-Key": device_a["api_key"]},
        data={"species": "elephant", "confidence": "0.88", "is_mock": "true"},
        files={"image": ("el.jpg", _make_jpeg(), "image/jpeg")},
    )
    assert det_res.status_code == 201
    alert_id = det_res.json()["alert_id"]
    assert alert_id is not None

    # Farmer A sees 1 new alert; Farmer B sees 0 and cannot access/modify Farmer A's alert
    list_a = client.get("/api/alerts?status=new", headers=farmer_a["headers"]).json()
    assert list_a["total"] == 1
    assert list_a["items"][0]["id"] == alert_id
    assert list_a["items"][0]["is_mock"] is True

    assert client.get("/api/alerts", headers=farmer_b["headers"]).json()["total"] == 0
    assert client.get(f"/api/alerts/{alert_id}", headers=farmer_b["headers"]).status_code == 404
    assert (
        client.post(f"/api/alerts/{alert_id}/acknowledge", headers=farmer_b["headers"]).status_code
        == 404
    )
    assert (
        client.post(f"/api/alerts/{alert_id}/resolve", headers=farmer_b["headers"]).status_code
        == 404
    )

    # Acknowledge -> status becomes acknowledged
    ack = client.post(f"/api/alerts/{alert_id}/acknowledge", headers=farmer_a["headers"])
    assert ack.status_code == 200
    assert ack.json()["status"] == "acknowledged"
    assert ack.json()["acknowledged_at"] is not None

    # Resolve -> status becomes resolved
    res = client.post(f"/api/alerts/{alert_id}/resolve", headers=farmer_a["headers"])
    assert res.status_code == 200
    assert res.json()["status"] == "resolved"
    assert res.json()["resolved_at"] is not None

    # Cannot move resolved alert back to acknowledged
    ack_again = client.post(f"/api/alerts/{alert_id}/acknowledge", headers=farmer_a["headers"])
    assert ack_again.status_code == 409


def test_websocket_rejects_missing_or_invalid_token(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/ws/alerts"):
            pass

    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/ws/alerts?token=invalid.jwt.token"):
            pass


def test_websocket_pushes_alerts_only_to_farm_owner(client):
    farmer_a = _register_and_login(client, "Farmer WSA", "wsa@example.com")
    farmer_b = _register_and_login(client, "Farmer WSB", "wsb@example.com")
    _, device_a = _create_farm_and_device(client, farmer_a["headers"], "WS Farm A")

    t1 = datetime(2027, 1, 2, 6, 0, tzinfo=timezone.utc)
    with client.websocket_connect(f"/api/ws/alerts?token={farmer_a['token']}") as ws_a:
        hello_a = ws_a.receive_json()
        assert hello_a["type"] == "connected"
        assert hello_a["user_id"] == farmer_a["user"]["id"]

        with client.websocket_connect(f"/api/ws/alerts?token={farmer_b['token']}") as ws_b:
            hello_b = ws_b.receive_json()
            assert hello_b["type"] == "connected"

            # Trigger new elephant alert for Farmer A
            det = client.post(
                "/api/detections",
                headers={"X-API-Key": device_a["api_key"]},
                data={
                    "species": "elephant",
                    "confidence": "0.91",
                    "detected_at": t1.isoformat(),
                    "is_mock": "true",
                },
                files={"image": ("el.jpg", _make_jpeg(), "image/jpeg")},
            )
            assert det.status_code == 201
            assert det.json()["alert_created"] is True

            event_a = ws_a.receive_json()
            assert event_a["type"] == "alert.created"
            assert event_a["alert"]["species"] == "elephant"
            assert event_a["alert"]["farm_id"] == device_a["farm_id"]

            # Farmer B ping gets pong directly (no leaked alert.created frame before it!)
            ws_b.send_text("ping")
            assert ws_b.receive_json() == {"type": "pong"}

            # Duplicate alert within 5 minutes is suppressed -> no new alert event for Farmer A
            det_dup = client.post(
                "/api/detections",
                headers={"X-API-Key": device_a["api_key"]},
                data={
                    "species": "elephant",
                    "confidence": "0.92",
                    "detected_at": (t1 + timedelta(minutes=1)).isoformat(),
                    "is_mock": "true",
                },
                files={"image": ("el2.jpg", _make_jpeg(), "image/jpeg")},
            )
            assert det_dup.status_code == 201
            assert det_dup.json()["alert_suppressed"] is True

            ws_a.send_text("ping")
            assert ws_a.receive_json() == {"type": "pong"}
