"""IT-01 to IT-03: migrations and database constraints on PostgreSQL (issue #69)."""

from pathlib import Path

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.core.security import hash_password
from app.models.entities import Case, Role, User

BACKEND_DIR = Path(__file__).resolve().parents[1]


def test_it01_migrations_create_every_table_and_reach_head(engine):
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    config = Config()
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    head = ScriptDirectory.from_config(config).get_current_head()

    with engine.connect() as connection:
        current = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    tables = set(inspect(engine).get_table_names())

    assert current == head
    assert {"users", "reports", "cases", "risk_assessments", "case_history"} <= tables
    report_columns = {column["name"] for column in inspect(engine).get_columns("reports")}
    assert "safe_metadata" in report_columns  # added by migration 0002


def test_it02_postgresql_enforces_unique_user_email(db_session):
    db_session.add(User(email="dup@example.com", password_hash=hash_password("dup-password-123"), role=Role.EMPLOYEE))
    db_session.commit()
    db_session.add(User(email="dup@example.com", password_hash=hash_password("dup-password-456"), role=Role.ANALYST))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
    assert db_session.query(User).filter(User.email == "dup@example.com").count() == 1


def test_it03_postgresql_enforces_foreign_keys(db_session):
    # The in-memory SQLite database used by the unit tests does not check foreign
    # keys by default; PostgreSQL must reject a case that points to no report.
    db_session.add(Case(report_id="00000000-0000-0000-0000-000000000000"))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
    assert db_session.query(Case).count() == 0
