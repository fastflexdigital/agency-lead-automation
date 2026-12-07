from datetime import datetime

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.database import get_db
from app.models.delivery import NotificationDelivery
from app.models.follow_up import FollowUp, FollowUpStatus
from app.models.lead import Lead
from app.schemas.follow_up import (
    DeliveryRead,
    FollowUpCreate,
    FollowUpListResponse,
    FollowUpRead,
    FollowUpUpdate,
)
from app.security import get_current_user
from app.services.outbox import utcnow

router = APIRouter(
    tags=["Follow-ups"],
    dependencies=[Depends(get_current_user)],
)

EDITABLE_FOLLOW_UP_STATUSES = (FollowUpStatus.PENDING, FollowUpStatus.FAILED)


def _get_lead(db: Session, lead_id: int) -> Lead:
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lead not found",
        )
    return lead


def _get_follow_up(db: Session, follow_up_id: int) -> FollowUp:
    follow_up = db.get(FollowUp, follow_up_id)
    if follow_up is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Follow-up not found",
        )
    return follow_up


def _normalize_idempotency_key(
    idempotency_key: str | None,
) -> str | None:
    if idempotency_key is None:
        return None
    idempotency_key = idempotency_key.strip()
    if not idempotency_key:
        return None
    if len(idempotency_key) > 255:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Idempotency-Key must be 255 characters or fewer",
        )
    return idempotency_key


@router.post(
    "/api/leads/{lead_id}/follow-ups",
    response_model=FollowUpRead,
    status_code=status.HTTP_201_CREATED,
)
def create_follow_up(
    lead_id: int,
    payload: FollowUpCreate,
    response: Response,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
) -> FollowUp:
    _get_lead(db, lead_id)
    key = _normalize_idempotency_key(idempotency_key)

    if key is not None:
        existing = db.execute(
            select(FollowUp).where(FollowUp.idempotency_key == key)
        ).scalar_one_or_none()
        if existing is not None:
            if existing.lead_id != lead_id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Idempotency-Key belongs to another lead",
                )
            response.status_code = status.HTTP_200_OK
            return existing

    follow_up = FollowUp(
        lead_id=lead_id,
        status=FollowUpStatus.PENDING,
        due_at=payload.due_at,
        attempt_count=0,
        max_attempts=settings.follow_up_max_attempts,
        delivery_generation=0,
        max_delivery_generations=(
            settings.follow_up_max_delivery_generations
        ),
        next_attempt_at=payload.due_at,
        notes=payload.notes,
        idempotency_key=key,
    )
    db.add(follow_up)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if key is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Could not create follow-up",
            ) from None
        existing = db.execute(
            select(FollowUp).where(FollowUp.idempotency_key == key)
        ).scalar_one_or_none()
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Could not create follow-up",
            ) from None
        if existing.lead_id != lead_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Idempotency-Key belongs to another lead",
            ) from None
        response.status_code = status.HTTP_200_OK
        return existing

    db.refresh(follow_up)
    return follow_up


@router.get(
    "/api/leads/{lead_id}/follow-ups",
    response_model=list[FollowUpRead],
)
def list_lead_follow_ups(
    lead_id: int, db: Session = Depends(get_db)
) -> list[FollowUp]:
    _get_lead(db, lead_id)
    return list(
        db.execute(
            select(FollowUp)
            .where(FollowUp.lead_id == lead_id)
            .order_by(FollowUp.due_at.asc(), FollowUp.id.asc())
        )
        .scalars()
        .all()
    )


@router.get("/api/follow-ups", response_model=FollowUpListResponse)
def list_follow_ups(
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status_filter: FollowUpStatus | None = Query(None, alias="status"),
    lead_id: int | None = Query(None),
    due_before: datetime | None = Query(None),
    due_after: datetime | None = Query(None),
) -> FollowUpListResponse:
    stmt = select(FollowUp)

    if status_filter is not None:
        stmt = stmt.where(FollowUp.status == status_filter)
    if lead_id is not None:
        stmt = stmt.where(FollowUp.lead_id == lead_id)
    if due_before is not None:
        stmt = stmt.where(FollowUp.due_at <= due_before)
    if due_after is not None:
        stmt = stmt.where(FollowUp.due_at >= due_after)

    total = db.execute(
        select(func.count()).select_from(stmt.subquery())
    ).scalar_one()

    stmt = (
        stmt.order_by(FollowUp.due_at.asc(), FollowUp.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = db.execute(stmt).scalars().all()
    pages = (total + page_size - 1) // page_size if total else 0

    return FollowUpListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


@router.get("/api/follow-ups/{follow_up_id}", response_model=FollowUpRead)
def get_follow_up(
    follow_up_id: int, db: Session = Depends(get_db)
) -> FollowUp:
    return _get_follow_up(db, follow_up_id)


@router.get(
    "/api/follow-ups/{follow_up_id}/deliveries",
    response_model=list[DeliveryRead],
)
def list_follow_up_deliveries(
    follow_up_id: int, db: Session = Depends(get_db)
) -> list[NotificationDelivery]:
    _get_follow_up(db, follow_up_id)
    return list(
        db.execute(
            select(NotificationDelivery)
            .options(selectinload(NotificationDelivery.attempts))
            .where(NotificationDelivery.follow_up_id == follow_up_id)
            .order_by(
                NotificationDelivery.created_at.desc(),
                NotificationDelivery.id.desc(),
            )
        )
        .scalars()
        .all()
    )


@router.patch("/api/follow-ups/{follow_up_id}", response_model=FollowUpRead)
def update_follow_up(
    follow_up_id: int,
    payload: FollowUpUpdate,
    db: Session = Depends(get_db),
) -> FollowUp:
    follow_up = _get_follow_up(db, follow_up_id)
    if follow_up.status not in EDITABLE_FOLLOW_UP_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only pending or failed follow-ups can be edited",
        )

    changes = payload.model_dump(exclude_unset=True)
    if "due_at" in changes and changes["due_at"] is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="due_at cannot be null",
        )

    for field, value in changes.items():
        setattr(follow_up, field, value)

    if (
        "due_at" in changes
        and follow_up.status == FollowUpStatus.PENDING
        and changes["due_at"] is not None
    ):
        follow_up.next_attempt_at = changes["due_at"]

    db.commit()
    db.refresh(follow_up)
    return follow_up


@router.post(
    "/api/follow-ups/{follow_up_id}/cancel",
    response_model=FollowUpRead,
)
def cancel_follow_up(
    follow_up_id: int, db: Session = Depends(get_db)
) -> FollowUp:
    _get_follow_up(db, follow_up_id)
    now = utcnow()

    result = db.execute(
        update(FollowUp)
        .where(
            FollowUp.id == follow_up_id,
            FollowUp.status.in_(
                [FollowUpStatus.PENDING, FollowUpStatus.FAILED]
            ),
        )
        .values(
            status=FollowUpStatus.CANCELLED,
            cancelled_at=now,
            next_attempt_at=None,
        )
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        follow_up = _get_follow_up(db, follow_up_id)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot cancel a {follow_up.status.value} follow-up",
        )

    db.commit()
    return _get_follow_up(db, follow_up_id)


@router.post(
    "/api/follow-ups/{follow_up_id}/retry",
    response_model=FollowUpRead,
)
def retry_follow_up(
    follow_up_id: int, db: Session = Depends(get_db)
) -> FollowUp:
    _get_follow_up(db, follow_up_id)
    now = utcnow()

    result = db.execute(
        update(FollowUp)
        .where(
            FollowUp.id == follow_up_id,
            FollowUp.status == FollowUpStatus.FAILED,
        )
        .values(
            status=FollowUpStatus.PENDING,
            max_attempts=(
                FollowUp.attempt_count + settings.follow_up_max_attempts
            ),
            max_delivery_generations=(
                FollowUp.delivery_generation
                + settings.follow_up_max_delivery_generations
            ),
            next_attempt_at=now,
            completed_at=None,
            cancelled_at=None,
            failure_reason=None,
        )
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        follow_up = _get_follow_up(db, follow_up_id)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot retry a {follow_up.status.value} follow-up",
        )

    db.commit()
    return _get_follow_up(db, follow_up_id)


@router.post(
    "/api/follow-ups/{follow_up_id}/complete",
    response_model=FollowUpRead,
)
def complete_follow_up(
    follow_up_id: int, db: Session = Depends(get_db)
) -> FollowUp:
    follow_up = _get_follow_up(db, follow_up_id)
    if follow_up.status == FollowUpStatus.COMPLETED:
        return follow_up
    if follow_up.status == FollowUpStatus.CANCELLED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot complete a cancelled follow-up",
        )

    now = utcnow()
    result = db.execute(
        update(FollowUp)
        .where(
            FollowUp.id == follow_up_id,
            FollowUp.status.in_(
                [
                    FollowUpStatus.PENDING,
                    FollowUpStatus.PROCESSING,
                    FollowUpStatus.FAILED,
                ]
            ),
        )
        .values(
            status=FollowUpStatus.COMPLETED,
            completed_at=now,
            cancelled_at=None,
            next_attempt_at=None,
            failure_reason=None,
        )
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        current = _get_follow_up(db, follow_up_id)
        if current.status == FollowUpStatus.COMPLETED:
            return current
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot complete a {current.status.value} follow-up",
        )

    db.commit()
    return _get_follow_up(db, follow_up_id)
