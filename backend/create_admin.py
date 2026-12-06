"""Create a FastFlex staff/admin user.

Run from the backend directory after running migrations:

    python create_admin.py --email admin@example.com --password "strong-pass" --name "Admin" --role Admin
"""

import argparse

from sqlalchemy import select

from app.database import SessionLocal
from app.models.user import User, UserRole
from app.security import hash_password


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a FastFlex staff user")
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--name", default=None)
    parser.add_argument(
        "--role",
        choices=[role.value for role in UserRole],
        default=UserRole.STAFF.value,
    )
    args = parser.parse_args()

    email = args.email.strip().lower()
    with SessionLocal() as db:
        existing = db.execute(
            select(User).where(User.email == email)
        ).scalar_one_or_none()
        if existing is not None:
            raise SystemExit(f"User {email} already exists")

        user = User(
            email=email,
            full_name=args.name,
            hashed_password=hash_password(args.password),
            role=UserRole(args.role),
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        print(f"Created {user.role.value} user {user.email} (id={user.id})")


if __name__ == "__main__":
    main()
