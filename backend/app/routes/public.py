from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.lead import OPEN_LEAD_STATUSES, Lead, LeadStatus
from app.schemas.lead import LeadCreate, LeadDuplicate, LeadRead
from app.services.n8n import build_lead_created_event, send_lead_created_event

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
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> Lead | JSONResponse:
    cutoff = datetime.now(timezone.utc) - timedelta(
        days=settings.duplicate_window_days
    )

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

    lead = Lead(**payload.model_dump(), status=LeadStatus.NEW)
    db.add(lead)
    db.commit()
    db.refresh(lead)

    background_tasks.add_task(
        send_lead_created_event, build_lead_created_event(lead)
    )
    return lead
