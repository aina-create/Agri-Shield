"""Pure risk-evaluation logic driven by risk_engine/config.py."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from . import config

LOCAL_TZ = ZoneInfo(config.LOCAL_TIMEZONE)


@dataclass(frozen=True)
class ThreatEvaluation:
    species: str
    confidence: float
    is_night: bool
    base_threat_level: str
    threat_level: str
    threshold: float
    should_alert: bool


def normalize_species(species: str) -> str:
    """Normalize species labels such as 'Wild_Boar' or 'Elephant' -> 'wild boar'."""
    cleaned = " ".join(species.strip().lower().replace("_", " ").replace("-", " ").split())
    return cleaned


def ensure_utc(dt: datetime) -> datetime:
    """Return a timezone-aware UTC datetime."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def to_local_time(dt: datetime) -> datetime:
    """Convert a UTC (or aware) datetime to the configured local timezone."""
    return ensure_utc(dt).astimezone(LOCAL_TZ)


def is_night_time(detected_at_utc: datetime) -> bool:
    """Return True if detected_at falls within the configured local night window."""
    local_hour = to_local_time(detected_at_utc).hour
    start = config.NIGHT_START_HOUR
    end = config.NIGHT_END_HOUR
    if start > end:
        # Overnight window (e.g., 18:00 -> 06:00)
        return local_hour >= start or local_hour < end
    return start <= local_hour < end


def threat_rank(level: str) -> int:
    """Return numeric rank for comparing threat levels."""
    normalized = level.strip().lower()
    if normalized not in config.THREAT_LEVELS:
        raise ValueError(f"Unknown threat level: {level!r}")
    return config.THREAT_LEVELS.index(normalized)


def escalate_threat(level: str, steps: int = 1) -> str:
    """Increase threat level by `steps`, capped at the highest configured level."""
    idx = threat_rank(level)
    new_idx = min(idx + steps, len(config.THREAT_LEVELS) - 1)
    return config.THREAT_LEVELS[new_idx]


def calculate_threat_level(species: str, detected_at_utc: datetime) -> tuple[str, str, bool]:
    """Return (base_threat, final_threat, is_night) for a detection."""
    canonical = normalize_species(species)
    base = config.BASE_THREAT_BY_SPECIES.get(canonical, config.DEFAULT_BASE_THREAT)
    night = is_night_time(detected_at_utc)
    final = escalate_threat(base, steps=1) if night else base
    return base, final, night


def get_alert_threshold(species: str) -> float:
    """Return the minimum confidence needed to trigger an alert for `species`."""
    canonical = normalize_species(species)
    return config.ALERT_CONFIDENCE_THRESHOLDS.get(
        canonical, config.DEFAULT_CONFIDENCE_THRESHOLD
    )


def meets_alert_threshold(species: str, confidence: float) -> bool:
    """Return True if confidence meets or exceeds the species alert threshold."""
    return confidence >= get_alert_threshold(species)


def should_suppress_alert(recent_threat_level: str | None, new_threat_level: str) -> bool:
    """Return True if a recent alert within cooldown blocks creating a new one."""
    if recent_threat_level is None:
        return False
    return threat_rank(new_threat_level) <= threat_rank(recent_threat_level)


def evaluate_detection(
    species: str,
    confidence: float,
    detected_at_utc: datetime,
) -> ThreatEvaluation:
    """Evaluate a detection against all configured threat and alert rules."""
    canonical = normalize_species(species)
    night = is_night_time(detected_at_utc)

    if canonical == config.NO_TARGET_SPECIES:
        return ThreatEvaluation(
            species=config.NO_TARGET_SPECIES,
            confidence=0.0,
            is_night=night,
            base_threat_level="none",
            threat_level="none",
            threshold=0.0,
            should_alert=False,
        )

    base, final, night = calculate_threat_level(canonical, detected_at_utc)
    threshold = get_alert_threshold(canonical)
    return ThreatEvaluation(
        species=canonical,
        confidence=confidence,
        is_night=night,
        base_threat_level=base,
        threat_level=final,
        threshold=threshold,
        should_alert=confidence >= threshold,
    )
