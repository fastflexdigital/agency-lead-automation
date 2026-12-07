from datetime import timedelta

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.delivery import DeliveryEventType
from app.models.follow_up import FollowUp, FollowUpStatus
from app.models.lead import OPEN_LEAD_STATUSES, Lead, LeadStatus
from app.schemas.lead import LeadCreate, LeadDuplicate, LeadRead
from app.services.n8n import build_lead_created_event
from app.services.outbox import enqueue_delivery, utcnow

router = APIRouter(prefix="/api/public", tags=["Public"])


@router.post(
    "/leads",
    response_model=LeadRead,
    status_code=status.HTTP_201_CREATED,
    responses={
        status.HTTP_409_CONFLICT: {
            "model": LeadDuplicate,
            "description": "A matching open lead already exists.",
        }
    },
)
def create_public_lead(
    payload: LeadCreate,
    db: Session = Depends(get_db),
) -> Lead | JSONResponse:
    now = utcnow()
    cutoff = now - timedelta(days=settings.duplicate_window_days)

    duplicate = db.execute(
        select(Lead)
        .where(
            or_(Lead.email == payload.email, Lead.phone == payload.phone),
            Lead.status.in_(OPEN_LEAD_STATUSES),
            Lead.created_at >= cutoff,
        )
        .limit(1)
    ).scalar_one_or_none()

    if duplicate is not None:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content=LeadDuplicate(
                detail="A matching open lead already exists.",
                existing_lead_id=duplicate.id,
            ).model_dump(),
        )

    lead = Lead(
        **payload.model_dump(),
        status=LeadStatus.NEW,
        created_at=now,
        updated_at=now,
    )
    db.add(lead)
    db.flush()

    event_id = f"lead:{lead.id}:created"
    enqueue_delivery(
        db,
        event_type=DeliveryEventType.LEAD_CREATED,
        idempotency_key=event_id,
        payload=build_lead_created_event(lead, event_id),
        lead_id=lead.id,
        now=now,
    )

    if settings.auto_follow_up_delay_hours > 0:
        due_at = now + timedelta(hours=settings.auto_follow_up_delay_hours)
        db.add(
            FollowUp(
                lead_id=lead.id,
                status=FollowUpStatus.PENDING,
                due_at=due_at,
                attempt_count=0,
                max_attempts=settings.follow_up_max_attempts,
                delivery_generation=0,
                max_delivery_generations=(
                    settings.follow_up_max_delivery_generations
                ),
                next_attempt_at=due_at,
                idempotency_key=f"lead:{lead.id}:auto-follow-up",
            )
        )

    db.commit()
    db.refresh(lead)
    return lead
