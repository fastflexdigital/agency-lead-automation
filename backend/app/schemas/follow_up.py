from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.delivery import (
    DeliveryAttemptStatus,
    DeliveryEventType,
    DeliveryStatus,
)
from app.models.follow_up import FollowUpStatus


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class FollowUpCreate(BaseModel):
    due_at: datetime
    notes: Optional[str] = Field(default=None, max_length=5000)

    @field_validator("due_at")
    @classmethod
    def normalize_due_at(cls, value: datetime) -> datetime:
        return _as_utc(value)

    @field_validator("notes")
    @classmethod
    def normalize_notes(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        return value or None


class FollowUpUpdate(BaseModel):
    due_at: Optional[datetime] = None
    notes: Optional[str] = Field(default=None, max_length=5000)

    @field_validator("due_at")
    @classmethod
    def normalize_due_at(cls, value: Optional[datetime]) -> Optional[datetime]:
        if value is None:
            return None
        return _as_utc(value)

    @field_validator("notes")
    @classmethod
    def normalize_notes(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        return value or None


class FollowUpRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    lead_id: int
    status: FollowUpStatus
    due_at: datetime
    attempt_count: int
    max_attempts: int
    delivery_generation: int
    max_delivery_generations: int
    next_attempt_at: Optional[datetime] = None
    last_attempt_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    cancelled_at: Optional[datetime] = None
    failure_reason: Optional[str] = None
    notes: Optional[str] = None
    idempotency_key: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class FollowUpListResponse(BaseModel):
    items: list[FollowUpRead]
    total: int
    page: int
    page_size: int
    pages: int


class DeliveryAttemptRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    attempt_number: int
    status: DeliveryAttemptStatus
    http_status: Optional[int] = None
    error: Optional[str] = None
    duration_ms: Optional[int] = None
    attempted_at: datetime


class DeliveryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_type: DeliveryEventType
    idempotency_key: str
    lead_id: Optional[int] = None
    follow_up_id: Optional[int] = None
    status: DeliveryStatus
    attempt_count: int
    max_attempts: int
    next_attempt_at: Optional[datetime] = None
    last_attempt_at: Optional[datetime] = None
    last_http_status: Optional[int] = None
    last_error: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    attempts: list[DeliveryAttemptRead] = Field(default_factory=list)
