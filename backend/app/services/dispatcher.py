import logging
import threading
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.database import SessionLocal
from app.models.delivery import (
    DeliveryAttempt,
    DeliveryAttemptStatus,
    DeliveryEventType,
    DeliveryStatus,
    NotificationDelivery,
)
from app.models.follow_up import FollowUp, FollowUpStatus
from app.services.n8n import build_follow_up_due_event, post_webhook
from app.services.outbox import enqueue_delivery

logger = logging.getLogger(__name__)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _retry_delay(attempt_count: int, base_seconds: int, max_seconds: int) -> int:
    exponent = min(max(attempt_count - 1, 0), 16)
    return min(base_seconds * (2**exponent), max_seconds)


def _has_attempt(db: Session, delivery_id: int, attempt_number: int) -> bool:
    return (
        db.execute(
            select(DeliveryAttempt.id).where(
                DeliveryAttempt.delivery_id == delivery_id,
                DeliveryAttempt.attempt_number == attempt_number,
            )
        ).scalar_one_or_none()
        is not None
    )


def recover_stale_follow_ups(
    db: Session, now: Optional[datetime] = None
) -> int:
    current = now or utcnow()
    cutoff = current - timedelta(
        minutes=settings.follow_up_processing_timeout_minutes
    )
    candidate_ids = (
        db.execute(
            select(FollowUp.id).where(
                FollowUp.status == FollowUpStatus.PROCESSING,
                FollowUp.last_attempt_at.is_not(None),
                FollowUp.last_attempt_at <= cutoff,
            )
        )
        .scalars()
        .all()
    )

    recovered = 0
    for follow_up_id in candidate_ids:
        active_deliveries = db.execute(
            select(func.count())
            .select_from(NotificationDelivery)
            .where(
                NotificationDelivery.follow_up_id == follow_up_id,
                NotificationDelivery.status.in_(
                    [DeliveryStatus.PENDING, DeliveryStatus.PROCESSING]
                ),
            )
        ).scalar_one()
        if active_deliveries:
            continue

        result = db.execute(
            update(FollowUp)
            .where(
                FollowUp.id == follow_up_id,
                FollowUp.status == FollowUpStatus.PROCESSING,
            )
            .values(
                status=FollowUpStatus.FAILED,
                failure_reason="processing_timeout",
                next_attempt_at=None,
            )
            .execution_options(synchronize_session=False)
        )
        recovered += result.rowcount

    if recovered:
        db.commit()
    return recovered


def _set_follow_up_after_delivery_exhaustion(
    db: Session, follow_up_id: int, now: datetime
) -> None:
    follow_up = db.get(FollowUp, follow_up_id)
    if follow_up is None or follow_up.status != FollowUpStatus.PROCESSING:
        return

    if (
        follow_up.delivery_generation
        < follow_up.max_delivery_generations
    ):
        delay = _retry_delay(
            follow_up.delivery_generation,
            settings.follow_up_retry_base_seconds,
            settings.follow_up_retry_max_seconds,
        )
        values = {
            "status": FollowUpStatus.PENDING,
            "next_attempt_at": now + timedelta(seconds=delay),
            "failure_reason": None,
        }
    else:
        values = {
            "status": FollowUpStatus.FAILED,
            "next_attempt_at": None,
            "failure_reason": "delivery_exhausted",
        }

    db.execute(
        update(FollowUp)
        .where(
            FollowUp.id == follow_up_id,
            FollowUp.status == FollowUpStatus.PROCESSING,
        )
        .values(**values)
        .execution_options(synchronize_session=False)
    )


def recover_stale_deliveries(db: Session, now: Optional[datetime] = None) -> int:
    current = now or utcnow()
    cutoff = current - timedelta(
        seconds=settings.delivery_processing_timeout_seconds
    )
    candidates = db.execute(
        select(
            NotificationDelivery.id,
            NotificationDelivery.attempt_count,
            NotificationDelivery.max_attempts,
            NotificationDelivery.event_type,
            NotificationDelivery.follow_up_id,
        ).where(
            NotificationDelivery.status == DeliveryStatus.PROCESSING,
            NotificationDelivery.last_attempt_at.is_not(None),
            NotificationDelivery.last_attempt_at <= cutoff,
        )
    ).all()

    recovered = 0
    for candidate in candidates:
        exhausted = candidate.attempt_count >= candidate.max_attempts
        if not exhausted:
            delay = _retry_delay(
                candidate.attempt_count,
                settings.delivery_retry_base_seconds,
                settings.delivery_retry_max_seconds,
            )
            values = {
                "status": DeliveryStatus.PENDING,
                "next_attempt_at": current + timedelta(seconds=delay),
                "last_error": "processing_timeout",
            }
        else:
            values = {
                "status": DeliveryStatus.EXHAUSTED,
                "next_attempt_at": None,
                "last_error": "processing_timeout",
            }

        result = db.execute(
            update(NotificationDelivery)
            .where(
                NotificationDelivery.id == candidate.id,
                NotificationDelivery.status == DeliveryStatus.PROCESSING,
                NotificationDelivery.last_attempt_at.is_not(None),
                NotificationDelivery.last_attempt_at <= cutoff,
            )
            .values(**values)
            .execution_options(synchronize_session=False)
        )
        if result.rowcount != 1:
            continue

        if not _has_attempt(
            db, candidate.id, candidate.attempt_count
        ):
            db.add(
                DeliveryAttempt(
                    delivery_id=candidate.id,
                    attempt_number=candidate.attempt_count,
                    status=DeliveryAttemptStatus.FAILED,
                    error="processing_timeout",
                    attempted_at=current,
                )
            )

        if (
            exhausted
            and candidate.event_type == DeliveryEventType.FOLLOW_UP_DUE
            and candidate.follow_up_id is not None
        ):
            _set_follow_up_after_delivery_exhaustion(
                db, candidate.follow_up_id, current
            )
        recovered += 1

    if recovered:
        db.commit()
    else:
        db.rollback()
    return recovered


def claim_due_follow_ups(
    db: Session, now: Optional[datetime] = None, limit: Optional[int] = None
) -> int:
    current = now or utcnow()
    batch_size = limit or settings.dispatch_batch_size
    candidate_ids = (
        db.execute(
            select(FollowUp.id)
            .where(
                FollowUp.status == FollowUpStatus.PENDING,
                FollowUp.next_attempt_at.is_not(None),
                FollowUp.next_attempt_at <= current,
            )
            .order_by(FollowUp.next_attempt_at)
            .limit(batch_size)
        )
        .scalars()
        .all()
    )

    claimed = 0
    for follow_up_id in candidate_ids:
        result = db.execute(
            update(FollowUp)
            .where(
                FollowUp.id == follow_up_id,
                FollowUp.status == FollowUpStatus.PENDING,
                FollowUp.next_attempt_at.is_not(None),
                FollowUp.next_attempt_at <= current,
            )
            .values(
                status=FollowUpStatus.PROCESSING,
                delivery_generation=FollowUp.delivery_generation + 1,
                last_attempt_at=current,
                next_attempt_at=None,
            )
            .execution_options(synchronize_session=False)
        )
        if result.rowcount != 1:
            db.rollback()
            continue

        follow_up = db.execute(
            select(FollowUp)
            .options(joinedload(FollowUp.lead))
            .where(FollowUp.id == follow_up_id)
        ).scalar_one()
        event_id = (
            f"follow_up:{follow_up.id}:due:"
            f"{follow_up.delivery_generation}"
        )
        payload = build_follow_up_due_event(
            follow_up, follow_up.attempt_count + 1, event_id
        )
        enqueue_delivery(
            db,
            event_type=DeliveryEventType.FOLLOW_UP_DUE,
            idempotency_key=event_id,
            payload=payload,
            lead_id=follow_up.lead_id,
            follow_up_id=follow_up.id,
            max_attempts=settings.delivery_max_attempts,
            now=current,
        )

        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            logger.warning(
                "Delivery key collision for follow-up %s", follow_up_id
            )
            db.execute(
                update(FollowUp)
                .where(
                    FollowUp.id == follow_up_id,
                    FollowUp.status == FollowUpStatus.PENDING,
                )
                .values(
                    status=FollowUpStatus.FAILED,
                    failure_reason="delivery_duplicate",
                    next_attempt_at=None,
                )
                .execution_options(synchronize_session=False)
            )
            db.commit()
            continue

        claimed += 1

    return claimed


def claim_pending_deliveries(
    db: Session, now: Optional[datetime] = None, limit: Optional[int] = None
) -> list[int]:
    current = now or utcnow()
    batch_size = limit or settings.dispatch_batch_size
    candidate_ids = (
        db.execute(
            select(NotificationDelivery.id)
            .where(
                NotificationDelivery.status == DeliveryStatus.PENDING,
                or_(
                    NotificationDelivery.next_attempt_at.is_(None),
                    NotificationDelivery.next_attempt_at <= current,
                ),
            )
            .order_by(NotificationDelivery.next_attempt_at)
            .limit(batch_size)
        )
        .scalars()
        .all()
    )

    claimed_ids: list[int] = []
    for delivery_id in candidate_ids:
        result = db.execute(
            update(NotificationDelivery)
            .where(
                NotificationDelivery.id == delivery_id,
                NotificationDelivery.status == DeliveryStatus.PENDING,
                or_(
                    NotificationDelivery.next_attempt_at.is_(None),
                    NotificationDelivery.next_attempt_at <= current,
                ),
            )
            .values(
                status=DeliveryStatus.PROCESSING,
                attempt_count=NotificationDelivery.attempt_count + 1,
                last_attempt_at=current,
                next_attempt_at=None,
            )
            .execution_options(synchronize_session=False)
        )
        if result.rowcount == 1:
            claimed_ids.append(delivery_id)

    if claimed_ids:
        db.commit()
    else:
        db.rollback()
    return claimed_ids


def dispatch_claimed_delivery(
    db: Session, delivery_id: int, now: Optional[datetime] = None
) -> bool:
    current = now or utcnow()
    payload = db.execute(
        select(NotificationDelivery.payload).where(
            NotificationDelivery.id == delivery_id,
            NotificationDelivery.status == DeliveryStatus.PROCESSING,
        )
    ).scalar_one_or_none()
    db.rollback()
    if payload is None:
        return False

    result = post_webhook(payload)

    delivery = db.get(NotificationDelivery, delivery_id)
    if delivery is None or delivery.status != DeliveryStatus.PROCESSING:
        db.rollback()
        return False

    attempt_number = delivery.attempt_count
    if not _has_attempt(db, delivery.id, attempt_number):
        db.add(
            DeliveryAttempt(
                delivery_id=delivery.id,
                attempt_number=attempt_number,
                status=(
                    DeliveryAttemptStatus.SUCCEEDED
                    if result.success
                    else DeliveryAttemptStatus.FAILED
                ),
                http_status=result.status_code,
                error=result.error,
                duration_ms=result.duration_ms,
                attempted_at=current,
            )
        )

    delivery.last_http_status = result.status_code
    if result.success:
        delivery.status = DeliveryStatus.SUCCEEDED
        delivery.last_error = None
        delivery.next_attempt_at = None
        if (
            delivery.event_type == DeliveryEventType.FOLLOW_UP_DUE
            and delivery.follow_up_id is not None
        ):
            db.execute(
                update(FollowUp)
                .where(FollowUp.id == delivery.follow_up_id)
                .values(attempt_count=FollowUp.attempt_count + 1)
                .execution_options(synchronize_session=False)
            )
    else:
        delivery.last_error = result.error or "unknown_error"
        if delivery.attempt_count < delivery.max_attempts:
            delay = _retry_delay(
                delivery.attempt_count,
                settings.delivery_retry_base_seconds,
                settings.delivery_retry_max_seconds,
            )
            delivery.status = DeliveryStatus.PENDING
            delivery.next_attempt_at = current + timedelta(seconds=delay)
        else:
            delivery.status = DeliveryStatus.EXHAUSTED
            delivery.next_attempt_at = None
            if (
                delivery.event_type == DeliveryEventType.FOLLOW_UP_DUE
                and delivery.follow_up_id is not None
            ):
                _set_follow_up_after_delivery_exhaustion(
                    db, delivery.follow_up_id, current
                )

    try:
        db.commit()
    except Exception as exc:  # noqa: BLE001 - keep the dispatcher alive
        db.rollback()
        logger.warning(
            "Could not persist delivery %s result (%s)",
            delivery_id,
            type(exc).__name__,
        )
        return False

    return result.success


def run_dispatch_cycle(
    db: Optional[Session] = None, now: Optional[datetime] = None
) -> dict[str, int]:
    owns_session = db is None
    session = db or SessionLocal()
    current = now or utcnow()
    stats = {
        "follow_ups_recovered": 0,
        "deliveries_recovered": 0,
        "follow_ups_claimed": 0,
        "deliveries_claimed": 0,
        "deliveries_succeeded": 0,
        "deliveries_failed": 0,
    }

    try:
        stats["follow_ups_recovered"] = recover_stale_follow_ups(
            session, current
        )
        stats["deliveries_recovered"] = recover_stale_deliveries(
            session, current
        )

        if not settings.n8n_webhook_url:
            return stats

        stats["follow_ups_claimed"] = claim_due_follow_ups(
            session, current
        )
        claimed_ids = claim_pending_deliveries(session, current)
        stats["deliveries_claimed"] = len(claimed_ids)

        for delivery_id in claimed_ids:
            if dispatch_claimed_delivery(session, delivery_id, current):
                stats["deliveries_succeeded"] += 1
            else:
                stats["deliveries_failed"] += 1

        return stats
    finally:
        if owns_session:
            session.close()


def start_dispatcher_thread() -> tuple[threading.Thread, threading.Event]:
    stop_event = threading.Event()

    def run_loop() -> None:
        while not stop_event.is_set():
            try:
                run_dispatch_cycle()
            except Exception as exc:  # noqa: BLE001 - keep the thread alive
                logger.warning(
                    "Dispatcher cycle failed (%s)", type(exc).__name__
                )
            stop_event.wait(max(settings.dispatch_interval_seconds, 1.0))

    thread = threading.Thread(
        target=run_loop,
        name="n8n-dispatcher",
        daemon=True,
    )
    thread.start()
    return thread, stop_event
