"""Issue #68: demo account seeding must be idempotent and never run in production."""

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import seed
from app.core.config import clear_settings_cache
from app.core.security import verify_password
from app.db.base import Base
from app.models.entities import Role, User
from app.seed import DemoAccount, demo_accounts_from_env, seed_demo_users


@pytest.fixture()
def session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db:
        yield db
    engine.dispose()


ACCOUNTS = [
    DemoAccount("Demo.Employee@example.com", "employee-demo-password", Role.EMPLOYEE),
    DemoAccount("demo.analyst@example.com", "analyst-demo-password", Role.ANALYST),
]


def test_seed_creates_accounts_with_hashed_passwords(session):
    result = seed_demo_users(session, ACCOUNTS)

    assert result == {"created": ["demo.employee@example.com", "demo.analyst@example.com"], "existing": []}
    users = {user.email: user for user in session.scalars(select(User)).all()}
    assert users["demo.employee@example.com"].role == Role.EMPLOYEE
    assert users["demo.analyst@example.com"].role == Role.ANALYST
    assert users["demo.analyst@example.com"].password_hash != "analyst-demo-password"
    assert verify_password("analyst-demo-password", users["demo.analyst@example.com"].password_hash)


def test_seed_is_idempotent_and_keeps_existing_accounts(session):
    seed_demo_users(session, ACCOUNTS)
    original_hash = session.scalar(select(User.password_hash).where(User.email == "demo.analyst@example.com"))

    changed = [DemoAccount("demo.analyst@example.com", "a-different-password", Role.ADMINISTRATOR)]
    result = seed_demo_users(session, changed)

    assert result == {"created": [], "existing": ["demo.analyst@example.com"]}
    assert len(session.scalars(select(User)).all()) == 2
    analyst = session.scalar(select(User).where(User.email == "demo.analyst@example.com"))
    assert analyst.password_hash == original_hash
    assert analyst.role == Role.ANALYST


def test_seed_rejects_short_passwords(session):
    with pytest.raises(ValueError):
        seed_demo_users(session, [DemoAccount("short@example.com", "short", Role.EMPLOYEE)])


def test_demo_accounts_read_environment(monkeypatch):
    monkeypatch.setenv("DEMO_ANALYST_EMAIL", "custom.analyst@example.com")
    accounts = {account.role: account for account in demo_accounts_from_env()}
    assert accounts[Role.ANALYST].email == "custom.analyst@example.com"
    assert accounts[Role.EMPLOYEE].email == "demo.employee@example.com"


def test_main_skips_when_seeding_disabled(monkeypatch, caplog):
    monkeypatch.delenv("SEED_DEMO_USERS", raising=False)
    caplog.set_level("INFO")
    seed.main()
    assert "skipping demo accounts" in caplog.text


def test_main_never_seeds_in_production(monkeypatch, caplog):
    monkeypatch.setenv("SEED_DEMO_USERS", "true")
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", "x" * 40)
    clear_settings_cache()
    caplog.set_level("INFO")
    try:
        seed.main()
    finally:
        clear_settings_cache()
    assert "never created in production" in caplog.text
