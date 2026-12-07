import json
import time
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.follow_up import FollowUp, FollowUpStatus
from app.models.inbound_event import InboundEvent
from app.models.lead import Lead, LeadStatus
from app.services.n8n import sign_payload
from app.services.outbox import utcnow

SECRET = "test-callback-secret"


def _create_lead(db: Session, suffix: str = "a") -> Lead:
    lead = Lead(
        name="Acme Lead",
        email=f"lead-{suffix}@example.com",
        phone=f"+1202555012{suffix}",
        status=LeadStatus.NEW,
    )
    db.add(lead)
    db.commit()
    db.refresh(lead)
    return lead


def _create_follow_up(
    db: Session,
    lead: Lead,
    status: FollowUpStatus = FollowUpStatus.PROCESSING,
) -> FollowUp:
    follow_up = FollowUp(
        lead_id=lead.id,
        status=status,
        due_at=utcnow() - timedelta(hours=1),
        attempt_count=1,
        max_attempts=3,
        last_attempt_at=utcnow(),
    )
    db.add(follow_up)
    db.commit()
    db.refresh(follow_up)
    return follow_up


def _headers(
    body: bytes,
    *,
    secret: str = SECRET,
    timestamp: int | None = None,
) -> dict[str, str]:
    timestamp_value = str(timestamp or int(time.time()))
    signature = sign_payload(body, timestamp_value, secret)
    return {
        "Content-Type": "application/json",
        "X-LeadFlow-Timestamp": timestamp_value,
        "X-LeadFlow-Signature": f"sha256={signature}",
    }


def _post_callback(
    client: TestClient,
    follow_up_id: int,
    payload: dict,
    headers: dict[str, str] | None = None,
):
    body = json.dumps(payload).encode("utf-8")
    return client.post(
        f"/api/webhooks/n8n/follow-ups/{follow_up_id}/events",
        content=body,
        headers=headers or _headers(body),
    )


def test_callback_completes_processing_follow_up(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "n8n_callback_secret", SECRET)
    follow_up = _create_follow_up(db_session, _create_lead(db_session))
    completed_at = utcnow()
    payload = {
        "event_id": "event-completed-1",
        "event_type": "follow_up.completed",
        "status": "Completed",
        "completed_at": completed_at.isoformat(),
    }

    response = _post_callback(client, follow_up.id, payload)

    assert response.status_code == 200
    assert response.json()["status"] == "processed"
    stored = db_session.get(FollowUp, follow_up.id)
    assert stored is not None
    assert stored.status == FollowUpStatus.COMPLETED
    assert stored.completed_at is not None
    events = db_session.execute(select(InboundEvent)).scalars().all()
    assert len(events) == 1
    assert events[0].event_id == "event-completed-1"


def test_callback_records_failure_reason(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "n8n_callback_secret", SECRET)
    follow_up = _create_follow_up(db_session, _create_lead(db_session))
    payload = {
        "event_id": "event-failed-1",
        "event_type": "follow_up.failed",
        "status": "Failed",
        "error": "No answer after three calls",
    }

    response = _post_callback(client, follow_up.id, payload)

    assert response.status_code == 200
    stored = db_session.get(FollowUp, follow_up.id)
    assert stored is not None
    assert stored.status == FollowUpStatus.FAILED
    assert stored.failure_reason == "No answer after three calls"
    assert stored.completed_at is None


def test_callback_accepts_maximum_error_length(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "n8n_callback_secret", SECRET)
    follow_up = _create_follow_up(db_session, _create_lead(db_session))
    error = "x" * 255
    payload = {
        "event_id": "event-max-error",
        "event_type": "follow_up.failed",
        "status": "Failed",
        "error": error,
    }

    response = _post_callback(client, follow_up.id, payload)

    assert response.status_code == 200
    stored = db_session.get(FollowUp, follow_up.id)
    assert stored is not None
    assert stored.status == FollowUpStatus.FAILED
    assert stored.failure_reason == error
    assert stored.completed_at is None


def test_callback_rejects_error_over_database_limit(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "n8n_callback_secret", SECRET)
    follow_up = _create_follow_up(db_session, _create_lead(db_session))
    payload = {
        "event_id": "event-too-long-error",
        "event_type": "follow_up.failed",
        "status": "Failed",
        "error": "x" * 256,
    }

    response = _post_callback(client, follow_up.id, payload)

    assert response.status_code == 400
    stored = db_session.get(FollowUp, follow_up.id)
    assert stored is not None
    assert stored.status == FollowUpStatus.PROCESSING
    assert db_session.execute(select(InboundEvent)).scalars().all() == []


def test_duplicate_callback_event_is_idempotent(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "n8n_callback_secret", SECRET)
    follow_up = _create_follow_up(db_session, _create_lead(db_session))
    payload = {
        "event_id": "event-duplicate-1",
        "event_type": "follow_up.completed",
        "status": "Completed",
    }
    body = json.dumps(payload).encode("utf-8")
    headers = _headers(body)

    first = _post_callback(client, follow_up.id, payload, headers)
    second = _post_callback(client, follow_up.id, payload, headers)

    assert first.status_code == 200
    assert first.json()["status"] == "processed"
    assert second.status_code == 200
    assert second.json()["status"] == "duplicate"
    events = db_session.execute(select(InboundEvent)).scalars().all()
    assert len(events) == 1


def test_callback_rejects_bad_signature(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "n8n_callback_secret", SECRET)
    follow_up = _create_follow_up(db_session, _create_lead(db_session))
    payload = {
        "event_id": "event-bad-signature",
        "event_type": "follow_up.completed",
        "status": "Completed",
    }
    body = json.dumps(payload).encode("utf-8")
    headers = _headers(body, secret="wrong-secret")

    response = _post_callback(client, follow_up.id, payload, headers)

    assert response.status_code == 401
    stored = db_session.get(FollowUp, follow_up.id)
    assert stored is not None
    assert stored.status == FollowUpStatus.PROCESSING
    assert db_session.execute(select(InboundEvent)).scalars().all() == []


def test_callback_rejects_stale_timestamp(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "n8n_callback_secret", SECRET)
    follow_up = _create_follow_up(db_session, _create_lead(db_session))
    payload = {
        "event_id": "event-stale",
        "event_type": "follow_up.completed",
        "status": "Completed",
    }
    body = json.dumps(payload).encode("utf-8")
    headers = _headers(
        body,
        timestamp=int(time.time()) - settings.n8n_callback_tolerance_seconds - 1,
    )

    response = _post_callback(client, follow_up.id, payload, headers)

    assert response.status_code == 401
    assert db_session.execute(select(InboundEvent)).scalars().all() == []


def test_callback_requires_configured_secret(
    client: TestClient,
    db_session: Session,
) -> None:
    follow_up = _create_follow_up(db_session, _create_lead(db_session))
    payload = {
        "event_id": "event-no-secret",
        "event_type": "follow_up.completed",
        "status": "Completed",
    }
    body = json.dumps(payload).encode("utf-8")
    headers = _headers(body, secret="anything")

    response = _post_callback(client, follow_up.id, payload, headers)

    assert response.status_code == 503


def test_callback_rejects_mismatched_outcome(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "n8n_callback_secret", SECRET)
    follow_up = _create_follow_up(db_session, _create_lead(db_session))
    payload = {
        "event_id": "event-mismatch",
        "event_type": "follow_up.completed",
        "status": "Failed",
    }

    response = _post_callback(client, follow_up.id, payload)

    assert response.status_code == 400
    assert db_session.execute(select(InboundEvent)).scalars().all() == []


def test_callback_rejects_oversized_body(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "n8n_callback_secret", SECRET)
    monkeypatch.setattr(settings, "n8n_callback_max_body_bytes", 32)
    follow_up = _create_follow_up(db_session, _create_lead(db_session))
    payload = {
        "event_id": "event-too-large",
        "event_type": "follow_up.completed",
        "status": "Completed",
        "error": "x" * 100,
    }
    body = json.dumps(payload).encode("utf-8")

    response = _post_callback(client, follow_up.id, payload, _headers(body))

    assert response.status_code == 413


def test_callback_unknown_follow_up(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "n8n_callback_secret", SECRET)
    payload = {
        "event_id": "event-unknown",
        "event_type": "follow_up.completed",
        "status": "Completed",
    }

    response = _post_callback(client, 99999, payload)

    assert response.status_code == 404


def test_callback_cannot_overwrite_cancelled_follow_up(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "n8n_callback_secret", SECRET)
    follow_up = _create_follow_up(
        db_session,
        _create_lead(db_session),
        status=FollowUpStatus.CANCELLED,
    )
    payload = {
        "event_id": "event-cancelled",
        "event_type": "follow_up.completed",
        "status": "Completed",
    }

    response = _post_callback(client, follow_up.id, payload)

    assert response.status_code == 409
    stored = db_session.get(FollowUp, follow_up.id)
    assert stored is not None
    assert stored.status == FollowUpStatus.CANCELLED
    assert db_session.execute(select(InboundEvent)).scalars().all() == []
