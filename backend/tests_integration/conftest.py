"""Fixtures for the PostgreSQL integration tests (issue #69).

These tests use the real application wiring: the FastAPI app, the SQLAlchemy
session factory, the Alembic migrations and the background analysis worker all
talk to one PostgreSQL database. Nothing is mocked.

The database named in DATABASE_URL is migrated down and up again and emptied
before every test, so it must be a dedicated test database. Its name has to
contain "test" (for example ``phishing_triage_test``); any other database is
refused to protect real data.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from tests_integration.helpers import ANALYST, EMPLOYEE, OTHER_EMPLOYEE, login

BACKEND_DIR = Path(__file__).resolve().parents[1]
TABLES = ("case_history", "risk_assessments", "cases", "reports", "users")


def pytest_configure(config: pytest.Config) -> None:
    url = os.getenv("DATABASE_URL", "")
    if not url.startswith("postgresql"):
        raise pytest.UsageError(
            "Integration tests need DATABASE_URL to point to a PostgreSQL test database, e.g. "
            "postgresql://phishing_user:phishing_pass@localhost:5432/phishing_triage_test"
        )
    database_name = urlsplit(url).path.lstrip("/")
    if "test" not in database_name.lower():
        raise pytest.UsageError(
            f"Refusing to run against database '{database_name}': integration tests empty the "
            "database, so its name must contain 'test'."
        )


@pytest.fixture(scope="session")
def engine():
    """Migrate the test database from scratch (down to base, up to head)."""
    from alembic import command
    from alembic.config import Config

    from app.db.session import engine as app_engine

    alembic_config = Config()
    alembic_config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")
    yield app_engine
    app_engine.dispose()


@pytest.fixture(autouse=True)
def clean_database(engine) -> Iterator[None]:
    from sqlalchemy import text

    with engine.begin() as connection:
        connection.execute(text(f"TRUNCATE {', '.join(TABLES)} CASCADE"))
    yield


@pytest.fixture()
def db_session(engine):
    from app.db.session import SessionLocal

    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def users(db_session) -> dict[str, dict]:
    """Create the test accounts the same way the CLI does: Argon2 hashes in PostgreSQL."""
    from app.core.security import hash_password
    from app.models.entities import Role, User

    accounts = {"employee": dict(EMPLOYEE), "other": dict(OTHER_EMPLOYEE), "analyst": dict(ANALYST)}
    for account in accounts.values():
        db_session.add(
            User(email=account["email"], password_hash=hash_password(account["password"]), role=Role(account["role"]))
        )
    db_session.commit()
    for account in accounts.values():
        account["id"] = db_session.query(User.id).filter(User.email == account["email"]).scalar()
    return accounts


@pytest.fixture()
def client(engine):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def headers(client, users) -> dict[str, dict[str, str]]:
    return {key: login(client, account) for key, account in users.items()}
