"""Alert ORM model."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, UTCDateTime
from app.core.time_utils import utcnow

from .enums import AlertStatus

if TYPE_CHECKING:
    from .detection import Detection
    from .device import Device
    from .farm import Farm


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (
        Index("ix_alerts_farm_status_created", "farm_id", "status", "created_at"),
        Index("ix_alerts_device_species_created", "device_id", "species", "created_at"),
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
    detection_id: Mapped[int] = mapped_column(
        ForeignKey("detections.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    species: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    threat_level: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        default=AlertStatus.NEW.value,
        index=True,
        nullable=False,
    )
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    is_mock: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, index=True, nullable=False)
    acknowledged_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)

    farm: Mapped["Farm"] = relationship(back_populates="alerts")
    device: Mapped["Device"] = relationship(back_populates="alerts")
    detection: Mapped["Detection"] = relationship(back_populates="alert")
