"""Operational commands for initializing users outside the MVP public API."""

import argparse
from getpass import getpass

from sqlalchemy import select

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.entities import Role, User


def create_user(email: str, role_value: str) -> None:
    password = getpass("Password (min 12 characters): ")
    confirmation = getpass("Confirm password: ")
    if len(password) < 12 or password != confirmation:
        raise SystemExit("Password must be at least 12 characters and both entries must match.")
    with SessionLocal() as db:
        normalized_email = email.strip().lower()
        if db.scalar(select(User).where(User.email == normalized_email)):
            raise SystemExit("A user with this email already exists.")
        db.add(User(email=normalized_email, password_hash=hash_password(password), role=Role(role_value)))
        db.commit()
    print(f"Created {role_value} user {normalized_email}.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    add_user = commands.add_parser("create-user", help="Create an account for local or operational use")
    add_user.add_argument("--email", required=True)
    add_user.add_argument("--role", choices=[role.value for role in Role], required=True)
    args = parser.parse_args()
    if args.command == "create-user":
        create_user(args.email, args.role)


if __name__ == "__main__":
    main()
