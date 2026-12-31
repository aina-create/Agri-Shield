"""UTC timestamp helpers and Asia/Kolkata conversion."""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from risk_engine import config as risk_config


def utcnow() -> datetime:
    """Return the current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime | None) -> datetime | None:
    """Ensure any datetime is timezone-aware in UTC."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def to_local(dt: datetime, tz_name: str = risk_config.LOCAL_TIMEZONE) -> datetime:
    """Convert a UTC (or aware) datetime into the given local timezone."""
    aware = ensure_utc(dt)
    assert aware is not None
    return aware.astimezone(ZoneInfo(tz_name))
