"""Application settings loaded from environment / .env file."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AgriShield API"
    app_env: str = "development"
    app_timezone: str = "Asia/Kolkata"

    database_url: str = (
        "postgresql+psycopg://agrishield:change_me_postgres_password@localhost:5432/agrishield"
    )
    test_database_url: str | None = None

    secret_key: str = "dev-only-override-in-env"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    upload_dir: str = str(REPO_ROOT / "uploads")
    max_image_size_mb: int = 5

    device_offline_after_minutes: int = 5
    alert_cooldown_minutes: int = 5

    # AI detector settings: "yolo" (real Ultralytics COCO model) or "mock"
    ai_detector_mode: str = "yolo"
    ai_model_name: str = "yolo11n.pt"
    ai_confidence_floor: float = 0.25

    seed_demo_email: str = "farmer@agrishield.local"
    seed_demo_password: str = "DemoPassword123!"

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def max_image_size_bytes(self) -> int:
        return self.max_image_size_mb * 1024 * 1024

    @property
    def upload_path(self) -> Path:
        path = Path(self.upload_dir)
        if not path.is_absolute():
            path = REPO_ROOT / path
        return path


@lru_cache
def get_settings() -> Settings:
    return Settings()
