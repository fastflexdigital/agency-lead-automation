from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.lead import Lead, LeadStatus

VALID_LEAD = {
    "name": "Jane Doe",
    "email": "jane@example.com",
    "phone": "+12025550123",
    "company": "Acme Agency",
    "message": "Interested in your services.",
    "source": "website",
}


def _create_lead(db: Session, **overrides) -> Lead:
    data = {
        "name": "Existing Lead",
        "email": "existing@example.com",
        "phone": "+12025550199",
        "status": LeadStatus.NEW,
        "created_at": datetime.now(timezone.utc),
    }
    data.update(overrides)
    lead = Lead(**data)
    db.add(lead)
    db.commit()
    db.refresh(lead)
    return lead


def test_valid_lead_created(client: TestClient) -> None:
    response = client.post("/api/public/leads", json=VALID_LEAD)

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "New"
    assert body["email"] == "jane@example.com"
    assert body["phone"] == "+12025550123"
    assert isinstance(body["id"], int)


def test_invalid_email_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/public/leads", json={**VALID_LEAD, "email": "not-an-email"}
    )

    assert response.status_code == 422


def test_invalid_phone_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/public/leads", json={**VALID_LEAD, "phone": "abc"}
    )

    assert response.status_code == 422


def test_duplicate_email_open_lead_conflict(
    client: TestClient, db_session: Session
) -> None:
    existing = _create_lead(db_session, email="jane@example.com")

    response = client.post(
        "/api/public/leads", json={**VALID_LEAD, "phone": "+12025550188"}
    )

    assert response.status_code == 409
    assert response.json()["existing_lead_id"] == existing.id


def test_duplicate_phone_open_lead_conflict(
    client: TestClient, db_session: Session
) -> None:
    existing = _create_lead(db_session, phone="+12025550123")

    response = client.post(
        "/api/public/leads", json={**VALID_LEAD, "email": "other@example.com"}
    )

    assert response.status_code == 409
    assert response.json()["existing_lead_id"] == existing.id


def test_closed_lead_allows_new_submission(
    client: TestClient, db_session: Session
) -> None:
    _create_lead(
        db_session,
        email="jane@example.com",
        phone="+12025550123",
        status=LeadStatus.CONVERTED,
    )

    response = client.post("/api/public/leads", json=VALID_LEAD)

    assert response.status_code == 201


def test_old_open_lead_allows_new_submission(
    client: TestClient, db_session: Session
) -> None:
    _create_lead(
        db_session,
        email="jane@example.com",
        phone="+12025550123",
        created_at=datetime.now(timezone.utc) - timedelta(days=20),
    )

    response = client.post("/api/public/leads", json=VALID_LEAD)

    assert response.status_code == 201


def test_duplicate_email_case_and_whitespace(
    client: TestClient, db_session: Session
) -> None:
    _create_lead(db_session, email="jane@example.com")

    response = client.post(
        "/api/public/leads",
        json={
            **VALID_LEAD,
            "email": "  JANE@Example.COM  ",
            "phone": "+12025550188",
        },
    )

    assert response.status_code == 409


def test_duplicate_phone_equivalent_formats(
    client: TestClient, db_session: Session
) -> None:
    _create_lead(db_session, phone="+12025550123")

    response = client.post(
        "/api/public/leads",
        json={
            **VALID_LEAD,
            "email": "other@example.com",
            "phone": "(202) 555-0123",
        },
    )

    assert response.status_code == 409


def test_failed_duplicate_does_not_create_record(
    client: TestClient, db_session: Session
) -> None:
    _create_lead(db_session, email="jane@example.com", phone="+12025550123")

    response = client.post("/api/public/leads", json=VALID_LEAD)

    assert response.status_code == 409
    count = db_session.execute(select(func.count()).select_from(Lead)).scalar_one()
    assert count == 1
