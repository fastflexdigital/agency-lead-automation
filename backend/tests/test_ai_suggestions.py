import json
from datetime import timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.ai_suggestion import (
    AISuggestionReviewStatus,
    LeadAIGenerationLock,
    LeadAISuggestion,
    LeadCategory,
)
from app.models.lead import Lead, LeadStatus
from app.services import ai_categorization
from app.services.outbox import utcnow

GEMINI_URL = "https://gemini.test/v1beta/models/test-model:generateContent"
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


def _gemini_payload(
    category: str = "Web Design",
    summary: str = "The lead needs a new marketing website.",
) -> dict:
    text = json.dumps({"category": category, "summary": summary})
    return {"candidates": [{"content": {"parts": [{"text": text}]}}]}


def _record_post(
    monkeypatch: pytest.MonkeyPatch,
    response,
) -> list[dict]:
    calls: list[dict] = []

    def fake_post(url, json, headers, timeout, **kwargs):
        calls.append({"url": url, "json": json, "headers": headers})
        return response

    monkeypatch.setattr(ai_categorization.httpx, "post", fake_post)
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


def _create_suggestion(
    db: Session,
    lead_id: int,
    *,
    category: LeadCategory = LeadCategory.WEB_DESIGN,
    summary: str = "A website redesign lead.",
    review_status: AISuggestionReviewStatus = AISuggestionReviewStatus.PENDING,
    created_at=None,
) -> LeadAISuggestion:
    suggestion = LeadAISuggestion(
        lead_id=lead_id,
        category=category,
        summary=summary,
        model_name="test-model",
        prompt_version="m6-categorization-v1",
        review_status=review_status,
        created_at=created_at or utcnow(),
    )
    db.add(suggestion)
    db.commit()
    db.refresh(suggestion)
    return suggestion


def test_ai_endpoints_require_auth(client: TestClient) -> None:
    assert client.post("/api/leads/1/ai-suggestions").status_code == 401
    assert client.get("/api/leads/1/ai-suggestions").status_code == 401
    assert client.post("/api/ai-suggestions/1/accept").status_code == 401
    assert client.post("/api/ai-suggestions/1/reject").status_code == 401


def test_generate_suggestion_persists_and_redacts_pii(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable_gemini(monkeypatch)
    calls = _record_post(
        monkeypatch,
        FakeResponse(payload=_gemini_payload()),
    )
    lead = _create_lead(
        db_session,
        company="Jordan Smith Inc., jordan@example.com",
        message="Jordan Smith can be reached at 202-555-0123.",
    )
    before = {
        "name": lead.name,
        "email": lead.email,
        "phone": lead.phone,
        "company": lead.company,
        "message": lead.message,
        "source": lead.source,
        "status": lead.status,
    }

    response = client.post(
        f"/api/leads/{lead.id}/ai-suggestions",
        headers=auth_headers,
    )

    assert response.status_code == 201
    body = response.json()
    assert body["category"] == "Web Design"
    assert body["summary"] == "The lead needs a new marketing website."
    assert body["review_status"] == "Pending"
    assert body["model_name"] == "test-model"
    suggestion = db_session.execute(select(LeadAISuggestion)).scalar_one()
    assert suggestion.lead_id == lead.id
    assert suggestion.prompt_version == "m6-categorization-v1"

    request_text = json.dumps(calls[0]["json"])
    assert "Jordan Smith" not in request_text
    assert "jordan@example.com" not in request_text
    assert "202-555-0123" not in request_text

    db_session.expire_all()
    stored = db_session.get(Lead, lead.id)
    assert stored is not None
    for field, value in before.items():
        assert getattr(stored, field) == value


def test_generate_rejects_when_lead_not_found(
    client: TestClient,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable_gemini(monkeypatch)
    calls = _record_post(monkeypatch, FakeResponse(payload=_gemini_payload()))

    response = client.post(
        "/api/leads/9999/ai-suggestions",
        headers=auth_headers,
    )

    assert response.status_code == 404
    assert calls == []


def test_generate_rejects_concurrent_generation(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable_gemini(monkeypatch)
    calls = _record_post(monkeypatch, FakeResponse(payload=_gemini_payload()))
    lead = _create_lead(db_session)
    db_session.add(
        LeadAIGenerationLock(
            lead_id=lead.id,
            lease_token="held-by-another-request",
            expires_at=utcnow() + timedelta(minutes=1),
        )
    )
    db_session.commit()

    response = client.post(
        f"/api/leads/{lead.id}/ai-suggestions",
        headers=auth_headers,
    )

    assert response.status_code == 409
    assert calls == []


def test_expired_generation_lock_is_recovered(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable_gemini(monkeypatch)
    _record_post(monkeypatch, FakeResponse(payload=_gemini_payload()))
    lead = _create_lead(db_session)
    db_session.add(
        LeadAIGenerationLock(
            lead_id=lead.id,
            lease_token="stale-request",
            expires_at=utcnow() - timedelta(minutes=1),
        )
    )
    db_session.commit()

    response = client.post(
        f"/api/leads/{lead.id}/ai-suggestions",
        headers=auth_headers,
    )

    assert response.status_code == 201
    db_session.expire_all()
    assert db_session.get(LeadAIGenerationLock, lead.id) is None


def test_generation_failure_releases_lock(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable_gemini(monkeypatch)
    _record_post(monkeypatch, FakeResponse(status_code=500))
    lead = _create_lead(db_session)

    response = client.post(
        f"/api/leads/{lead.id}/ai-suggestions",
        headers=auth_headers,
    )

    assert response.status_code == 503
    assert "provider-secret-response" not in response.text
    db_session.expire_all()
    assert db_session.get(LeadAIGenerationLock, lead.id) is None
    assert db_session.execute(select(LeadAISuggestion)).scalars().all() == []


def test_generate_is_disabled_by_default(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _record_post(monkeypatch, FakeResponse(payload=_gemini_payload()))
    lead = _create_lead(db_session)

    response = client.post(
        f"/api/leads/{lead.id}/ai-suggestions",
        headers=auth_headers,
    )

    assert response.status_code == 503
    assert calls == []
    assert db_session.execute(select(LeadAISuggestion)).scalars().all() == []


def test_invalid_model_output_returns_safe_error(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable_gemini(monkeypatch)
    _record_post(
        monkeypatch,
        FakeResponse(
            payload={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "category": "Not Allowed",
                                            "summary": "x",
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ]
            }
        ),
    )
    lead = _create_lead(db_session)

    response = client.post(
        f"/api/leads/{lead.id}/ai-suggestions",
        headers=auth_headers,
    )

    assert response.status_code == 502
    assert db_session.execute(select(LeadAISuggestion)).scalars().all() == []


def test_list_suggestions_newest_first(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
) -> None:
    lead = _create_lead(db_session)
    _create_suggestion(
        db_session,
        lead.id,
        category=LeadCategory.SEO,
        created_at=utcnow() - timedelta(minutes=5),
    )
    _create_suggestion(
        db_session,
        lead.id,
        category=LeadCategory.BRANDING,
        created_at=utcnow(),
    )

    response = client.get(
        f"/api/leads/{lead.id}/ai-suggestions",
        headers=auth_headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert [item["category"] for item in body["items"]] == [
        "Branding",
        "SEO",
    ]


def test_list_suggestions_paginates_newest_first(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
) -> None:
    lead = _create_lead(db_session)
    newest = utcnow()
    for index in range(11):
        _create_suggestion(
            db_session,
            lead.id,
            summary=f"Suggestion {index}",
            created_at=newest - timedelta(minutes=index),
        )

    first_response = client.get(
        f"/api/leads/{lead.id}/ai-suggestions?page=1&page_size=10",
        headers=auth_headers,
    )
    second_response = client.get(
        f"/api/leads/{lead.id}/ai-suggestions?page=2&page_size=10",
        headers=auth_headers,
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 200

    first_page = first_response.json()
    second_page = second_response.json()
    assert first_page["total"] == 11
    assert first_page["pages"] == 2
    assert first_page["page"] == 1
    assert first_page["page_size"] == 10
    assert second_page["total"] == 11
    assert second_page["pages"] == 2
    assert second_page["page"] == 2
    assert second_page["page_size"] == 10
    assert len(first_page["items"]) == 10
    assert len(second_page["items"]) == 1
    assert [item["summary"] for item in first_page["items"]] == [
        f"Suggestion {index}" for index in range(10)
    ]
    assert second_page["items"][0]["summary"] == "Suggestion 10"


def test_list_suggestions_lead_not_found(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    response = client.get(
        "/api/leads/9999/ai-suggestions",
        headers=auth_headers,
    )

    assert response.status_code == 404


def test_reviewing_one_suggestion_leaves_other_pending(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
) -> None:
    lead = _create_lead(db_session)
    older = _create_suggestion(
        db_session,
        lead.id,
        created_at=utcnow() - timedelta(minutes=5),
    )
    newer = _create_suggestion(
        db_session,
        lead.id,
        category=LeadCategory.SEO,
        created_at=utcnow(),
    )

    response = client.post(
        f"/api/ai-suggestions/{older.id}/accept",
        headers=auth_headers,
    )

    assert response.status_code == 200
    db_session.expire_all()
    stored_older = db_session.get(LeadAISuggestion, older.id)
    stored_newer = db_session.get(LeadAISuggestion, newer.id)
    assert stored_older is not None
    assert stored_newer is not None
    assert stored_older.review_status == AISuggestionReviewStatus.ACCEPTED
    assert stored_newer.review_status == AISuggestionReviewStatus.PENDING
    assert stored_newer.reviewed_at is None


def test_accept_suggestion_records_reviewer_without_changing_lead(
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
    suggestion = _create_suggestion(db_session, lead.id)

    response = client.post(
        f"/api/ai-suggestions/{suggestion.id}/accept",
        headers=auth_headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["review_status"] == "Accepted"
    assert body["reviewed_by_user_id"] == staff_user.id
    assert body["reviewed_at"] is not None
    db_session.expire_all()
    stored = db_session.get(Lead, lead.id)
    assert stored is not None
    for field, value in before.items():
        assert getattr(stored, field) == value


def test_reject_suggestion_records_reviewer(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
    staff_user,
) -> None:
    lead = _create_lead(db_session)
    suggestion = _create_suggestion(db_session, lead.id)

    response = client.post(
        f"/api/ai-suggestions/{suggestion.id}/reject",
        headers=auth_headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["review_status"] == "Rejected"
    assert body["reviewed_by_user_id"] == staff_user.id
    assert body["reviewed_at"] is not None


def test_review_is_atomic_and_cannot_be_overwritten(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
) -> None:
    lead = _create_lead(db_session)
    suggestion = _create_suggestion(db_session, lead.id)

    accepted = client.post(
        f"/api/ai-suggestions/{suggestion.id}/accept",
        headers=auth_headers,
    )
    rejected = client.post(
        f"/api/ai-suggestions/{suggestion.id}/reject",
        headers=auth_headers,
    )

    assert accepted.status_code == 200
    assert rejected.status_code == 409
    db_session.expire_all()
    stored = db_session.get(LeadAISuggestion, suggestion.id)
    assert stored is not None
    assert stored.review_status == AISuggestionReviewStatus.ACCEPTED


def test_review_missing_suggestion_returns_404(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    response = client.post(
        "/api/ai-suggestions/9999/accept",
        headers=auth_headers,
    )

    assert response.status_code == 404


def test_deleting_lead_cascades_suggestions(
    client: TestClient,
    db_session: Session,
    auth_headers: dict[str, str],
) -> None:
    lead = _create_lead(db_session)
    _create_suggestion(db_session, lead.id)

    response = client.delete(f"/api/leads/{lead.id}", headers=auth_headers)

    assert response.status_code == 204
    assert db_session.execute(select(LeadAISuggestion)).scalars().all() == []
