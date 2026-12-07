from __future__ import annotations

import enum
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.follow_up import FollowUp


class InboundEventStatus(str, enum.Enum):
    PROCESSED = "Processed"
    FAILED = "Failed"


class InboundEvent(Base):
    __tablename__ = "inbound_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(
        String(255), nullable=False, unique=True, index=True
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    follow_up_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("follow_ups.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status: Mapped[InboundEventStatus] = mapped_column(
        Enum(
            InboundEventStatus,
            native_enum=False,
            length=20,
            name="inbound_event_status",
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        default=InboundEventStatus.PROCESSED,
        server_default=InboundEventStatus.PROCESSED.value,
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    processed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    follow_up: Mapped[Optional[FollowUp]] = relationship()
