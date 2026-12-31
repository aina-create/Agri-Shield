"""Wildlife detection ORM model."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, UTCDateTime
from app.core.time_utils import utcnow

from .enums import VerificationStatus

if TYPE_CHECKING:
    from .alert import Alert
    from .device import Device
    from .farm import Farm


class Detection(Base):
    __tablename__ = "detections"
    __table_args__ = (
        Index("ix_detections_farm_detected_at", "farm_id", "detected_at"),
        Index("ix_detections_device_species_time", "device_id", "species", "detected_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    farm_id: Mapped[int] = mapped_column(
        ForeignKey("farms.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    device_id: Mapped[int] = mapped_column(
        ForeignKey("devices.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    species: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    animal_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    image_path: Mapped[str] = mapped_column(String(500), nullable=False)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    detected_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, index=True, nullable=False)
    threat_level: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    is_mock: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Farmer review fields: verified defaults to False until a farmer confirms it.
    verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    verification_status: Mapped[str] = mapped_column(
        String(32),
        default=VerificationStatus.PENDING.value,
        nullable=False,
    )
    verified_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    verified_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)

    farm: Mapped["Farm"] = relationship(back_populates="detections")
    device: Mapped["Device"] = relationship(back_populates="detections")
    alert: Mapped["Alert | None"] = relationship(
        back_populates="detection",
        uselist=False,
        cascade="all, delete-orphan",
    )
