from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.lead import Lead, LeadStatus
from app.schemas.lead import LeadListResponse, LeadRead, LeadUpdate
from app.security import get_current_user

router = APIRouter(
    prefix="/api/leads",
    tags=["Leads"],
    dependencies=[Depends(get_current_user)],
)

SORTABLE_FIELDS = {"created_at", "updated_at", "name", "email", "status"}


@router.get("", response_model=LeadListResponse)
def list_leads(
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str | None = Query(None, max_length=100),
    status_filter: LeadStatus | None = Query(None, alias="status"),
    source: str | None = Query(None, max_length=100),
    date_from: datetime | None = Query(None),
    date_to: datetime | None = Query(None),
    sort_by: str = Query("created_at"),
    sort_dir: Literal["asc", "desc"] = Query("desc"),
) -> LeadListResponse:
    stmt = select(Lead)

    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(Lead.name.ilike(pattern), Lead.email.ilike(pattern))
        )
    if status_filter is not None:
        stmt = stmt.where(Lead.status == status_filter)
    if source:
        stmt = stmt.where(Lead.source == source)
    if date_from is not None:
        stmt = stmt.where(Lead.created_at >= date_from)
    if date_to is not None:
        stmt = stmt.where(Lead.created_at <= date_to)

    total = db.execute(
        select(func.count()).select_from(stmt.subquery())
    ).scalar_one()

    sort_column = (
        getattr(Lead, sort_by) if sort_by in SORTABLE_FIELDS else Lead.created_at
    )
    stmt = stmt.order_by(
        sort_column.asc() if sort_dir == "asc" else sort_column.desc()
    )
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)

    items = db.execute(stmt).scalars().all()
    pages = (total + page_size - 1) // page_size if total else 0

    return LeadListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


@router.get("/{lead_id}", response_model=LeadRead)
def get_lead(lead_id: int, db: Session = Depends(get_db)) -> Lead:
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lead not found",
        )
    return lead


@router.patch("/{lead_id}", response_model=LeadRead)
def update_lead(
    lead_id: int,
    payload: LeadUpdate,
    db: Session = Depends(get_db),
) -> Lead:
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lead not found",
        )

    changes = payload.model_dump(exclude_unset=True)

    new_status = changes.get("status")
    if (
        new_status is not None
        and new_status != LeadStatus.LOST
        and "lost_reason" not in changes
    ):
        changes["lost_reason"] = None

    for field, value in changes.items():
        setattr(lead, field, value)

    db.commit()
    db.refresh(lead)
    return lead


@router.delete("/{lead_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_lead(lead_id: int, db: Session = Depends(get_db)) -> None:
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lead not found",
        )
    db.delete(lead)
    db.commit()
