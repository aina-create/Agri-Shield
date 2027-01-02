"""Tests for the Ultralytics YOLO detector interface and mock fallback."""

from __future__ import annotations

import io
from types import SimpleNamespace

import pytest
from PIL import Image

from app.core.config import get_settings
from app.models import Alert, Detection
from app.services import ai_loader


def _make_jpeg_bytes(size: tuple[int, int] = (64, 64), color: tuple[int, int, int] = (40, 90, 50)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color=color).save(buf, format="JPEG")
    return buf.getvalue()


class _FakeTensor:
    def __init__(self, values: list[float]):
        self._values = values

    def tolist(self) -> list[float]:
        return list(self._values)


class _FakeYOLO:
    """Minimal stand-in mimicking Ultralytics YOLO predict() output."""

    def __init__(self, names: dict[int, str], detections: list[tuple[int, float]]):
        self.names = names
        self._detections = detections

    def predict(self, source, conf: float = 0.25, verbose: bool = False):
        filtered = [(c, s) for c, s in self._detections if s >= conf]
        boxes = SimpleNamespace(
            cls=_FakeTensor([float(c) for c, _ in filtered]),
            conf=_FakeTensor([float(s) for _, s in filtered]),
        )
        return [SimpleNamespace(names=self.names, boxes=boxes)]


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
def reset_settings_and_upload(tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_detector_yolo_returns_elephant_and_is_mock_false(monkeypatch):
    module = ai_loader._load_detector_module()
    fake = _FakeYOLO(
        names={0: "person", 16: "dog", 20: "elephant"},
        detections=[(0, 0.99), (20, 0.62), (20, 0.87)],
    )
    monkeypatch.setattr(module, "_load_yolo_model", lambda model_name: fake)

    result = module.detect_wildlife(
        _make_jpeg_bytes(),
        filename="not_an_elephant.jpg",
        mode="yolo",
        model_name="yolo11n.pt",
        conf_floor=0.25,
    )
    assert result == {
        "species": "elephant",
        "confidence": 0.87,
        "animal_count": 2,
        "is_mock": False,
        "detector": "yolo11n.pt",
    }


def test_detector_yolo_never_guesses_when_no_elephant_found(monkeypatch):
    module = ai_loader._load_detector_module()
    fake = _FakeYOLO(
        names={0: "person", 16: "dog", 19: "cow"},
        detections=[(0, 0.95), (16, 0.90), (19, 0.88)],
    )
    monkeypatch.setattr(module, "_load_yolo_model", lambda model_name: fake)

    # Even if filename says "deer" or "elephant", real YOLO mode must never guess!
    result = module.detect_wildlife(
        _make_jpeg_bytes(),
        filename="elephant.jpg",
        species_hint="elephant",
        mode="yolo",
        model_name="yolo11n.pt",
        conf_floor=0.25,
    )
    assert result == {
        "species": "no target animal detected",
        "confidence": 0.0,
        "animal_count": 0,
        "is_mock": False,
        "detector": "yolo11n.pt",
    }


def test_detector_mock_mode_remains_available():
    module = ai_loader._load_detector_module()
    result = module.detect_wildlife(
        _make_jpeg_bytes(),
        filename="wild_boar.jpg",
        mode="mock",
    )
    assert result["species"] == "wild boar"
    assert result["is_mock"] is True
    assert result["detector"] == "mock-detector"


def test_identify_uses_real_mode_setting_and_reports_no_target(client, db_session, monkeypatch):
    monkeypatch.setenv("AI_DETECTOR_MODE", "yolo")
    monkeypatch.setenv("AI_MODEL_NAME", "yolo11n.pt")
    get_settings.cache_clear()

    module = ai_loader._load_detector_module()
    fake_empty = _FakeYOLO(names={0: "person", 20: "elephant"}, detections=[(0, 0.91)])
    monkeypatch.setattr(module, "_load_yolo_model", lambda model_name: fake_empty)

    headers = _register_and_login(client, "Farmer Y", "yolo@example.com")
    res = client.post(
        "/api/identify",
        headers=headers,
        files={"image": ("elephant.jpg", _make_jpeg_bytes(), "image/jpeg")},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["species"] == "no target animal detected"
    assert body["confidence"] == 0.0
    assert body["animal_count"] == 0
    assert body["threat_level"] == "none"
    assert body["meets_alert_threshold"] is False
    assert body["is_mock"] is False
    assert body["detector"] == "yolo11n.pt"
    assert db_session.query(Detection).count() == 0
    assert db_session.query(Alert).count() == 0


def test_detection_real_mode_no_elephant_creates_no_alert(client, db_session, monkeypatch):
    monkeypatch.setenv("AI_DETECTOR_MODE", "yolo")
    monkeypatch.setenv("AI_MODEL_NAME", "yolo11n.pt")
    get_settings.cache_clear()

    headers = _register_and_login(client, "Farmer Real", "real@example.com")
    farm = client.post("/api/farms", headers=headers, json={"name": "Real Farm"}).json()
    device = client.post(
        "/api/devices",
        headers=headers,
        json={"farm_id": farm["id"], "name": "Cam 1", "latitude": 10.0, "longitude": 76.0},
    ).json()

    module = ai_loader._load_detector_module()
    # First upload: no elephant -> saved, NO alert
    fake_none = _FakeYOLO(names={19: "cow", 20: "elephant"}, detections=[(19, 0.96)])
    monkeypatch.setattr(module, "_load_yolo_model", lambda model_name: fake_none)

    r_none = client.post(
        "/api/detections",
        headers={"X-API-Key": device["api_key"]},
        data={"is_mock": "false"},
        files={"image": ("scene.jpg", _make_jpeg_bytes(), "image/jpeg")},
    )
    assert r_none.status_code == 201
    assert r_none.json()["species"] == "no target animal detected"
    assert r_none.json()["is_mock"] is False
    assert r_none.json()["detector"] == "yolo11n.pt"
    assert r_none.json()["threat_level"] == "none"
    assert r_none.json()["alert_created"] is False
    assert db_session.query(Alert).count() == 0

    # Second upload: real elephant at 0.72 (>= 0.50) -> is_mock=False, alert created!
    fake_elephant = _FakeYOLO(names={20: "elephant"}, detections=[(20, 0.72)])
    monkeypatch.setattr(module, "_load_yolo_model", lambda model_name: fake_elephant)

    r_el = client.post(
        "/api/detections",
        headers={"X-API-Key": device["api_key"]},
        data={"is_mock": "false"},
        files={"image": ("photo.jpg", _make_jpeg_bytes(), "image/jpeg")},
    )
    assert r_el.status_code == 201
    assert r_el.json()["species"] == "elephant"
    assert r_el.json()["confidence"] == 0.72
    assert r_el.json()["is_mock"] is False
    assert r_el.json()["detector"] == "yolo11n.pt"
    assert r_el.json()["alert_created"] is True
    assert db_session.query(Alert).count() == 1

    # Third upload: simulator sends is_mock=true even while AI_DETECTOR_MODE=yolo -> uses mock!
    r_sim = client.post(
        "/api/detections",
        headers={"X-API-Key": device["api_key"]},
        data={"is_mock": "true", "species": "deer", "confidence": "0.92"},
        files={"image": ("sim.jpg", _make_jpeg_bytes(), "image/jpeg")},
    )
    assert r_sim.status_code == 201
    assert r_sim.json()["species"] == "deer"
    assert r_sim.json()["is_mock"] is True
    assert r_sim.json()["detector"] == "mock-detector"
