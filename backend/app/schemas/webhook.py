from datetime import datetime, timezone
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

CallbackEventType = Literal["follow_up.completed", "follow_up.failed"]
CallbackStatus = Literal["Completed", "Failed"]


class FollowUpCallback(BaseModel):
    event_id: str = Field(min_length=1, max_length=255)
    event_type: CallbackEventType
    status: CallbackStatus
    completed_at: Optional[datetime] = None
    error: Optional[str] = Field(default=None, max_length=1000)

    @field_validator("event_id")
    @classmethod
    def normalize_event_id(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("event_id must not be empty")
        return value

    @field_validator("completed_at")
    @classmethod
    def normalize_completed_at(
        cls, value: Optional[datetime]
    ) -> Optional[datetime]:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    @field_validator("error")
    @classmethod
    def normalize_error(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @model_validator(mode="after")
    def validate_outcome(self) -> "FollowUpCallback":
        expected_status = (
            "Completed"
            if self.event_type == "follow_up.completed"
            else "Failed"
        )
        if self.status != expected_status:
            raise ValueError(
                "event_type and status do not describe the same outcome"
            )
        return self


class CallbackResponse(BaseModel):
    status: str
    follow_up_id: int
