"""Issue #48 auth, report persistence, ownership, and case access tests."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from sqlalchemy import create_engine

from app.core.security import create_access_token, hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.entities import Case, CaseHistory, Report, RiskAssessment, Role, User


@pytest.fixture()
def client_and_session() -> Iterator[tuple[TestClient, Session]]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    connection = engine.connect()
    from sqlalchemy.orm import sessionmaker

    factory = sessionmaker(bind=connection, expire_on_commit=False)
    session = factory()

    employee = User(email="employee@example.com", password_hash=hash_password("employee-password-123"), role=Role.EMPLOYEE)
    other_employee = User(email="other@example.com", password_hash=hash_password("other-password-123"), role=Role.EMPLOYEE)
    analyst = User(email="analyst@example.com", password_hash=hash_password("analyst-password-123"), role=Role.ANALYST)
    administrator = User(email="admin@example.com", password_hash=hash_password("admin-password-123"), role=Role.ADMINISTRATOR)
    session.add_all([employee, other_employee, analyst, administrator])
    session.commit()

    def override_get_db():
        yield session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client, session
    finally:
        app.dependency_overrides.clear()
        session.close()
        connection.close()
        engine.dispose()


@pytest.fixture()
def tokens(client_and_session):
    _, session = client_and_session
    users = {user.email: user for user in session.scalars(select(User)).all()}
    return {
        email.split("@")[0]: create_access_token(user.id, user.role.value)[0]
        for email, user in users.items()
    }


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def sample_report() -> dict:
    return {
        "sender_address": "billing@sender.example",
        "subject": "Please review this message",
        "body_text": "Synthetic email body",
        "urls": ["https://example.test/path"],
    }


def test_login_uses_generic_authentication_errors(client_and_session):
    client, _ = client_and_session
    valid = client.post("/api/v1/auth/login", json={"email": "employee@example.com", "password": "employee-password-123"})
    invalid = client.post("/api/v1/auth/login", json={"email": "employee@example.com", "password": "wrong-password"})
    unknown = client.post("/api/v1/auth/login", json={"email": "unknown@example.com", "password": "wrong-password"})
    assert valid.status_code == 200
    assert valid.json()["token_type"] == "Bearer"
    assert valid.json()["role"] == "Employee"
    assert invalid.status_code == unknown.status_code == 401
    assert invalid.json() == unknown.json()


def test_report_creation_commits_exactly_one_case_and_pending_assessment(client_and_session, tokens):
    client, session = client_and_session
    response = client.post("/api/v1/reports", json=sample_report(), headers=auth(tokens["employee"]))
    assert response.status_code == 201
    result = response.json()
    assert result["submitter_attribution_status"] == "Verified"
    assert result["investigation_status"] == "New"
    report = session.get(Report, result["id"])
    assert report is not None
    assert session.scalar(select(func.count(Case.id)).where(Case.report_id == report.id)) == 1
    case = session.scalar(select(Case).where(Case.report_id == report.id))
    assert session.scalar(select(func.count(RiskAssessment.id)).where(RiskAssessment.case_id == case.id)) == 1
    assessment = session.scalar(select(RiskAssessment).where(RiskAssessment.case_id == case.id))
    assert assessment.analysis_status.value == "Pending"
    assert session.scalar(select(func.count(CaseHistory.id)).where(CaseHistory.case_id == case.id)) == 1


def test_invalid_report_has_no_partial_records(client_and_session, tokens):
    client, session = client_and_session
    invalid = {**sample_report(), "subject": "  "}
    response = client.post("/api/v1/reports", json=invalid, headers=auth(tokens["employee"]))
    assert response.status_code == 400
    assert session.scalar(select(func.count(Report.id))) == 0
    assert session.scalar(select(func.count(Case.id))) == 0
    assert session.scalar(select(func.count(RiskAssessment.id))) == 0


def test_report_ownership_and_analyst_access_are_separated(client_and_session, tokens):
    client, _ = client_and_session
    created = client.post("/api/v1/reports", json=sample_report(), headers=auth(tokens["employee"]))
    report_id = created.json()["id"]
    assert client.get(f"/api/v1/reports/{report_id}", headers=auth(tokens["other"])).status_code == 403
    assert client.get(f"/api/v1/reports/{report_id}", headers=auth(tokens["analyst"])).status_code == 200
    assert client.get("/api/v1/cases", headers=auth(tokens["employee"])).status_code == 403
    assert client.get("/api/v1/cases", headers=auth(tokens["analyst"])).status_code == 200
    assert client.get("/api/v1/cases", headers=auth(tokens["admin"])).status_code == 403
    case_id = created.json()["case_id"]
    case = client.get(f"/api/v1/cases/{case_id}", headers=auth(tokens["analyst"]))
    assert case.status_code == 200
    assert case.json()["risk_assessment"]["analysis_status"] == "Pending"
    assert case.json()["risk_assessment"]["score"] is None
    assert client.get(f"/api/v1/cases/{case_id}", headers=auth(tokens["employee"])).status_code == 403
    pending = client.get("/api/v1/cases?analysis_status=Pending", headers=auth(tokens["analyst"]))
    combined = client.get(
        "/api/v1/cases?analysis_status=Pending&risk_category=Low", headers=auth(tokens["analyst"])
    )
    invalid_filter = client.get("/api/v1/cases?risk_category=High", headers=auth(tokens["analyst"]))
    assert pending.json()["total"] == 1
    assert combined.json()["total"] == 0
    assert invalid_filter.status_code == 400


def test_analyst_case_review_notes_and_history_are_persisted(client_and_session, tokens):
    client, session = client_and_session
    created = client.post("/api/v1/reports", json=sample_report(), headers=auth(tokens["employee"]))
    case_id = created.json()["case_id"]

    employee_patch = client.patch(
        f"/api/v1/cases/{case_id}",
        json={"investigation_status": "Under Review"},
        headers=auth(tokens["employee"]),
    )
    assert employee_patch.status_code == 403
    transition = client.patch(
        f"/api/v1/cases/{case_id}",
        json={"investigation_status": "Under Review"},
        headers=auth(tokens["analyst"]),
    )
    assert transition.status_code == 200
    assert transition.json()["investigation_status"] == "Under Review"

    missing_verdict = client.patch(
        f"/api/v1/cases/{case_id}",
        json={"investigation_status": "Resolved"},
        headers=auth(tokens["analyst"]),
    )
    assert missing_verdict.status_code == 400

    note = client.post(
        f"/api/v1/cases/{case_id}/notes",
        json={"note_text": "Synthetic test note."},
        headers=auth(tokens["analyst"]),
    )
    assert note.status_code == 201
    assert note.json()["action_type"] == "NoteAdded"
    blank_note = client.post(
        f"/api/v1/cases/{case_id}/notes",
        json={"note_text": " "},
        headers=auth(tokens["analyst"]),
    )
    assert blank_note.status_code == 400

    resolved = client.patch(
        f"/api/v1/cases/{case_id}",
        json={"investigation_status": "Resolved", "final_classification": "Inconclusive"},
        headers=auth(tokens["analyst"]),
    )
    assert resolved.status_code == 200
    assert resolved.json()["final_classification"] == "Inconclusive"
    immutable = client.patch(
        f"/api/v1/cases/{case_id}",
        json={"final_classification": "Phishing"},
        headers=auth(tokens["analyst"]),
    )
    assert immutable.status_code == 409
    history = client.get(f"/api/v1/cases/{case_id}/history", headers=auth(tokens["analyst"]))
    assert history.status_code == 200
    actions = [entry["action_type"] for entry in history.json()]
    assert actions.count("ReportCreated") == 1
    assert actions.count("StatusChanged") == 2
    assert actions.count("NoteAdded") == 1
    assert actions.count("ClassificationSet") == 1
    assert client.get(f"/api/v1/cases/{case_id}/history", headers=auth(tokens["employee"])).status_code == 403
    assert session.get(Case, case_id).final_classification.value == "Inconclusive"


def test_missing_malformed_and_expired_tokens_return_401(client_and_session):
    client, _ = client_and_session
    no_token = client.get("/api/v1/reports")
    malformed = client.get("/api/v1/reports", headers=auth("not-a-jwt"))
    expired_token = client.get(
        "/api/v1/reports",
        headers={"Authorization": "Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJub25lIiwiZXhwIjoxfQ.bad"},
    )
    assert [no_token.status_code, malformed.status_code, expired_token.status_code] == [401, 401, 401]


def test_unsupported_report_media_type_returns_415_without_records(client_and_session, tokens):
    client, session = client_and_session
    response = client.post("/api/v1/reports", content="sender", headers={**auth(tokens["employee"]), "Content-Type": "text/plain"})
    assert response.status_code == 415
    assert session.scalar(select(func.count(Report.id))) == 0


def test_eml_upload_extracts_safe_text_and_creates_pending_case(client_and_session, tokens):
    client, session = client_and_session
    message = (
        b"From: Billing <billing@example.com>\r\n"
        b"Subject: Synthetic invoice\r\n"
        b"Content-Type: text/plain; charset=utf-8\r\n\r\n"
        b"Please review this harmless fixture.\r\n"
    )
    response = client.post(
        "/api/v1/reports",
        files={"eml_file": ("sample.eml", message, "message/rfc822")},
        headers=auth(tokens["employee"]),
    )
    assert response.status_code == 201
    body = response.json()
    assert body["received_content"]["sender_address"] == "billing@example.com"
    assert body["received_content"]["body_text"] == "Please review this harmless fixture."
    case = session.scalar(select(Case).where(Case.report_id == body["id"]))
    assert case is not None
    assert case.risk_assessment.analysis_status.value == "Pending"


def test_eml_rejects_non_eml_and_over_limit_uploads(client_and_session, tokens):
    client, session = client_and_session
    headers = auth(tokens["employee"])
    unsupported = client.post(
        "/api/v1/reports",
        files={"eml_file": ("sample.exe", b"not executable content", "application/octet-stream")},
        headers=headers,
    )
    oversized = client.post(
        "/api/v1/reports",
        files={"eml_file": ("sample.eml", b"x" * (5 * 1024 * 1024 + 1), "message/rfc822")},
        headers=headers,
    )
    assert unsupported.status_code == 415
    assert oversized.status_code == 413
    assert session.scalar(select(func.count(Report.id))) == 0


def test_report_transaction_rolls_back_when_assessment_insert_fails(client_and_session, tokens):
    client, session = client_and_session

    def fail_before_insert(*_args, **_kwargs):
        raise SQLAlchemyError("simulated database failure")

    event.listen(RiskAssessment, "before_insert", fail_before_insert)
    try:
        response = client.post("/api/v1/reports", json=sample_report(), headers=auth(tokens["employee"]))
    finally:
        event.remove(RiskAssessment, "before_insert", fail_before_insert)
    assert response.status_code == 500
    assert session.scalar(select(func.count(Report.id))) == 0
    assert session.scalar(select(func.count(Case.id))) == 0
    assert session.scalar(select(func.count(RiskAssessment.id))) == 0


def test_openapi_lists_issue_48_routes_and_both_report_content_types(client_and_session):
    client, _ = client_and_session
    schema = client.get("/openapi.json").json()
    paths = schema["paths"]
    assert "/api/v1/auth/login" in paths
    assert "/api/v1/reports" in paths
    assert "/api/v1/reports/{id}" in paths
    assert "/api/v1/cases" in paths
    assert "/api/v1/cases/{id}" in paths
    content = paths["/api/v1/reports"]["post"]["requestBody"]["content"]
    assert set(content) == {"application/json", "multipart/form-data"}
    assert "ReportCreate" in schema["components"]["schemas"]
