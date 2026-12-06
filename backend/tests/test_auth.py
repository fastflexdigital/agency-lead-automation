from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.user import User, UserRole
from app.security import create_access_token, hash_password, verify_password

PASSWORD = "s3cret-pass"


def _create_user(
    db: Session,
    email: str = "staff@example.com",
    role: UserRole = UserRole.STAFF,
    is_active: bool = True,
) -> User:
    user = User(
        email=email,
        full_name="Test User",
        hashed_password=hash_password(PASSWORD),
        role=role,
        is_active=is_active,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _login(
    client: TestClient,
    email: str = "staff@example.com",
    password: str = PASSWORD,
):
    return client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )


def _auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_login_success(client: TestClient, db_session: Session) -> None:
    _create_user(db_session)

    response = _login(client)

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]


def test_login_wrong_password(client: TestClient, db_session: Session) -> None:
    _create_user(db_session)

    response = _login(client, password="wrong-password")

    assert response.status_code == 401


def test_login_unknown_email(client: TestClient) -> None:
    response = _login(client, email="nobody@example.com")

    assert response.status_code == 401


def test_login_inactive_user(client: TestClient, db_session: Session) -> None:
    _create_user(db_session, is_active=False)

    response = _login(client)

    assert response.status_code == 403


def test_me_requires_token(client: TestClient) -> None:
    response = client.get("/api/auth/me")

    assert response.status_code == 401


def test_me_rejects_invalid_token(client: TestClient) -> None:
    response = client.get("/api/auth/me", headers=_auth_header("not-a-real-token"))

    assert response.status_code == 401


def test_me_rejects_expired_token(client: TestClient, db_session: Session) -> None:
    user = _create_user(db_session)
    expired = create_access_token(
        subject=str(user.id),
        role=user.role.value,
        expires_delta=timedelta(seconds=-1),
    )

    response = client.get("/api/auth/me", headers=_auth_header(expired))

    assert response.status_code == 401


def test_me_returns_current_user(client: TestClient, db_session: Session) -> None:
    user = _create_user(db_session, role=UserRole.ADMIN)

    login = _login(client)
    token = login.json()["access_token"]

    response = client.get("/api/auth/me", headers=_auth_header(token))

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == user.id
    assert body["email"] == "staff@example.com"
    assert body["role"] == "Admin"
    assert body["is_active"] is True


def test_password_stored_as_hash(db_session: Session) -> None:
    user = _create_user(db_session)

    assert user.hashed_password != PASSWORD
    assert user.hashed_password.startswith("$argon2")
    assert verify_password(PASSWORD, user.hashed_password) is True
