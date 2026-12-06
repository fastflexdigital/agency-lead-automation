from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.lead import Lead, LeadStatus
from app.models.user import User, UserRole
from app.security import hash_password

PASSWORD = "s3cret-pass"


def _create_user(db: Session) -> User:
    user = User(
        email="staff@example.com",
        full_name="Staff User",
        hashed_password=hash_password(PASSWORD),
        role=UserRole.STAFF,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _auth_headers(client: TestClient, db: Session) -> dict:
    _create_user(db)
    response = client.post(
        "/api/auth/login",
        json={"email": "staff@example.com", "password": PASSWORD},
    )
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _create_lead(db: Session, **overrides) -> Lead:
    data = {
        "name": "Acme Lead",
        "email": "lead@example.com",
        "phone": "+12025550123",
        "status": LeadStatus.NEW,
        "source": "website",
        "created_at": datetime.now(timezone.utc),
    }
    data.update(overrides)
    lead = Lead(**data)
    db.add(lead)
    db.commit()
    db.refresh(lead)
    return lead


def test_list_requires_auth(client: TestClient) -> None:
    assert client.get("/api/leads").status_code == 401


def test_stats_requires_auth(client: TestClient) -> None:
    assert client.get("/api/dashboard/stats").status_code == 401


def test_list_leads(client: TestClient, db_session: Session) -> None:
    headers = _auth_headers(client, db_session)
    _create_lead(db_session, name="Alpha", email="alpha@example.com")
    _create_lead(db_session, name="Beta", email="beta@example.com")

    response = client.get("/api/leads", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert body["page"] == 1
    assert body["page_size"] == 20
    assert len(body["items"]) == 2


def test_list_pagination(client: TestClient, db_session: Session) -> None:
    headers = _auth_headers(client, db_session)
    for index in range(5):
        _create_lead(
            db_session,
            name=f"Lead {index}",
            email=f"lead{index}@example.com",
        )

    response = client.get(
        "/api/leads", headers=headers, params={"page": 1, "page_size": 2}
    )

    body = response.json()
    assert response.status_code == 200
    assert body["total"] == 5
    assert body["pages"] == 3
    assert len(body["items"]) == 2


def test_list_search(client: TestClient, db_session: Session) -> None:
    headers = _auth_headers(client, db_session)
    _create_lead(db_session, name="Acme Corp", email="acme@example.com")
    _create_lead(db_session, name="Other", email="other@example.com")

    response = client.get(
        "/api/leads", headers=headers, params={"search": "acme"}
    )

    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["name"] == "Acme Corp"


def test_list_filter_status(client: TestClient, db_session: Session) -> None:
    headers = _auth_headers(client, db_session)
    _create_lead(db_session, email="new@example.com", status=LeadStatus.NEW)
    _create_lead(
        db_session, email="conv@example.com", status=LeadStatus.CONVERTED
    )

    response = client.get(
        "/api/leads", headers=headers, params={"status": "Converted"}
    )

    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["status"] == "Converted"


def test_get_lead(client: TestClient, db_session: Session) -> None:
    headers = _auth_headers(client, db_session)
    lead = _create_lead(db_session)

    response = client.get(f"/api/leads/{lead.id}", headers=headers)

    assert response.status_code == 200
    assert response.json()["id"] == lead.id


def test_get_lead_not_found(client: TestClient, db_session: Session) -> None:
    headers = _auth_headers(client, db_session)

    response = client.get("/api/leads/9999", headers=headers)

    assert response.status_code == 404


def test_update_lead_status_and_lost_reason(
    client: TestClient, db_session: Session
) -> None:
    headers = _auth_headers(client, db_session)
    lead = _create_lead(db_session)

    response = client.patch(
        f"/api/leads/{lead.id}",
        headers=headers,
        json={"status": "Lost", "lost_reason": "Budget"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "Lost"
    assert body["lost_reason"] == "Budget"


def test_update_lead_clears_lost_reason_when_not_lost(
    client: TestClient, db_session: Session
) -> None:
    headers = _auth_headers(client, db_session)
    lead = _create_lead(
        db_session, status=LeadStatus.LOST, lost_reason="Old reason"
    )

    response = client.patch(
        f"/api/leads/{lead.id}",
        headers=headers,
        json={"status": "Qualified"},
    )

    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "Qualified"
    assert body["lost_reason"] is None


def test_delete_lead(client: TestClient, db_session: Session) -> None:
    headers = _auth_headers(client, db_session)
    lead = _create_lead(db_session)

    delete = client.delete(f"/api/leads/{lead.id}", headers=headers)
    assert delete.status_code == 204

    follow_up = client.get(f"/api/leads/{lead.id}", headers=headers)
    assert follow_up.status_code == 404


def test_dashboard_stats(client: TestClient, db_session: Session) -> None:
    headers = _auth_headers(client, db_session)
    _create_lead(
        db_session, email="a@example.com", status=LeadStatus.NEW, source="website"
    )
    _create_lead(
        db_session,
        email="b@example.com",
        status=LeadStatus.CONVERTED,
        source="referral",
    )
    _create_lead(
        db_session, email="c@example.com", status=LeadStatus.NEW, source="website"
    )

    response = client.get("/api/dashboard/stats", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["total_leads"] == 3
    assert body["new"] == 2
    assert body["converted"] == 1
    sources = {item["source"]: item["count"] for item in body["by_source"]}
    assert sources["website"] == 2
    assert sources["referral"] == 1
    assert body["leads_over_time"]
