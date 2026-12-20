"""Idempotent creation of synthetic demo accounts for local Docker deployments (issue #68).

Run with ``python -m app.seed``. Docker Compose runs it after ``alembic upgrade head``
so that ``docker compose up --build`` produces a ready-to-use demo without any
host-side tooling. Existing accounts are never modified, so running it again is safe.

Accounts are created only when ``SEED_DEMO_USERS`` is true and never when
``APP_ENV`` is ``production``. Passwords come from environment variables and are
stored as Argon2 hashes, exactly like accounts created with ``python -m app.cli``.
"""

from dataclasses import dataclass
import logging
import os

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.entities import Role, User

logger = logging.getLogger("app.seed")
MIN_PASSWORD_LENGTH = 12
TRUE_VALUES = {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class DemoAccount:
    email: str
    password: str
    role: Role


def demo_accounts_from_env() -> list[DemoAccount]:
    """Read the demo account definitions; defaults are synthetic, local-only values."""
    return [
        DemoAccount(
            email=os.getenv("DEMO_EMPLOYEE_EMAIL", "demo.employee@example.com"),
            password=os.getenv("DEMO_EMPLOYEE_PASSWORD", "DemoEmployee#2026"),
            role=Role.EMPLOYEE,
        ),
        DemoAccount(
            email=os.getenv("DEMO_ANALYST_EMAIL", "demo.analyst@example.com"),
            password=os.getenv("DEMO_ANALYST_PASSWORD", "DemoAnalyst#2026"),
            role=Role.ANALYST,
        ),
    ]


def seed_demo_users(db: Session, accounts: list[DemoAccount]) -> dict[str, list[str]]:
    """Create missing accounts and return which emails were created or kept."""
    result: dict[str, list[str]] = {"created": [], "existing": []}
    for account in accounts:
        email = account.email.strip().lower()
        if len(account.password) < MIN_PASSWORD_LENGTH:
            raise ValueError(f"Demo password for {email} must be at least {MIN_PASSWORD_LENGTH} characters.")
        if db.scalar(select(User).where(func.lower(User.email) == email)) is not None:
            result["existing"].append(email)
            continue
        db.add(User(email=email, password_hash=hash_password(account.password), role=account.role))
        result["created"].append(email)
    db.commit()
    return result


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s [%(name)s] %(message)s")
    if os.getenv("SEED_DEMO_USERS", "false").strip().lower() not in TRUE_VALUES:
        logger.info("SEED_DEMO_USERS is not enabled; skipping demo accounts.")
        return
    if get_settings().app_env == "production":
        logger.warning("APP_ENV is production; demo accounts are never created in production.")
        return

    from app.db.session import SessionLocal

    with SessionLocal() as db:
        result = seed_demo_users(db, demo_accounts_from_env())
    for email in result["created"]:
        logger.info("Created demo account %s", email)
    for email in result["existing"]:
        logger.info("Demo account %s already exists; kept unchanged", email)


if __name__ == "__main__":
    main()
