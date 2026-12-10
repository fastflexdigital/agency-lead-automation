import json
from datetime import timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.ai_reply import LeadAIReplySuggestion
from app.models.ai_suggestion import AISuggestionReviewStatus
from app.models.delivery import NotificationDelivery
from app.models.lead import Lead, LeadStatus
from app.services import ai_reply
from app.services.outbox import utcnow

GEMINI_URL = "https://gemini.test/v1beta/models/test-model:generateContent"
OPENAI_URL = "https://openai.test/v1/chat/completions"
API_KEY = "test-secret-key"


class FakeResponse:
    def __init__(self, status_code: int = 200, payload=None) -> None:
        self.status_code = status_code
        self.payload = payload

    def raise_for_status(self) -> None:
        if self.status_code < 400:
            return
        request = httpx.Request("POST", GEMINI_URL)
        response = httpx.Response(
            self.status_code,
            request=request,
            json={"error": "provider-secret-response"},
        )
        raise httpx.HTTPStatusError(
            "provider failed",
            request=request,
            response=response,
        )

    def json(self):
        return self.payload


def _enable_gemini(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "gemini_enabled", True)
    monkeypatch.setattr(settings, "ai_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", API_KEY)
    monkeypatch.setattr(settings, "gemini_model", "test-model")
    monkeypatch.setattr(settings, "gemini_timeout_seconds", 5.0)


def _enable_openai(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "gemini_enabled", True)
    monkeypatch.setattr(settings, "ai_provider", "openai")
    monkeypatch.setattr(settings, "openai_api_key", API_KEY)
    monkeypatch.setattr(settings, "openai_model", "minimaxai/minimax-m3.1-flash")
    monkeypatch.setattr(
        settings, "openai_api_base_url", "https://openai.test/v1"
    )


def _openai_payload(
    reply: str = "Thanks for reaching out. Would you be open to a short call?",
) -> dict:
    return {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": json.dumps({"reply": reply}),
                }
            }
        ]
    }


def _gemini_payload(
    reply: str = "Thanks for reaching out. Would you be open to a short call?",
) -> dict:
    return {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {
                            "text": json.dumps({"reply": reply}),
                        }
                    ]
                }
            }
        ]
    }


def _record_post(
    monkeypatch: pytest.MonkeyPatch,
    response,
) -> list[dict]:
    calls: list[dict] = []

    def fake_post(url, json, headers, timeout, **kwargs):
        calls.append({"url": url, "json": json, "headers": headers})
        return response

    monkeypatch.setattr(ai_reply.httpx, "post", fake_post)
    return calls


def _create_lead(db: Session, **overrides) -> Lead:
    data = {
        "name": "Jordan Smith",
        "email": "jordan@example.com",
        "phone": "+12025550123",
        "company": "Acme Agency",
        "message": "We need a new website and SEO support.",
        "source": "website",
        "status": LeadStatus.NEW,
    }
    data.update(overrides)
    lead = Lead(**data)
    db.add(lead)
    db.commit()
    db.refresh(lead)
    return lead


def _create_reply_suggestion(
    db: Session,
    lead_id: int,
    *,
    generated_text: str = "Thanks for reaching out. Would you like to book a call?",
    draft_text: str | None = None,
    review_status: AISuggestionReviewStatus = AISuggestionReviewStatus.PENDING,
    created_at=None,
) -> LeadAIReplySuggestion:
    suggestion = LeadAIReplySuggestion(
        lead_id=lead_id,
        generated_text=generated_text,
        draft_text=draft_text or generated_text,
        model_name="test-model",
        prompt_version="m6-reply-v1",
        review_status=review_status,
        created_at=created_at or utcnow(),
    )
    db.add(suggestion)
    db.commit()
    db.refresh(suggestion)
    return suggestion


def test_ai_reply_endpoints_require_auth(client: TestClient) -> None:
    assert client.get("/api/leads/1/ai-reply-suggestions").status_code == 401
    assert client.post("/api/leads/1/ai-reply-suggestions").status_code == 401
    assert (
        client.patch("/api/ai-reply-suggestions/1", json={"draft_text": "x"})
        .status_code
        == 401
    )
    assert (
        client.post("/api/ai-reply-suggestions/1/accept").status_code == 401
    )
    assert (
        client.post("/api/ai-reply-suggestions/1/reject").status_code == 401
    )


def test_generate_reply_persists_and_redacts_pii(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable_gemini(monkeypatch)
    calls = _record_post(monkeypatch, FakeResponse(payload=_gemini_payload()))
    lead = _create_lead(
        db_session,
        message=(
            "Please contact Jordan Smith at jordan@example.com or "
            "+1 202-555-0123 about our website."
        ),
    )

    response = client.post(
        f"/api/leads/{lead.id}/ai-reply-suggestions",
        headers=auth_headers,
    )

    assert response.status_code == 201
    body = response.json()
    assert (
        body["draft_text"]
        == "Thanks for reaching out. Would you be open to a short call?"
    )
    assert body["generated_text"] == body["draft_text"]
    assert body["review_status"] == "Pending"
    assert body["model_name"] == "test-model"
    assert len(calls) == 1
    assert calls[0]["headers"] == {"x-goog-api-key": API_KEY}
    sent_text = json.dumps(calls[0]["json"])
    assert "Jordan Smith" not in sent_text
    assert "jordan@example.com" not in sent_text
    assert "202-555-0123" not in sent_text
    assert "[NAME_REDACTED]" in sent_text
    assert "[EMAIL_REDACTED]" in sent_text
    assert "[PHONE_REDACTED]" in sent_text
    assert "untrusted" in calls[0]["json"]["systemInstruction"]["parts"][0][
        "text"
    ].lower()

    db_session.expire_all()
    stored = db_session.execute(select(LeadAIReplySuggestion)).scalars().all()
    assert len(stored) == 1
    assert stored[0].review_status == AISuggestionReviewStatus.PENDING


def test_generate_reply_disabled_by_default(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
) -> None:
    lead = _create_lead(db_session)

    response = client.post(
        f"/api/leads/{lead.id}/ai-reply-suggestions",
        headers=auth_headers,
    )

    assert response.status_code == 503
    assert db_session.execute(select(LeadAIReplySuggestion)).scalars().all() == []


def test_generate_reply_uses_openai_provider(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable_openai(monkeypatch)
    calls = _record_post(monkeypatch, FakeResponse(payload=_openai_payload()))
    lead = _create_lead(db_session)

    response = client.post(
        f"/api/leads/{lead.id}/ai-reply-suggestions",
        headers=auth_headers,
    )

    assert response.status_code == 201
    body = response.json()
    assert body["model_name"] == "minimaxai/minimax-m3.1-flash"
    assert len(calls) == 1
    assert calls[0]["url"] == OPENAI_URL
    assert calls[0]["headers"]["Authorization"] == f"Bearer {API_KEY}"
    assert calls[0]["json"]["response_format"] == {"type": "json_object"}
    assert calls[0]["json"]["messages"][0]["role"] == "system"


def test_generate_reply_provider_error_is_safe(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _enable_gemini(monkeypatch)
    _record_post(monkeypatch, FakeResponse(status_code=500))
    lead = _create_lead(db_session)

    response = client.post(
        f"/api/leads/{lead.id}/ai-reply-suggestions",
        headers=auth_headers,
    )

    assert response.status_code == 503
    assert "provider-secret-response" not in response.text
    assert "provider-secret-response" not in caplog.text
    assert "test-secret-key" not in caplog.text
    assert db_session.execute(select(LeadAIReplySuggestion)).scalars().all() == []


def test_generate_reply_invalid_output_returns_safe_error(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable_gemini(monkeypatch)
    _record_post(monkeypatch, FakeResponse(payload=_gemini_payload(reply="")))
    lead = _create_lead(db_session)

    response = client.post(
        f"/api/leads/{lead.id}/ai-reply-suggestions",
        headers=auth_headers,
    )

    assert response.status_code == 502
    assert db_session.execute(select(LeadAIReplySuggestion)).scalars().all() == []


def test_update_reply_draft_while_pending(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
) -> None:
    lead = _create_lead(db_session)
    suggestion = _create_reply_suggestion(
        db_session,
        lead.id,
        generated_text="Original AI reply",
    )

    response = client.patch(
        f"/api/ai-reply-suggestions/{suggestion.id}",
        headers=auth_headers,
        json={"draft_text": "Edited reply text"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["draft_text"] == "Edited reply text"
    assert body["generated_text"] == "Original AI reply"
    assert body["review_status"] == "Pending"


def test_accept_reply_with_edited_text_requires_no_automatic_send(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
    staff_user,
) -> None:
    lead = _create_lead(db_session)
    before = {
        "name": lead.name,
        "email": lead.email,
        "phone": lead.phone,
        "company": lead.company,
        "message": lead.message,
        "source": lead.source,
        "status": lead.status,
    }
    suggestion = _create_reply_suggestion(
        db_session,
        lead.id,
        generated_text="Original AI reply",
    )

    response = client.post(
        f"/api/ai-reply-suggestions/{suggestion.id}/accept",
        headers=auth_headers,
        json={"draft_text": "Human-edited final reply"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["review_status"] == "Accepted"
    assert body["draft_text"] == "Human-edited final reply"
    assert body["generated_text"] == "Original AI reply"
    assert body["reviewed_by_user_id"] == staff_user.id
    assert body["reviewed_at"] is not None

    db_session.expire_all()
    stored = db_session.get(Lead, lead.id)
    assert stored is not None
    for field, value in before.items():
        assert getattr(stored, field) == value
    assert db_session.execute(select(NotificationDelivery)).scalars().all() == []


def test_reject_reply_records_reviewer(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
    staff_user,
) -> None:
    lead = _create_lead(db_session)
    suggestion = _create_reply_suggestion(db_session, lead.id)

    response = client.post(
        f"/api/ai-reply-suggestions/{suggestion.id}/reject",
        headers=auth_headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["review_status"] == "Rejected"
    assert body["reviewed_by_user_id"] == staff_user.id
    assert body["reviewed_at"] is not None
    assert db_session.execute(select(NotificationDelivery)).scalars().all() == []


def test_reviewed_reply_cannot_be_edited_or_reviewed_again(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
) -> None:
    lead = _create_lead(db_session)
    suggestion = _create_reply_suggestion(db_session, lead.id)

    accepted = client.post(
        f"/api/ai-reply-suggestions/{suggestion.id}/accept",
        headers=auth_headers,
    )
    edited = client.patch(
        f"/api/ai-reply-suggestions/{suggestion.id}",
        headers=auth_headers,
        json={"draft_text": "Too late"},
    )
    rejected = client.post(
        f"/api/ai-reply-suggestions/{suggestion.id}/reject",
        headers=auth_headers,
    )

    assert accepted.status_code == 200
    assert edited.status_code == 409
    assert rejected.status_code == 409


def test_list_replies_newest_first(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
) -> None:
    lead = _create_lead(db_session)
    now = utcnow()
    _create_reply_suggestion(
        db_session,
        lead.id,
        generated_text="Older reply",
        created_at=now - timedelta(minutes=5),
    )
    _create_reply_suggestion(
        db_session,
        lead.id,
        generated_text="Newer reply",
        created_at=now,
    )

    response = client.get(
        f"/api/leads/{lead.id}/ai-reply-suggestions",
        headers=auth_headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert [item["generated_text"] for item in body["items"]] == [
        "Newer reply",
        "Older reply",
    ]


def test_deleting_lead_cascades_reply_suggestions(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
) -> None:
    lead = _create_lead(db_session)
    _create_reply_suggestion(db_session, lead.id)

    response = client.delete(f"/api/leads/{lead.id}", headers=auth_headers)

    assert response.status_code == 204
    assert (
        db_session.execute(select(LeadAIReplySuggestion)).scalars().all() == []
    )
