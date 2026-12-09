"""Create a FastFlex staff/admin user.

Run from the backend directory after running migrations:

    python create_admin.py --email admin@example.com --password "strong-pass" --name "Admin" --role Admin

Values can also be supplied through the SEED_ADMIN_EMAIL, SEED_ADMIN_PASSWORD,
SEED_ADMIN_NAME, and SEED_ADMIN_ROLE environment variables.
"""

import argparse
import os

from sqlalchemy import select

from app.database import SessionLocal
from app.models.user import User, UserRole
from app.security import hash_password


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a FastFlex staff user")
    parser.add_argument("--email", default=None)
    parser.add_argument("--password", default=None)
    parser.add_argument("--name", default=None)
    parser.add_argument(
        "--role",
        choices=[role.value for role in UserRole],
        default=None,
    )
    parser.add_argument(
        "--if-missing",
        action="store_true",
        help="Exit successfully without changes if the user already exists.",
    )
    args = parser.parse_args()

    email = (args.email or os.environ.get("SEED_ADMIN_EMAIL") or "").strip().lower()
    password = args.password or os.environ.get("SEED_ADMIN_PASSWORD") or ""
    full_name = args.name or os.environ.get("SEED_ADMIN_NAME") or None
    role_value = args.role or os.environ.get("SEED_ADMIN_ROLE") or UserRole.STAFF.value

    if not email:
        parser.error("--email or SEED_ADMIN_EMAIL is required")
    if not password:
        parser.error("--password or SEED_ADMIN_PASSWORD is required")
    if role_value not in {role.value for role in UserRole}:
        parser.error(
            "--role or SEED_ADMIN_ROLE must be one of: "
            + ", ".join(role.value for role in UserRole)
        )

    with SessionLocal() as db:
        existing = db.execute(
            select(User).where(User.email == email)
        ).scalar_one_or_none()
        if existing is not None:
            if args.if_missing:
                print(f"User {email} already exists; leaving unchanged")
                return
            raise SystemExit(f"User {email} already exists")

        user = User(
            email=email,
            full_name=full_name,
            hashed_password=hash_password(password),
            role=UserRole(role_value),
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        print(f"Created {user.role.value} user {user.email} (id={user.id})")


if __name__ == "__main__":
    main()
