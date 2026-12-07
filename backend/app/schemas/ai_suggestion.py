from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict

from app.models.ai_suggestion import AISuggestionReviewStatus, LeadCategory


class LeadAISuggestionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    lead_id: int
    category: LeadCategory
    summary: str
    model_name: str
    prompt_version: str
    review_status: AISuggestionReviewStatus
    reviewed_by_user_id: Optional[int] = None
    reviewed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class LeadAISuggestionListResponse(BaseModel):
    items: list[LeadAISuggestionRead]
    total: int
    page: int
    page_size: int
    pages: int
