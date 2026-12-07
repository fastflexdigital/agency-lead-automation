from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.ai_suggestion import (
    AISuggestionReviewStatus,
    LeadAISuggestion,
)
from app.models.lead import Lead
from app.models.user import User
from app.schemas.ai_suggestion import (
    LeadAISuggestionListResponse,
    LeadAISuggestionRead,
)
from app.security import get_current_user
from app.services.ai_categorization import (
    AICategorizationDisabled,
    AICategorizationUnavailable,
    AIInvalidResponse,
    PROMPT_VERSION,
    categorize_lead,
)
from app.services.ai_leases import (
    acquire_generation_lease,
    release_generation_lease,
)
from app.services.outbox import utcnow

router = APIRouter(
    prefix="/api",
    tags=["AI Suggestions"],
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
    "/leads/{lead_id}/ai-suggestions",
    response_model=LeadAISuggestionRead,
    status_code=status.HTTP_201_CREATED,
    responses={
        status.HTTP_409_CONFLICT: {
            "description": "AI generation is already in progress for this lead."
        },
        status.HTTP_502_BAD_GATEWAY: {
            "description": "Gemini returned an invalid result."
        },
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "description": "AI categorization is disabled or unavailable."
        },
    },
)
def generate_ai_suggestion(
    lead_id: int,
    db: Session = Depends(get_db),
) -> LeadAISuggestionRead:
    lead = _get_lead_or_404(db, lead_id)
    lease = acquire_generation_lease(db, lead.id)
    if lease is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="AI suggestion generation is already in progress.",
        )

    try:
        try:
            result = categorize_lead(lead)
        except AICategorizationDisabled:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="AI categorization is not configured.",
            )
        except AICategorizationUnavailable:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="AI categorization is temporarily unavailable.",
            )
        except AIInvalidResponse:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="AI categorization returned an invalid result.",
            )

        suggestion = LeadAISuggestion(
            lead_id=lead.id,
            category=result.category,
            summary=result.summary,
            model_name=result.model_name,
            prompt_version=PROMPT_VERSION,
            review_status=AISuggestionReviewStatus.PENDING,
        )
        db.add(suggestion)
        db.commit()
        db.refresh(suggestion)
        return LeadAISuggestionRead.model_validate(suggestion)
    except Exception:
        db.rollback()
        raise
    finally:
        release_generation_lease(db, lease)


@router.get(
    "/leads/{lead_id}/ai-suggestions",
    response_model=LeadAISuggestionListResponse,
)
def list_ai_suggestions(
    lead_id: int,
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> LeadAISuggestionListResponse:
    _get_lead_or_404(db, lead_id)

    total = db.execute(
        select(func.count())
        .select_from(LeadAISuggestion)
        .where(LeadAISuggestion.lead_id == lead_id)
    ).scalar_one()

    items = db.execute(
        select(LeadAISuggestion)
        .where(LeadAISuggestion.lead_id == lead_id)
        .order_by(
            LeadAISuggestion.created_at.desc(),
            LeadAISuggestion.id.desc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).scalars().all()

    pages = (total + page_size - 1) // page_size if total else 0
    return LeadAISuggestionListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


def _review_suggestion(
    db: Session,
    suggestion_id: int,
    new_status: AISuggestionReviewStatus,
    current_user: User,
) -> LeadAISuggestionRead:
    suggestion = db.get(LeadAISuggestion, suggestion_id)
    if suggestion is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="AI suggestion not found",
        )

    now = utcnow()
    result = db.execute(
        update(LeadAISuggestion)
        .where(
            LeadAISuggestion.id == suggestion_id,
            LeadAISuggestion.review_status
            == AISuggestionReviewStatus.PENDING,
        )
        .values(
            review_status=new_status,
            reviewed_by_user_id=current_user.id,
            reviewed_at=now,
            updated_at=now,
        )
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        existing = db.get(LeadAISuggestion, suggestion_id)
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="AI suggestion not found",
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="AI suggestion has already been reviewed.",
        )

    db.commit()
    db.refresh(suggestion)
    return LeadAISuggestionRead.model_validate(suggestion)


@router.post(
    "/ai-suggestions/{suggestion_id}/accept",
    response_model=LeadAISuggestionRead,
)
def accept_ai_suggestion(
    suggestion_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> LeadAISuggestionRead:
    return _review_suggestion(
        db,
        suggestion_id,
        AISuggestionReviewStatus.ACCEPTED,
        current_user,
    )


@router.post(
    "/ai-suggestions/{suggestion_id}/reject",
    response_model=LeadAISuggestionRead,
)
def reject_ai_suggestion(
    suggestion_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> LeadAISuggestionRead:
    return _review_suggestion(
        db,
        suggestion_id,
        AISuggestionReviewStatus.REJECTED,
        current_user,
    )
