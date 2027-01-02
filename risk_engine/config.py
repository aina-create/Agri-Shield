"""Editable threat-level rules for AgriShield.

Change species threat levels, confidence thresholds, night hours, or cooldown
timings here without editing backend route code.
"""

from __future__ import annotations

# All stored timestamps are UTC. Convert to this timezone for night rules,
# analytics grouping, and CSV reports.
LOCAL_TIMEZONE = "Asia/Kolkata"

# Night window in local time (24-hour clock): 18:00 inclusive to 06:00 exclusive.
NIGHT_START_HOUR = 18
NIGHT_END_HOUR = 6

# Ordered from lowest to highest severity.
THREAT_LEVELS: tuple[str, ...] = ("none", "low", "medium", "high", "critical")

# Label returned when the real detector finds no supported target animal.
NO_TARGET_SPECIES = "no target animal detected"

# Supported wildlife species (canonical lowercase labels).
SUPPORTED_SPECIES: tuple[str, ...] = ("elephant", "wild boar", "monkey", "deer")

# Base daytime threat level for each species.
BASE_THREAT_BY_SPECIES: dict[str, str] = {
    "elephant": "high",
    "wild boar": "high",
    "monkey": "medium",
    "deer": "medium",
}

# Fallback base threat if an unknown species ever enters the pipeline.
DEFAULT_BASE_THREAT = "medium"

# Minimum AI confidence required to create an alert.
# Below this threshold, the detection is still saved without creating an alert.
ALERT_CONFIDENCE_THRESHOLDS: dict[str, float] = {
    "elephant": 0.50,
    "wild boar": 0.80,
    "monkey": 0.80,
    "deer": 0.80,
}
DEFAULT_CONFIDENCE_THRESHOLD = 0.80

# Alert spam prevention: skip creating a new alert for the same device + species
# within this window unless the new threat level is strictly higher.
ALERT_COOLDOWN_MINUTES = 5

# A device is shown as offline if its last heartbeat/detection is older than this.
DEVICE_OFFLINE_AFTER_MINUTES = 5
