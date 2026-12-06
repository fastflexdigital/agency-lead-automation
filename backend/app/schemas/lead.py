from datetime import date, datetime
from typing import Optional

import phonenumbers
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.config import settings
from app.models.lead import LeadStatus


class LeadCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    email: EmailStr
    phone: str = Field(min_length=3, max_length=32)
    company: Optional[str] = Field(default=None, max_length=255)
    message: Optional[str] = Field(default=None, max_length=5000)
    source: Optional[str] = Field(default=None, max_length=100)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Name must not be empty")
        return value

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value: str) -> str:
        value = value.strip()
        try:
            parsed = phonenumbers.parse(value, settings.default_phone_region)
        except phonenumbers.NumberParseException as exc:
            raise ValueError("Invalid phone number") from exc
        if not phonenumbers.is_valid_number(parsed):
            raise ValueError("Invalid phone number")
        return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)

    @field_validator("company", "message", "source")
    @classmethod
    def normalize_optional_text(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        return value or None


class LeadUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    company: Optional[str] = Field(default=None, max_length=255)
    message: Optional[str] = Field(default=None, max_length=5000)
    source: Optional[str] = Field(default=None, max_length=100)
    status: Optional[LeadStatus] = None
    lost_reason: Optional[str] = Field(default=None, max_length=255)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Name must not be empty")
        return value

    @field_validator("company", "message", "source", "lost_reason")
    @classmethod
    def normalize_optional_text(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        return value or None


class LeadRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: EmailStr
    phone: str
    company: Optional[str] = None
    message: Optional[str] = None
    source: Optional[str] = None
    lost_reason: Optional[str] = None
    status: LeadStatus
    created_at: datetime
    updated_at: datetime


class LeadDuplicate(BaseModel):
    detail: str
    existing_lead_id: int


class LeadListResponse(BaseModel):
    items: list[LeadRead]
    total: int
    page: int
    page_size: int
    pages: int


class SourceCount(BaseModel):
    source: str
    count: int


class DailyCount(BaseModel):
    date: date
    count: int


class DashboardStats(BaseModel):
    total_leads: int
    new: int
    contacted: int
    qualified: int
    converted: int
    lost: int
    by_source: list[SourceCount]
    leads_over_time: list[DailyCount]
