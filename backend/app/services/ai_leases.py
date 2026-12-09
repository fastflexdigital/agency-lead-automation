from dataclasses import dataclass
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import delete, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.models.ai_suggestion import LeadAIGenerationLock
from app.services.outbox import utcnow


@dataclass(frozen=True)
class GenerationLease:
    lead_id: int
    token: str


def acquire_generation_lease(
    db: Session, lead_id: int
) -> GenerationLease | None:
    token = uuid4().hex
    now = utcnow()
    lease_seconds = max(
        settings.gemini_generation_lock_seconds,
        int(settings.gemini_timeout_seconds) + 5,
    )
    expires_at = now + timedelta(seconds=lease_seconds)

    result = db.execute(
        update(LeadAIGenerationLock)
        .where(
            LeadAIGenerationLock.lead_id == lead_id,
            LeadAIGenerationLock.expires_at < now,
        )
        .values(
            lease_token=token,
            expires_at=expires_at,
            updated_at=now,
        )
        .execution_options(synchronize_session=False)
    )
    if result.rowcount == 1:
        db.commit()
        return GenerationLease(lead_id=lead_id, token=token)

    db.rollback()
    lock = LeadAIGenerationLock(
        lead_id=lead_id,
        lease_token=token,
        expires_at=expires_at,
        created_at=now,
        updated_at=now,
    )
    db.add(lock)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return None

    return GenerationLease(lead_id=lead_id, token=token)


def release_generation_lease(db: Session, lease: GenerationLease) -> None:
    db.execute(
        delete(LeadAIGenerationLock)
        .where(
            LeadAIGenerationLock.lead_id == lease.lead_id,
            LeadAIGenerationLock.lease_token == lease.token,
        )
        .execution_options(synchronize_session=False)
    )
    db.commit()
