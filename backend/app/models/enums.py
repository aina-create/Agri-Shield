"""Shared enum values stored as strings for clean Alembic/Postgres portability."""

from __future__ import annotations

from enum import StrEnum


class UserRole(StrEnum):
    FARMER = "farmer"
    ADMIN = "admin"


class AlertStatus(StrEnum):
    NEW = "new"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"


class ThreatLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class VerificationStatus(StrEnum):
    PENDING = "pending"
    VERIFIED = "verified"
    REJECTED = "rejected"
