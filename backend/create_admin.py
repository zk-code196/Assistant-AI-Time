"""Create or promote an admin user.

Usage:
  python create_admin.py --email admin@example.com --username admin --password 'StrongPass123' --display-name Admin
"""
import argparse

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.user import User
from app.core.security import hash_password


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--email", required=True)
    parser.add_argument("--username", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--display-name", default="Administrator")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        user = db.scalar(select(User).where((User.email == args.email) | (User.username == args.username)))
        if user:
            user.role = "admin"
            user.status = "active"
            user.display_name = args.display_name
            user.password_hash = hash_password(args.password)
            action = "updated"
        else:
            user = User(
                email=args.email,
                username=args.username,
                display_name=args.display_name,
                password_hash=hash_password(args.password),
                role="admin",
                status="active",
            )
            db.add(user)
            action = "created"
        db.commit()
        print(f"Admin {action}: {user.email} ({user.username})")
    finally:
        db.close()


if __name__ == "__main__":
    main()
