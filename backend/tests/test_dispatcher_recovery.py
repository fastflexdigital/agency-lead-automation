from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.delivery import (
    DeliveryAttempt,
    DeliveryEventType,
    DeliveryStatus,
    NotificationDelivery,
)
from app.models.follow_up import FollowUp, FollowUpStatus
from app.models.lead import Lead, LeadStatus
from app.services.dispatcher import (
    recover_stale_deliveries,
    recover_stale_follow_ups,
)
from app.services.outbox import utcnow


def _create_lead(db: Session) -> Lead:
    lead = Lead(
        name="Acme Lead",
        email="lead@example.com",
        phone="+12025550123",
        status=LeadStatus.NEW,
    )
    db.add(lead)
    db.commit()
    db.refresh(lead)
    return lead


def _create_follow_up(
    db: Session,
    lead: Lead,
    *,
    attempt_count: int = 1,
    delivery_generation: int = 0,
    last_attempt_at=None,
) -> FollowUp:
    follow_up = FollowUp(
        lead_id=lead.id,
        status=FollowUpStatus.PROCESSING,
        due_at=utcnow() - timedelta(hours=1),
        attempt_count=attempt_count,
        max_attempts=settings.follow_up_max_attempts,
        delivery_generation=delivery_generation,
        max_delivery_generations=settings.follow_up_max_delivery_generations,
        last_attempt_at=last_attempt_at or utcnow(),
    )
    db.add(follow_up)
    db.commit()
    db.refresh(follow_up)
    return follow_up


def test_stale_follow_up_without_active_delivery_fails(
    db_session: Session,
) -> None:
    now = utcnow()
    lead = _create_lead(db_session)
    follow_up = _create_follow_up(
        db_session,
        lead,
        last_attempt_at=now
        - timedelta(
            minutes=settings.follow_up_processing_timeout_minutes + 1
        ),
    )

    recovered = recover_stale_follow_ups(db_session, now)

    db_session.expire_all()
    stored = db_session.get(FollowUp, follow_up.id)
    assert recovered == 1
    assert stored is not None
    assert stored.status == FollowUpStatus.FAILED
    assert stored.failure_reason == "processing_timeout"


def test_stale_follow_up_with_active_delivery_is_left_processing(
    db_session: Session,
) -> None:
    now = utcnow()
    lead = _create_lead(db_session)
    follow_up = _create_follow_up(
        db_session,
        lead,
        last_attempt_at=now
        - timedelta(
            minutes=settings.follow_up_processing_timeout_minutes + 1
        ),
    )
    db_session.add(
        NotificationDelivery(
            event_type=DeliveryEventType.FOLLOW_UP_DUE,
            idempotency_key=f"follow_up:{follow_up.id}:due:1",
            lead_id=lead.id,
            follow_up_id=follow_up.id,
            payload={},
            status=DeliveryStatus.PENDING,
            attempt_count=0,
            max_attempts=settings.delivery_max_attempts,
            next_attempt_at=now,
        )
    )
    db_session.commit()

    recover_stale_follow_ups(db_session, now)

    db_session.expire_all()
    stored = db_session.get(FollowUp, follow_up.id)
    assert stored is not None
    assert stored.status == FollowUpStatus.PROCESSING


def test_stale_delivery_returns_to_pending_when_attempts_remain(
    db_session: Session,
) -> None:
    now = utcnow()
    lead = _create_lead(db_session)
    follow_up = _create_follow_up(
        db_session,
        lead,
        last_attempt_at=now,
    )
    delivery = NotificationDelivery(
        event_type=DeliveryEventType.FOLLOW_UP_DUE,
        idempotency_key=f"follow_up:{follow_up.id}:due:1",
        lead_id=lead.id,
        follow_up_id=follow_up.id,
        payload={},
        status=DeliveryStatus.PROCESSING,
        attempt_count=1,
        max_attempts=settings.delivery_max_attempts,
        last_attempt_at=now
        - timedelta(
            seconds=settings.delivery_processing_timeout_seconds + 1
        ),
    )
    db_session.add(delivery)
    db_session.commit()
    db_session.refresh(delivery)

    recovered = recover_stale_deliveries(db_session, now)

    db_session.expire_all()
    stored = db_session.get(NotificationDelivery, delivery.id)
    attempt = db_session.execute(
        select(DeliveryAttempt).where(
            DeliveryAttempt.delivery_id == delivery.id
        )
    ).scalar_one()
    assert recovered == 1
    assert stored is not None
    assert stored.status == DeliveryStatus.PENDING
    assert stored.last_error == "processing_timeout"
    assert attempt.attempt_number == 1
    assert attempt.error == "processing_timeout"


def test_stale_delivery_exhaustion_updates_follow_up(
    db_session: Session,
) -> None:
    now = utcnow()
    lead = _create_lead(db_session)
    follow_up = _create_follow_up(
        db_session,
        lead,
        attempt_count=0,
        delivery_generation=settings.follow_up_max_delivery_generations,
        last_attempt_at=now,
    )
    delivery = NotificationDelivery(
        event_type=DeliveryEventType.FOLLOW_UP_DUE,
        idempotency_key=f"follow_up:{follow_up.id}:due:1",
        lead_id=lead.id,
        follow_up_id=follow_up.id,
        payload={},
        status=DeliveryStatus.PROCESSING,
        attempt_count=settings.delivery_max_attempts,
        max_attempts=settings.delivery_max_attempts,
        last_attempt_at=now
        - timedelta(
            seconds=settings.delivery_processing_timeout_seconds + 1
        ),
    )
    db_session.add(delivery)
    db_session.commit()
    db_session.refresh(delivery)

    recover_stale_deliveries(db_session, now)

    db_session.expire_all()
    stored_delivery = db_session.get(NotificationDelivery, delivery.id)
    stored_follow_up = db_session.get(FollowUp, follow_up.id)
    assert stored_delivery is not None
    assert stored_delivery.status == DeliveryStatus.EXHAUSTED
    assert stored_follow_up is not None
    assert stored_follow_up.status == FollowUpStatus.FAILED
    assert stored_follow_up.failure_reason == "delivery_exhausted"
    assert stored_follow_up.attempt_count == 0
