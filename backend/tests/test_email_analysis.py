"""Harmless synthetic fixtures for the deterministic offline ruleset."""

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

from app.api import routes
from app.core.security import create_access_token, hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.entities import AnalysisStatus, Case, FinalClassification, InvestigationStatus, Report, RiskAssessment, Role, User
from app.services import analysis_runner
from app.services.email_analysis import EmailParseError, classify_score, parse_eml, score_email


def test_legitimate_message_has_a_low_bounded_explainable_score():
    result = score_email(
        sender_address="colleague@example.test",
        subject="Meeting notes",
        body_text="Here are the notes from today's meeting.",
        urls=["https://intranet.example.test/notes"],
    )
    assert result.score == 0
    assert result.category == "Low"
    assert result.ruleset_version == "ruleset-1.0.0"
    assert result.evidence


def test_suspicious_message_reports_indicators_and_groups_overlapping_url_rules():
    result = score_email(
        sender_address="billing@example.test",
        subject="Urgent: verify your account immediately",
        body_text="Enter your password at http://192.0.2.1/login now.",
        urls=["http://192.0.2.1/login"],
        safe_metadata={
            "reply_to_addresses": ["attacker@elsewhere.test"],
            "reply_to_provenance": "eml.header.Reply-To",
        },
    )
    assert result.score == 95
    assert result.category == "Critical"
    assert 0 <= result.score <= 100
    assert any("credential" in item for item in result.evidence)
    assert any("urgency" in item for item in result.evidence)
    assert any("Reply-To" in item for item in result.evidence)
    assert any("literal IP" in item for item in result.evidence)
    assert sum("literal IP" in item for item in result.evidence) == 1


@pytest.mark.parametrize(
    ("score", "expected"),
    [(0, "Low"), (29, "Low"), (30, "Medium"), (69, "Medium"), (70, "Critical"), (100, "Critical")],
)
def test_configured_category_thresholds_are_deterministic(score, expected):
    assert classify_score(score) == expected


def test_eml_parser_extracts_bounded_headers_body_urls_and_attachment_metadata():
    raw = (
        b"From: Billing <billing@example.test>\r\n"
        b"Reply-To: thief@elsewhere.test\r\n"
        b"Subject: =?utf-8?q?Synthetic_invoice?=\r\n"
        b"MIME-Version: 1.0\r\n"
        b"Content-Type: multipart/mixed; boundary=part\r\n\r\n"
        b"--part\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n"
        b"Please review http://192.0.2.5/invoice\r\n"
        b"--part\r\nContent-Type: application/octet-stream\r\n"
        b"Content-Disposition: attachment; filename=invoice.pdf.exe\r\n\r\n"
        b"harmless attachment bytes\r\n--part--\r\n"
    )
    parsed = parse_eml(raw)
    assert parsed.sender_address == "billing@example.test"
    assert parsed.subject == "Synthetic invoice"
    assert parsed.urls == ["http://192.0.2.5/invoice"]
    assert parsed.safe_metadata["reply_to_addresses"] == ["thief@elsewhere.test"]
    assert parsed.safe_metadata["attachments"][0]["filename"] == "invoice.pdf.exe"
    assert "harmless attachment bytes" not in str(parsed.safe_metadata)
    assert parsed.safe_metadata["url_provenance"] == ["eml.mime.text_plain"]


def test_malformed_or_oversized_eml_fails_without_external_actions():
    parsed = parse_eml(b"From: sender@example.test\r\nSubject: Incomplete\r\n\r\n")
    assert parsed.body_text is None
    with pytest.raises(EmailParseError):
        parse_eml(b"x" * (5 * 1024 * 1024 + 1))


@pytest.fixture()
def api_fixture(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(analysis_runner, "SessionLocal", factory)
    session = factory()
    employee = User(email="risk-employee@example.com", password_hash=hash_password("employee-password-123"), role=Role.EMPLOYEE)
    analyst = User(email="risk-analyst@example.com", password_hash=hash_password("analyst-password-123"), role=Role.ANALYST)
    session.add_all([employee, analyst])
    session.commit()
    tokens = {
        "employee": create_access_token(employee.id, employee.role.value)[0],
        "analyst": create_access_token(analyst.id, analyst.role.value)[0],
    }

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as client:
        yield client, session, tokens, monkeypatch
    app.dependency_overrides.clear()
    session.close()
    engine.dispose()


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def _create_synthetic_report(client, employee_token):
    return client.post(
        "/api/v1/reports",
        headers=_headers(employee_token),
        json={
            "sender_address": "billing@example.com",
            "subject": "Please review this synthetic message",
            "body_text": "Synthetic body with no active content.",
        },
    )


def test_analysis_is_advisory_and_preserves_case_classification(api_fixture):
    client, session, tokens, monkeypatch = api_fixture
    queued = []
    monkeypatch.setattr(routes, "_queue_report_analysis", queued.append)
    response = _create_synthetic_report(client, tokens["employee"])
    assert response.status_code == 201, response.text
    report = session.get(Report, response.json()["id"])
    assert queued == [report.id]
    case = session.scalar(select(Case).where(Case.report_id == report.id))
    case.investigation_status = InvestigationStatus.UNDER_REVIEW
    case.final_classification = FinalClassification.PHISHING
    session.commit()
    assessment = session.scalar(select(RiskAssessment).where(RiskAssessment.case_id == case.id))
    analysis_runner._run_analysis(report.id)
    session.refresh(assessment)
    assert assessment.analysis_status == AnalysisStatus.COMPLETED
    assert assessment.model_version == "ruleset-1.0.0"
    assert 0 <= assessment.score <= 100
    session.refresh(case)
    assert case.investigation_status == InvestigationStatus.UNDER_REVIEW
    assert case.final_classification == FinalClassification.PHISHING
    assert client.post(f"/api/v1/reports/{report.id}/analysis", headers=_headers(tokens["employee"])).status_code == 403
    assert client.post("/api/v1/reports/not-a-report/analysis", headers=_headers(tokens["analyst"])).status_code == 404
    assert client.post(f"/api/v1/reports/{report.id}/analysis", headers=_headers(tokens["analyst"])).status_code == 409


def test_failed_analysis_can_be_retried_once_and_pending_retry_is_conflict(api_fixture):
    client, session, tokens, monkeypatch = api_fixture
    monkeypatch.setattr(routes, "_queue_report_analysis", lambda _report_id: None)
    response = _create_synthetic_report(client, tokens["employee"])
    assert response.status_code == 201, response.text
    report_id = response.json()["id"]
    case = session.scalar(select(Case).where(Case.report_id == report_id))
    assessment = session.scalar(select(RiskAssessment).where(RiskAssessment.case_id == case.id))
    assessment.analysis_status = AnalysisStatus.FAILED
    assessment.failure_reason = "Synthetic test failure"
    session.commit()
    retry = client.post(f"/api/v1/reports/{report_id}/analysis", headers=_headers(tokens["analyst"]))
    assert retry.status_code == 202
    assert retry.json()["analysis_status"] == "Pending"
    assert retry.json()["failure_reason"] is None
    again = client.post(f"/api/v1/reports/{report_id}/analysis", headers=_headers(tokens["analyst"]))
    assert again.status_code == 409
    session.refresh(case)
    assert case.investigation_status == InvestigationStatus.NEW


def test_report_openapi_documents_retry_and_safe_metadata(api_fixture):
    client, _, _, _ = api_fixture
    schema = client.get("/openapi.json").json()
    operation = schema["paths"]["/api/v1/reports/{id}/analysis"]["post"]
    assert operation["responses"]["202"]["description"]
    assert "409" in operation["responses"]
    assert "safe_metadata" in schema["components"]["schemas"]["ReportRead"]["properties"]


def test_json_report_stores_indicator_provenance_and_sanitized_metadata(api_fixture):
    client, session, tokens, monkeypatch = api_fixture
    monkeypatch.setattr(routes, "_queue_report_analysis", lambda _report_id: None)
    response = client.post(
        "/api/v1/reports",
        headers=_headers(tokens["employee"]),
        json={
            "sender_address": "billing@example.com",
            "subject": "Synthetic test message",
            "body_text": "Review http://192.0.2.8/example",
            "reply_to_addresses": ["attacker@elsewhere.com"],
            "safe_headers": {"Message-ID": "<synthetic@example.com>"},
            "attachment_metadata": [
                {"filename": "../../invoice.pdf.exe", "content_type": "application/octet-stream", "size_bytes": 12}
            ],
        },
    )
    assert response.status_code == 201
    metadata = response.json()["safe_metadata"]
    assert metadata["url_provenance"] == ["json.body_text"]
    assert metadata["headers"] == {"message-id": "<synthetic@example.com>"}
    assert metadata["attachments"][0]["filename"] == "invoice.pdf.exe"
    assert metadata["attachments"][0]["source"] == "json.attachment_metadata"
    report = session.get(Report, response.json()["id"])
    assert report.urls == ["http://192.0.2.8/example"]


def test_oversized_json_report_is_rejected_before_creating_records(api_fixture):
    client, session, tokens, _ = api_fixture
    response = client.post(
        "/api/v1/reports",
        headers={**_headers(tokens["employee"]), "Content-Type": "application/json"},
        content=b" " * (2 * 1024 * 1024 + 1),
    )
    assert response.status_code == 413
    assert session.scalar(select(Report)) is None


def test_analysis_failure_keeps_report_case_and_investigation_state(api_fixture, monkeypatch):
    client, session, tokens, _ = api_fixture
    monkeypatch.setattr(routes, "_queue_report_analysis", lambda _report_id: None)
    response = _create_synthetic_report(client, tokens["employee"])
    report = session.get(Report, response.json()["id"])
    case = session.scalar(select(Case).where(Case.report_id == report.id))
    assessment = session.scalar(select(RiskAssessment).where(RiskAssessment.case_id == case.id))
    monkeypatch.setattr(analysis_runner, "score_email", lambda **_kwargs: (_ for _ in ()).throw(ValueError("synthetic")))
    analysis_runner._run_analysis(report.id)
    session.refresh(report)
    session.refresh(case)
    session.refresh(assessment)
    assert session.get(Report, report.id) is not None
    assert assessment.analysis_status == AnalysisStatus.FAILED
    assert assessment.failure_reason == "Analysis could not be completed safely."
    assert case.investigation_status == InvestigationStatus.NEW
    assert case.final_classification is None
