from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from app.models.ai_suggestion import AISuggestionReviewStatus

MAX_REPLY_LENGTH = 2000


class LeadAIReplySuggestionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    lead_id: int
    generated_text: str
    draft_text: str
    model_name: str
    prompt_version: str
    review_status: AISuggestionReviewStatus
    reviewed_by_user_id: Optional[int] = None
    reviewed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class LeadAIReplySuggestionListResponse(BaseModel):
    items: list[LeadAIReplySuggestionRead]
    total: int
    page: int
    page_size: int
    pages: int


class LeadAIReplySuggestionUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    draft_text: str = Field(min_length=1, max_length=MAX_REPLY_LENGTH)


class LeadAIReplySuggestionAccept(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    draft_text: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=MAX_REPLY_LENGTH,
    )
