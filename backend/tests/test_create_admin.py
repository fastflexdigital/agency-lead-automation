import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

import create_admin
from app.models.user import User, UserRole
from app.security import verify_password


@pytest.fixture()
def seeded_session(monkeypatch: pytest.MonkeyPatch, db_session: Session) -> Session:
    monkeypatch.setattr(create_admin, "SessionLocal", lambda: db_session)
    return db_session


def run_create_admin(monkeypatch: pytest.MonkeyPatch, *args: str) -> None:
    monkeypatch.setattr("sys.argv", ["create_admin.py", *args])
    create_admin.main()


def test_creates_admin_user_with_arguments(
    monkeypatch: pytest.MonkeyPatch, seeded_session: Session
) -> None:
    run_create_admin(
        monkeypatch,
        "--email",
        "Admin@Example.com",
        "--password",
        "s3cret-pass",
        "--name",
        "Admin",
        "--role",
        "Admin",
    )

    user = seeded_session.execute(
        select(User).where(User.email == "admin@example.com")
    ).scalar_one()

    assert user.role == UserRole.ADMIN
    assert user.full_name == "Admin"
    assert verify_password("s3cret-pass", user.hashed_password)


def test_creates_admin_user_from_environment(
    monkeypatch: pytest.MonkeyPatch, seeded_session: Session
) -> None:
    monkeypatch.setenv("SEED_ADMIN_EMAIL", "seed@example.com")
    monkeypatch.setenv("SEED_ADMIN_PASSWORD", "env-pass")
    monkeypatch.setenv("SEED_ADMIN_NAME", "Seeded Admin")
    monkeypatch.setenv("SEED_ADMIN_ROLE", "Admin")

    run_create_admin(monkeypatch)

    user = seeded_session.execute(
        select(User).where(User.email == "seed@example.com")
    ).scalar_one()

    assert user.role == UserRole.ADMIN
    assert user.full_name == "Seeded Admin"
    assert verify_password("env-pass", user.hashed_password)


def test_if_missing_leaves_existing_user_unchanged(
    monkeypatch: pytest.MonkeyPatch, seeded_session: Session
) -> None:
    run_create_admin(
        monkeypatch,
        "--email",
        "admin@example.com",
        "--password",
        "first-pass",
    )
    seeded_session.expire_all()

    run_create_admin(
        monkeypatch,
        "--email",
        "admin@example.com",
        "--password",
        "second-pass",
        "--if-missing",
    )
    seeded_session.expire_all()

    user = seeded_session.execute(
        select(User).where(User.email == "admin@example.com")
    ).scalar_one()

    assert verify_password("first-pass", user.hashed_password)


def test_existing_user_without_if_missing_fails(
    monkeypatch: pytest.MonkeyPatch, seeded_session: Session
) -> None:
    run_create_admin(
        monkeypatch,
        "--email",
        "admin@example.com",
        "--password",
        "first-pass",
    )

    with pytest.raises(SystemExit):
        run_create_admin(
            monkeypatch,
            "--email",
            "admin@example.com",
            "--password",
            "second-pass",
        )


def test_missing_email_is_rejected(
    monkeypatch: pytest.MonkeyPatch, seeded_session: Session
) -> None:
    monkeypatch.delenv("SEED_ADMIN_EMAIL", raising=False)

    with pytest.raises(SystemExit):
        run_create_admin(monkeypatch, "--password", "s3cret-pass")


def test_missing_password_is_rejected(
    monkeypatch: pytest.MonkeyPatch, seeded_session: Session
) -> None:
    monkeypatch.delenv("SEED_ADMIN_PASSWORD", raising=False)

    with pytest.raises(SystemExit):
        run_create_admin(monkeypatch, "--email", "admin@example.com")


def test_invalid_role_is_rejected(
    monkeypatch: pytest.MonkeyPatch, seeded_session: Session
) -> None:
    monkeypatch.setenv("SEED_ADMIN_ROLE", "Owner")

    with pytest.raises(SystemExit):
        run_create_admin(
            monkeypatch,
            "--email",
            "admin@example.com",
            "--password",
            "s3cret-pass",
        )
