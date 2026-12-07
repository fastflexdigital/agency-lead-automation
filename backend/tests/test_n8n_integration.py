from datetime import timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.delivery import (
    DeliveryAttempt,
    DeliveryEventType,
    DeliveryStatus,
    NotificationDelivery,
)
from app.models.lead import Lead, LeadStatus
from app.services import n8n
from app.services.dispatcher import run_dispatch_cycle
from app.services.outbox import utcnow

VALID_LEAD = {
    "name": "Jane Doe",
    "email": "jane@example.com",
    "phone": "+12025550123",
    "company": "Acme Agency",
    "message": "Interested in your services.",
    "source": "website",
}

WEBHOOK_URL = "https://n8n.test/webhook/lead-created"


class FakeResponse:
    def __init__(self, status_code: int = 200) -> None:
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code < 400:
            return
        request = httpx.Request("POST", WEBHOOK_URL)
        response = httpx.Response(self.status_code, request=request)
        raise httpx.HTTPStatusError(
            f"webhook returned {self.status_code}",
            request=request,
            response=response,
        )


def _enable_webhook(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "n8n_webhook_url", WEBHOOK_URL)


def _record_post(
    monkeypatch: pytest.MonkeyPatch, response: FakeResponse
) -> list[dict]:
    calls: list[dict] = []

    def fake_post(url, json, timeout):
        calls.append({"url": url, "json": json, "timeout": timeout})
        return response

    monkeypatch.setattr(n8n.httpx, "post", fake_post)
    return calls


def _create_lead(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> tuple[int, list[dict]]:
    calls = _record_post(monkeypatch, FakeResponse(200))
    response = client.post("/api/public/leads", json=VALID_LEAD)
    assert response.status_code == 201
    return response.json()["id"], calls


def _delivery_for_lead(db: Session, lead_id: int) -> NotificationDelivery:
    return db.execute(
        select(NotificationDelivery).where(
            NotificationDelivery.idempotency_key == f"lead:{lead_id}:created"
        )
    ).scalar_one()


def test_lead_creation_enqueues_outbox_delivery(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _enable_webhook(monkeypatch)
    lead_id, calls = _create_lead(client, monkeypatch)

    delivery = _delivery_for_lead(db_session, lead_id)

    assert calls == []
    assert delivery.status == DeliveryStatus.PENDING
    assert delivery.event_type == DeliveryEventType.LEAD_CREATED
    assert delivery.payload["event_id"] == f"lead:{lead_id}:created"
    assert delivery.payload["lead_id"] == lead_id


def test_dispatcher_sends_lead_created_delivery(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _enable_webhook(monkeypatch)
    lead_id, _ = _create_lead(client, monkeypatch)
    db_session.expire_all()

    stats = run_dispatch_cycle(db_session)

    delivery = _delivery_for_lead(db_session, lead_id)
    assert stats["deliveries_succeeded"] == 1
    assert delivery.status == DeliveryStatus.SUCCEEDED
    assert delivery.attempt_count == 1
    assert delivery.last_http_status == 200
    attempts = db_session.execute(
        select(DeliveryAttempt).where(DeliveryAttempt.delivery_id == delivery.id)
    ).scalars().all()
    assert len(attempts) == 1
    assert attempts[0].status.value == "Succeeded"


def test_dispatcher_records_non_2xx_as_retryable_failure(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _enable_webhook(monkeypatch)
    lead_id, _ = _create_lead(client, monkeypatch)
    _record_post(monkeypatch, FakeResponse(500))
    db_session.expire_all()

    stats = run_dispatch_cycle(db_session)

    delivery = _delivery_for_lead(db_session, lead_id)
    assert stats["deliveries_failed"] == 1
    assert delivery.status == DeliveryStatus.PENDING
    assert delivery.attempt_count == 1
    assert delivery.last_http_status == 500
    assert delivery.last_error == "HTTPStatusError:500"
    assert delivery.next_attempt_at is not None
    assert db_session.get(Lead, lead_id) is not None


def test_dispatcher_retry_then_success(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _enable_webhook(monkeypatch)
    lead_id, _ = _create_lead(client, monkeypatch)
    _record_post(monkeypatch, FakeResponse(500))
    db_session.expire_all()
    run_dispatch_cycle(db_session)

    delivery = _delivery_for_lead(db_session, lead_id)
    delivery.next_attempt_at = utcnow() - timedelta(seconds=1)
    db_session.commit()
    _record_post(monkeypatch, FakeResponse(200))

    run_dispatch_cycle(db_session)

    delivery = _delivery_for_lead(db_session, lead_id)
    assert delivery.status == DeliveryStatus.SUCCEEDED
    assert delivery.attempt_count == 2


def test_dispatcher_records_timeout(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _enable_webhook(monkeypatch)
    lead_id, _ = _create_lead(client, monkeypatch)

    def fake_post(*args, **kwargs):
        raise httpx.TimeoutException("timed out")

    monkeypatch.setattr(n8n.httpx, "post", fake_post)
    db_session.expire_all()

    run_dispatch_cycle(db_session)

    delivery = _delivery_for_lead(db_session, lead_id)
    assert delivery.status == DeliveryStatus.PENDING
    assert delivery.last_error == "TimeoutException"
    assert db_session.get(Lead, lead_id) is not None


def test_delivery_exhaustion_marks_delivery_exhausted(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _enable_webhook(monkeypatch)
    monkeypatch.setattr(settings, "delivery_max_attempts", 1)
    lead_id, _ = _create_lead(client, monkeypatch)
    _record_post(monkeypatch, FakeResponse(500))
    db_session.expire_all()

    run_dispatch_cycle(db_session)

    delivery = _delivery_for_lead(db_session, lead_id)
    assert delivery.status == DeliveryStatus.EXHAUSTED
    assert delivery.next_attempt_at is None


def test_disabled_webhook_leaves_delivery_pending(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    lead_id, _ = _create_lead(client, monkeypatch)
    db_session.expire_all()

    def fail(*args, **kwargs):
        raise AssertionError("httpx.post must not be called when disabled")

    monkeypatch.setattr(n8n.httpx, "post", fail)

    stats = run_dispatch_cycle(db_session)

    delivery = _delivery_for_lead(db_session, lead_id)
    assert stats["deliveries_claimed"] == 0
    assert delivery.status == DeliveryStatus.PENDING


def test_duplicate_does_not_enqueue_delivery(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _enable_webhook(monkeypatch)
    existing = Lead(
        name="Existing Lead",
        email=VALID_LEAD["email"],
        phone="+12025550199",
        status=LeadStatus.NEW,
    )
    db_session.add(existing)
    db_session.commit()

    response = client.post(
        "/api/public/leads",
        json={**VALID_LEAD, "phone": "+12025550188"},
    )

    assert response.status_code == 409
    deliveries = db_session.execute(select(NotificationDelivery)).scalars().all()
    assert deliveries == []


def test_validation_failure_does_not_enqueue_delivery(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _enable_webhook(monkeypatch)

    response = client.post(
        "/api/public/leads",
        json={**VALID_LEAD, "email": "not-an-email"},
    )

    assert response.status_code == 422
    deliveries = db_session.execute(select(NotificationDelivery)).scalars().all()
    assert deliveries == []
