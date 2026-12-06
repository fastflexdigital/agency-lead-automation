from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.lead import Lead, LeadStatus
from app.schemas.lead import DailyCount, DashboardStats, SourceCount
from app.security import get_current_user

router = APIRouter(
    prefix="/api/dashboard",
    tags=["Dashboard"],
    dependencies=[Depends(get_current_user)],
)

OVER_TIME_DAYS = 30


def _coerce_date(value: object) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


@router.get("/stats", response_model=DashboardStats)
def dashboard_stats(db: Session = Depends(get_db)) -> DashboardStats:
    total_leads = db.execute(
        select(func.count()).select_from(Lead)
    ).scalar_one()

    counts = {status.value: 0 for status in LeadStatus}
    status_rows = db.execute(
        select(Lead.status, func.count()).group_by(Lead.status)
    ).all()
    for status_value, count in status_rows:
        key = (
            status_value.value
            if isinstance(status_value, LeadStatus)
            else str(status_value)
        )
        counts[key] = count

    source_rows = db.execute(
        select(func.coalesce(Lead.source, "unknown"), func.count())
        .group_by(Lead.source)
        .order_by(func.count().desc())
    ).all()

    cutoff = datetime.now(timezone.utc) - timedelta(days=OVER_TIME_DAYS)
    time_rows = db.execute(
        select(func.date(Lead.created_at), func.count())
        .where(Lead.created_at >= cutoff)
        .group_by(func.date(Lead.created_at))
        .order_by(func.date(Lead.created_at))
    ).all()

    return DashboardStats(
        total_leads=total_leads,
        new=counts.get("New", 0),
        contacted=counts.get("Contacted", 0),
        qualified=counts.get("Qualified", 0),
        converted=counts.get("Converted", 0),
        lost=counts.get("Lost", 0),
        by_source=[
            SourceCount(source=str(source), count=count)
            for source, count in source_rows
        ],
        leads_over_time=[
            DailyCount(date=_coerce_date(day), count=count)
            for day, count in time_rows
        ],
    )
