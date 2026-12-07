from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.config import settings
from app.models.delivery import DeliveryEventType, DeliveryStatus, NotificationDelivery


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def enqueue_delivery(
    db: Session,
    *,
    event_type: DeliveryEventType,
    idempotency_key: str,
    payload: dict[str, Any],
    lead_id: Optional[int] = None,
    follow_up_id: Optional[int] = None,
    max_attempts: Optional[int] = None,
    now: Optional[datetime] = None,
) -> NotificationDelivery:
    delivery = NotificationDelivery(
        event_type=event_type,
        idempotency_key=idempotency_key,
        lead_id=lead_id,
        follow_up_id=follow_up_id,
        payload=payload,
        status=DeliveryStatus.PENDING,
        attempt_count=0,
        max_attempts=max_attempts or settings.delivery_max_attempts,
        next_attempt_at=now or utcnow(),
    )
    db.add(delivery)
    return delivery
