from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.ai_suggestion import AISuggestionReviewStatus

if TYPE_CHECKING:
    from app.models.lead import Lead
    from app.models.user import User


class LeadAIReplySuggestion(Base):
    __tablename__ = "lead_ai_reply_suggestions"
    __table_args__ = (
        Index(
            "ix_lead_ai_reply_suggestions_lead_created_at",
            "lead_id",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lead_id: Mapped[int] = mapped_column(
        ForeignKey("leads.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    generated_text: Mapped[str] = mapped_column(Text, nullable=False)
    draft_text: Mapped[str] = mapped_column(Text, nullable=False)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(32), nullable=False)
    review_status: Mapped[AISuggestionReviewStatus] = mapped_column(
        Enum(
            AISuggestionReviewStatus,
            native_enum=False,
            length=20,
            name="ai_suggestion_review_status",
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        default=AISuggestionReviewStatus.PENDING,
        server_default=AISuggestionReviewStatus.PENDING.value,
        index=True,
    )
    reviewed_by_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    lead: Mapped[Lead] = relationship(back_populates="ai_reply_suggestions")
    reviewed_by: Mapped[Optional[User]] = relationship()
