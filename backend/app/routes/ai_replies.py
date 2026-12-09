from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.ai_reply import LeadAIReplySuggestion
from app.models.ai_suggestion import AISuggestionReviewStatus
from app.models.lead import Lead
from app.models.user import User
from app.schemas.ai_reply import (
    LeadAIReplySuggestionAccept,
    LeadAIReplySuggestionListResponse,
    LeadAIReplySuggestionRead,
    LeadAIReplySuggestionUpdate,
)
from app.security import get_current_user
from app.services.ai_leases import (
    acquire_generation_lease,
    release_generation_lease,
)
from app.services.ai_reply import (
    AIReplyDisabled,
    AIReplyUnavailable,
    AIInvalidResponse,
    PROMPT_VERSION,
    generate_reply,
)
from app.services.outbox import utcnow

router = APIRouter(
    prefix="/api",
    tags=["AI Replies"],
    dependencies=[Depends(get_current_user)],
)


def _get_lead_or_404(db: Session, lead_id: int) -> Lead:
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lead not found",
        )
    return lead


@router.post(
    "/leads/{lead_id}/ai-reply-suggestions",
    response_model=LeadAIReplySuggestionRead,
    status_code=status.HTTP_201_CREATED,
    responses={
        status.HTTP_409_CONFLICT: {
            "description": "AI generation is already in progress for this lead."
        },
        status.HTTP_502_BAD_GATEWAY: {
            "description": "Gemini returned an invalid result."
        },
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "description": "AI reply generation is disabled or unavailable."
        },
    },
)
def generate_ai_reply_suggestion(
    lead_id: int,
    db: Session = Depends(get_db),
) -> LeadAIReplySuggestionRead:
    lead = _get_lead_or_404(db, lead_id)
    lease = acquire_generation_lease(db, lead.id)
    if lease is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="AI generation is already in progress.",
        )

    try:
        try:
            result = generate_reply(lead)
        except AIReplyDisabled:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="AI reply generation is not configured.",
            )
        except AIReplyUnavailable:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="AI reply generation is temporarily unavailable.",
            )
        except AIInvalidResponse:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="AI reply generation returned an invalid result.",
            )

        suggestion = LeadAIReplySuggestion(
            lead_id=lead.id,
            generated_text=result.draft_text,
            draft_text=result.draft_text,
            model_name=result.model_name,
            prompt_version=PROMPT_VERSION,
            review_status=AISuggestionReviewStatus.PENDING,
        )
        db.add(suggestion)
        db.commit()
        db.refresh(suggestion)
        return LeadAIReplySuggestionRead.model_validate(suggestion)
    except Exception:
        db.rollback()
        raise
    finally:
        release_generation_lease(db, lease)


@router.get(
    "/leads/{lead_id}/ai-reply-suggestions",
    response_model=LeadAIReplySuggestionListResponse,
)
def list_ai_reply_suggestions(
    lead_id: int,
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> LeadAIReplySuggestionListResponse:
    _get_lead_or_404(db, lead_id)

    total = db.execute(
        select(func.count())
        .select_from(LeadAIReplySuggestion)
        .where(LeadAIReplySuggestion.lead_id == lead_id)
    ).scalar_one()

    items = db.execute(
        select(LeadAIReplySuggestion)
        .where(LeadAIReplySuggestion.lead_id == lead_id)
        .order_by(
            LeadAIReplySuggestion.created_at.desc(),
            LeadAIReplySuggestion.id.desc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).scalars().all()

    pages = (total + page_size - 1) // page_size if total else 0
    return LeadAIReplySuggestionListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


@router.patch(
    "/ai-reply-suggestions/{suggestion_id}",
    response_model=LeadAIReplySuggestionRead,
)
def update_ai_reply_suggestion(
    suggestion_id: int,
    payload: LeadAIReplySuggestionUpdate,
    db: Session = Depends(get_db),
) -> LeadAIReplySuggestionRead:
    now = utcnow()
    result = db.execute(
        update(LeadAIReplySuggestion)
        .where(
            LeadAIReplySuggestion.id == suggestion_id,
            LeadAIReplySuggestion.review_status
            == AISuggestionReviewStatus.PENDING,
        )
        .values(draft_text=payload.draft_text, updated_at=now)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        existing = db.get(LeadAIReplySuggestion, suggestion_id)
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="AI reply suggestion not found",
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="AI reply suggestion has already been reviewed.",
        )

    db.commit()
    stored = db.get(LeadAIReplySuggestion, suggestion_id)
    if stored is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="AI reply suggestion not found",
        )
    return LeadAIReplySuggestionRead.model_validate(stored)


def _review_suggestion(
    db: Session,
    suggestion_id: int,
    new_status: AISuggestionReviewStatus,
    current_user: User,
    draft_text: Optional[str] = None,
) -> LeadAIReplySuggestionRead:
    now = utcnow()
    values = {
        "review_status": new_status,
        "reviewed_by_user_id": current_user.id,
        "reviewed_at": now,
        "updated_at": now,
    }
    if draft_text is not None:
        values["draft_text"] = draft_text

    result = db.execute(
        update(LeadAIReplySuggestion)
        .where(
            LeadAIReplySuggestion.id == suggestion_id,
            LeadAIReplySuggestion.review_status
            == AISuggestionReviewStatus.PENDING,
        )
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        existing = db.get(LeadAIReplySuggestion, suggestion_id)
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="AI reply suggestion not found",
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="AI reply suggestion has already been reviewed.",
        )

    db.commit()
    stored = db.get(LeadAIReplySuggestion, suggestion_id)
    if stored is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="AI reply suggestion not found",
        )
    return LeadAIReplySuggestionRead.model_validate(stored)


@router.post(
    "/ai-reply-suggestions/{suggestion_id}/accept",
    response_model=LeadAIReplySuggestionRead,
)
def accept_ai_reply_suggestion(
    suggestion_id: int,
    payload: Optional[LeadAIReplySuggestionAccept] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> LeadAIReplySuggestionRead:
    return _review_suggestion(
        db,
        suggestion_id,
        AISuggestionReviewStatus.ACCEPTED,
        current_user,
        draft_text=payload.draft_text if payload is not None else None,
    )


@router.post(
    "/ai-reply-suggestions/{suggestion_id}/reject",
    response_model=LeadAIReplySuggestionRead,
)
def reject_ai_reply_suggestion(
    suggestion_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> LeadAIReplySuggestionRead:
    return _review_suggestion(
        db,
        suggestion_id,
        AISuggestionReviewStatus.REJECTED,
        current_user,
    )
