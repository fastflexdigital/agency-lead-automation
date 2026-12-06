import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import settings
from app.models.lead import Lead, LeadStatus
from app.services import n8n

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


def test_webhook_sent_after_successful_lead(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _enable_webhook(monkeypatch)
    calls = _record_post(monkeypatch, FakeResponse(200))

    response = client.post("/api/public/leads", json=VALID_LEAD)

    assert response.status_code == 201
    body = response.json()
    assert len(calls) == 1

    call = calls[0]
    assert call["url"] == WEBHOOK_URL
    assert call["timeout"] == settings.n8n_webhook_timeout_seconds
    assert call["json"] == {
        "event": "lead.created",
        "lead_id": body["id"],
        "name": VALID_LEAD["name"],
        "email": VALID_LEAD["email"],
        "phone": VALID_LEAD["phone"],
        "company": VALID_LEAD["company"],
        "source": VALID_LEAD["source"],
        "created_at": body["created_at"],
    }


def test_webhook_non_2xx_does_not_break_creation(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _enable_webhook(monkeypatch)
    _record_post(monkeypatch, FakeResponse(500))

    response = client.post("/api/public/leads", json=VALID_LEAD)

    assert response.status_code == 201
    assert db_session.get(Lead, response.json()["id"]) is not None


def test_webhook_timeout_does_not_break_creation(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _enable_webhook(monkeypatch)

    def fake_post(*args, **kwargs):
        raise httpx.TimeoutException("timed out")

    monkeypatch.setattr(n8n.httpx, "post", fake_post)

    response = client.post("/api/public/leads", json=VALID_LEAD)

    assert response.status_code == 201
    assert db_session.get(Lead, response.json()["id"]) is not None


def test_webhook_connection_error_does_not_break_creation(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _enable_webhook(monkeypatch)

    def fake_post(*args, **kwargs):
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(n8n.httpx, "post", fake_post)

    response = client.post("/api/public/leads", json=VALID_LEAD)

    assert response.status_code == 201
    assert db_session.get(Lead, response.json()["id"]) is not None


def test_duplicate_does_not_trigger_webhook(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _enable_webhook(monkeypatch)
    calls = _record_post(monkeypatch, FakeResponse(200))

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
    assert calls == []


def test_validation_failure_does_not_trigger_webhook(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _enable_webhook(monkeypatch)
    calls = _record_post(monkeypatch, FakeResponse(200))

    response = client.post(
        "/api/public/leads",
        json={**VALID_LEAD, "email": "not-an-email"},
    )

    assert response.status_code == 422
    assert calls == []


def test_webhook_disabled_when_url_missing(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "n8n_webhook_url", None)

    def fail(*args, **kwargs):
        raise AssertionError("httpx.post must not be called when disabled")

    monkeypatch.setattr(n8n.httpx, "post", fail)

    response = client.post("/api/public/leads", json=VALID_LEAD)

    assert response.status_code == 201
