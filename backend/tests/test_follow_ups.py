from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.delivery import (
    DeliveryEventType,
    DeliveryStatus,
    NotificationDelivery,
)
from app.models.follow_up import FollowUp, FollowUpStatus
from app.models.lead import Lead, LeadStatus
from app.services import n8n
from app.services.dispatcher import run_dispatch_cycle
from app.services.outbox import utcnow

WEBHOOK_URL = "https://n8n.test/webhook/follow-up-due"


class FakeResponse:
    def __init__(self, status_code: int = 200) -> None:
        self.status_code = status_code

    def raise_for_status(self) -> None:
        import httpx

        if self.status_code < 400:
            return
        request = httpx.Request("POST", WEBHOOK_URL)
        response = httpx.Response(self.status_code, request=request)
        raise httpx.HTTPStatusError(
            f"webhook returned {self.status_code}",
            request=request,
            response=response,
        )


def _create_lead(
    db: Session,
    *,
    email: str = "lead@example.com",
    phone: str = "+12025550123",
) -> Lead:
    lead = Lead(
        name="Acme Lead",
        email=email,
        phone=phone,
        status=LeadStatus.NEW,
    )
    db.add(lead)
    db.commit()
    db.refresh(lead)
    return lead


def _create_follow_up(
    client: TestClient,
    auth_headers: dict[str, str],
    lead_id: int,
    *,
    due_at=None,
    notes: str | None = "Call the lead",
    idempotency_key: str | None = None,
) -> dict:
    due_at = due_at or (utcnow() + timedelta(hours=1))
    headers = dict(auth_headers)
    if idempotency_key is not None:
        headers["Idempotency-Key"] = idempotency_key
    response = client.post(
        f"/api/leads/{lead_id}/follow-ups",
        headers=headers,
        json={"due_at": due_at.isoformat(), "notes": notes},
    )
    assert response.status_code in (200, 201)
    return response.json()


def _record_post(
    monkeypatch: pytest.MonkeyPatch, response: FakeResponse
) -> list[dict]:
    calls: list[dict] = []

    def fake_post(url, json, timeout):
        calls.append({"url": url, "json": json, "timeout": timeout})
        return response

    monkeypatch.setattr(n8n.httpx, "post", fake_post)
    return calls


def test_follow_ups_require_auth(client: TestClient) -> None:
    assert client.get("/api/follow-ups").status_code == 401


def test_auto_follow_up_is_created_when_enabled(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "auto_follow_up_delay_hours", 2)

    response = client.post(
        "/api/public/leads",
        json={
            "name": "Auto Follow Up",
            "email": "auto@example.com",
            "phone": "+12025550125",
            "source": "website",
        },
    )

    assert response.status_code == 201
    follow_up = db_session.execute(select(FollowUp)).scalar_one()
    assert follow_up.lead_id == response.json()["id"]
    assert follow_up.status == FollowUpStatus.PENDING
    assert follow_up.idempotency_key == (
        f"lead:{response.json()['id']}:auto-follow-up"
    )


def test_create_and_idempotent_follow_up(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
) -> None:
    lead = _create_lead(db_session)
    due_at = utcnow() + timedelta(hours=2)

    created = _create_follow_up(
        client,
        auth_headers,
        lead.id,
        due_at=due_at,
        idempotency_key="follow-up-1",
    )
    repeated = _create_follow_up(
        client,
        auth_headers,
        lead.id,
        due_at=due_at,
        idempotency_key="follow-up-1",
    )

    assert created["id"] == repeated["id"]
    assert created["status"] == "Pending"
    assert created["lead_id"] == lead.id
    assert created["attempt_count"] == 0
    assert created["max_attempts"] == settings.follow_up_max_attempts
    assert created["delivery_generation"] == 0
    assert created["max_delivery_generations"] == (
        settings.follow_up_max_delivery_generations
    )


def test_idempotency_key_cannot_cross_leads(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
) -> None:
    first = _create_lead(db_session, email="one@example.com")
    second = _create_lead(
        db_session, email="two@example.com", phone="+12025550124"
    )
    _create_follow_up(
        client, auth_headers, first.id, idempotency_key="shared-key"
    )

    response = client.post(
        f"/api/leads/{second.id}/follow-ups",
        headers={**auth_headers, "Idempotency-Key": "shared-key"},
        json={"due_at": (utcnow() + timedelta(hours=1)).isoformat()},
    )

    assert response.status_code == 409


def test_list_follow_ups_and_filter(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
) -> None:
    lead = _create_lead(db_session)
    first = _create_follow_up(
        client, auth_headers, lead.id, due_at=utcnow() + timedelta(hours=1)
    )
    _create_follow_up(
        client, auth_headers, lead.id, due_at=utcnow() + timedelta(hours=2)
    )

    nested = client.get(
        f"/api/leads/{lead.id}/follow-ups", headers=auth_headers
    )
    listing = client.get(
        "/api/follow-ups",
        headers=auth_headers,
        params={"lead_id": lead.id, "status": "Pending"},
    )
    single = client.get(
        f"/api/follow-ups/{first['id']}", headers=auth_headers
    )

    assert nested.status_code == 200
    assert len(nested.json()) == 2
    assert listing.status_code == 200
    assert listing.json()["total"] == 2
    assert single.status_code == 200
    assert single.json()["id"] == first["id"]


def test_update_pending_follow_up(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
) -> None:
    lead = _create_lead(db_session)
    follow_up = _create_follow_up(client, auth_headers, lead.id)
    new_due_at = utcnow() + timedelta(days=1)

    response = client.patch(
        f"/api/follow-ups/{follow_up['id']}",
        headers=auth_headers,
        json={"due_at": new_due_at.isoformat(), "notes": "Updated"},
    )

    assert response.status_code == 200
    assert response.json()["notes"] == "Updated"
    assert response.json()["next_attempt_at"] is not None


def test_update_rejects_null_due_at(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
) -> None:
    lead = _create_lead(db_session)
    follow_up = _create_follow_up(client, auth_headers, lead.id)

    response = client.patch(
        f"/api/follow-ups/{follow_up['id']}",
        headers=auth_headers,
        json={"due_at": None},
    )

    assert response.status_code == 422


def test_cancel_is_guarded(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
) -> None:
    lead = _create_lead(db_session)
    follow_up = _create_follow_up(client, auth_headers, lead.id)

    cancelled = client.post(
        f"/api/follow-ups/{follow_up['id']}/cancel", headers=auth_headers
    )
    repeated = client.post(
        f"/api/follow-ups/{follow_up['id']}/cancel", headers=auth_headers
    )

    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "Cancelled"
    assert repeated.status_code == 409


def test_retry_failed_follow_up_extends_generation(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
) -> None:
    lead = _create_lead(db_session)
    follow_up = FollowUp(
        lead_id=lead.id,
        status=FollowUpStatus.FAILED,
        due_at=utcnow() - timedelta(hours=1),
        attempt_count=settings.follow_up_max_attempts,
        max_attempts=settings.follow_up_max_attempts,
        delivery_generation=2,
        max_delivery_generations=settings.follow_up_max_delivery_generations,
        failure_reason="delivery_exhausted",
    )
    db_session.add(follow_up)
    db_session.commit()
    db_session.refresh(follow_up)

    response = client.post(
        f"/api/follow-ups/{follow_up.id}/retry", headers=auth_headers
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "Pending"
    assert body["max_attempts"] == settings.follow_up_max_attempts * 2
    assert body["max_delivery_generations"] == (
        2 + settings.follow_up_max_delivery_generations
    )
    assert body["failure_reason"] is None


def test_manual_completion_is_idempotent(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
) -> None:
    lead = _create_lead(db_session)
    follow_up = _create_follow_up(client, auth_headers, lead.id)

    completed = client.post(
        f"/api/follow-ups/{follow_up['id']}/complete", headers=auth_headers
    )
    repeated = client.post(
        f"/api/follow-ups/{follow_up['id']}/complete", headers=auth_headers
    )

    assert completed.status_code == 200
    assert completed.json()["status"] == "Completed"
    assert repeated.status_code == 200
    assert repeated.json()["status"] == "Completed"


def test_lead_delete_cascades_follow_up(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
) -> None:
    lead = _create_lead(db_session)
    follow_up = _create_follow_up(client, auth_headers, lead.id)

    response = client.delete(f"/api/leads/{lead.id}", headers=auth_headers)

    assert response.status_code == 204
    db_session.expire_all()
    assert db_session.get(FollowUp, follow_up["id"]) is None


def test_dispatcher_claims_due_follow_up_and_sends_event(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "n8n_webhook_url", WEBHOOK_URL)
    calls = _record_post(monkeypatch, FakeResponse(200))
    lead = _create_lead(db_session)
    follow_up = _create_follow_up(
        client,
        auth_headers,
        lead.id,
        due_at=utcnow() - timedelta(minutes=1),
        notes="Check budget",
    )

    stats = run_dispatch_cycle(db_session)

    stored = db_session.get(FollowUp, follow_up["id"])
    delivery = db_session.execute(
        select(NotificationDelivery).where(
            NotificationDelivery.follow_up_id == follow_up["id"]
        )
    ).scalar_one()
    assert stats["follow_ups_claimed"] == 1
    assert stored is not None
    assert stored.status == FollowUpStatus.PROCESSING
    assert stored.attempt_count == 1
    assert stored.delivery_generation == 1
    assert delivery.status == DeliveryStatus.SUCCEEDED
    assert delivery.event_type == DeliveryEventType.FOLLOW_UP_DUE
    assert len(calls) == 1
    assert calls[0]["json"]["event"] == "follow_up.due"
    assert calls[0]["json"]["callback_url"] == (
        f"http://testserver/api/webhooks/n8n/follow-ups/{follow_up['id']}/events"
    )
    assert calls[0]["json"]["notes"] == "Check budget"

    audit = client.get(
        f"/api/follow-ups/{follow_up['id']}/deliveries",
        headers=auth_headers,
    )
    assert audit.status_code == 200
    assert len(audit.json()) == 1
    assert len(audit.json()[0]["attempts"]) == 1


def test_dispatcher_exhaustion_does_not_consume_execution_attempt(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "n8n_webhook_url", WEBHOOK_URL)
    monkeypatch.setattr(settings, "delivery_max_attempts", 1)
    _record_post(monkeypatch, FakeResponse(500))
    lead = _create_lead(db_session)
    follow_up = _create_follow_up(
        client,
        auth_headers,
        lead.id,
        due_at=utcnow() - timedelta(minutes=1),
    )

    run_dispatch_cycle(db_session)

    stored = db_session.get(FollowUp, follow_up["id"])
    delivery = db_session.execute(
        select(NotificationDelivery).where(
            NotificationDelivery.follow_up_id == follow_up["id"]
        )
    ).scalar_one()
    assert delivery.status == DeliveryStatus.EXHAUSTED
    assert stored is not None
    assert stored.status == FollowUpStatus.PENDING
    assert stored.attempt_count == 0
    assert stored.delivery_generation == 1
    assert stored.next_attempt_at is not None


def test_repeated_delivery_failures_do_not_consume_execution_attempts(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "n8n_webhook_url", WEBHOOK_URL)
    monkeypatch.setattr(settings, "delivery_max_attempts", 1)
    monkeypatch.setattr(settings, "follow_up_max_delivery_generations", 3)
    _record_post(monkeypatch, FakeResponse(500))
    lead = _create_lead(db_session)
    follow_up = _create_follow_up(
        client,
        auth_headers,
        lead.id,
        due_at=utcnow() - timedelta(minutes=1),
    )

    for _ in range(3):
        run_dispatch_cycle(db_session)
        stored = db_session.get(FollowUp, follow_up["id"])
        assert stored is not None
        if stored.status == FollowUpStatus.PENDING:
            stored.next_attempt_at = utcnow() - timedelta(seconds=1)
            db_session.commit()

    stored = db_session.get(FollowUp, follow_up["id"])
    deliveries = (
        db_session.execute(
            select(NotificationDelivery)
            .where(
                NotificationDelivery.follow_up_id == follow_up["id"]
            )
            .order_by(NotificationDelivery.id)
        )
        .scalars()
        .all()
    )
    assert stored is not None
    assert stored.status == FollowUpStatus.FAILED
    assert stored.failure_reason == "delivery_exhausted"
    assert stored.attempt_count == 0
    assert stored.max_attempts == settings.follow_up_max_attempts
    assert stored.delivery_generation == 3
    assert [delivery.status for delivery in deliveries] == [
        DeliveryStatus.EXHAUSTED,
        DeliveryStatus.EXHAUSTED,
        DeliveryStatus.EXHAUSTED,
    ]
    assert len({delivery.idempotency_key for delivery in deliveries}) == 3


def test_dispatcher_marks_follow_up_failed_after_max_delivery_generations(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "n8n_webhook_url", WEBHOOK_URL)
    monkeypatch.setattr(settings, "delivery_max_attempts", 1)
    monkeypatch.setattr(settings, "follow_up_max_delivery_generations", 3)
    _record_post(monkeypatch, FakeResponse(500))
    lead = _create_lead(db_session)
    follow_up = FollowUp(
        lead_id=lead.id,
        status=FollowUpStatus.PENDING,
        due_at=utcnow() - timedelta(hours=1),
        attempt_count=0,
        max_attempts=settings.follow_up_max_attempts,
        delivery_generation=2,
        max_delivery_generations=3,
        next_attempt_at=utcnow() - timedelta(minutes=1),
    )
    db_session.add(follow_up)
    db_session.commit()
    db_session.refresh(follow_up)

    run_dispatch_cycle(db_session)

    stored = db_session.get(FollowUp, follow_up.id)
    assert stored is not None
    assert stored.status == FollowUpStatus.FAILED
    assert stored.failure_reason == "delivery_exhausted"
    assert stored.attempt_count == 0
    assert stored.delivery_generation == 3
