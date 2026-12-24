"""IT-04 to IT-10: the main workflow through the API with PostgreSQL (issue #69).

Employee signs in -> reports a suspicious email -> the background worker scores
it -> an analyst reviews the case and records the final decision.
"""

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.models.entities import (
    AnalysisStatus,
    Case,
    CaseHistory,
    FinalClassification,
    InvestigationStatus,
    Report,
    RiskAssessment,
    User,
)
from tests_integration.helpers import HARMLESS_REPORT, PHISHING_REPORT, submit_report, wait_for_analysis


def test_it04_login_checks_argon2_hash_stored_in_postgresql(client, users):
    employee = users["employee"]

    valid = client.post("/api/v1/auth/login", json={"email": employee["email"], "password": employee["password"]})
    upper_case_email = client.post(
        "/api/v1/auth/login", json={"email": employee["email"].upper(), "password": employee["password"]}
    )
    wrong_password = client.post("/api/v1/auth/login", json={"email": employee["email"], "password": "wrong-password-1"})
    unknown_user = client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "wrong-password-1"})

    assert valid.status_code == 200
    assert valid.json()["role"] == "Employee"
    assert valid.json()["token_type"] == "Bearer"
    assert upper_case_email.status_code == 200
    assert wrong_password.status_code == 401
    assert unknown_user.status_code == 401
    assert wrong_password.json() == unknown_user.json() == {"code": 401, "message": "Invalid email or password."}


def test_it05_json_report_is_stored_and_scored_in_postgresql(client, headers, users, db_session):
    report = submit_report(client, headers["employee"], PHISHING_REPORT)

    assert report["investigation_status"] == "New"
    assert report["received_content"]["urls"] == ["http://192.0.2.10/reset"]

    case = wait_for_analysis(client, headers["analyst"], report["case_id"])
    assessment = case["risk_assessment"]
    assert assessment["analysis_status"] == "Completed"
    assert assessment["score"] == 75
    assert assessment["risk_category"] == "Critical"
    assert assessment["model_version"] == "ruleset-1.0.0"
    assert any("credential-request rule" in item for item in assessment["evidence"])
    assert any("urgency rule" in item for item in assessment["evidence"])
    assert any("literal IP address" in item and "link was not visited" in item for item in assessment["evidence"])

    # Read the rows back with a separate session: the worker's commit is visible in PostgreSQL.
    stored_report = db_session.get(Report, report["id"])
    stored_case = db_session.scalar(select(Case).where(Case.report_id == report["id"]))
    stored_assessment = db_session.scalar(select(RiskAssessment).where(RiskAssessment.case_id == stored_case.id))
    created = db_session.scalars(select(CaseHistory).where(CaseHistory.case_id == stored_case.id)).all()

    assert stored_report.submitter_id == users["employee"]["id"]
    assert stored_report.safe_metadata["source"] == "json"
    assert stored_assessment.analysis_status == AnalysisStatus.COMPLETED
    assert stored_assessment.score == 75
    assert stored_assessment.completed_at is not None
    assert [entry.action_type for entry in created] == ["ReportCreated"]


def test_it06_eml_upload_is_parsed_stored_and_scored(client, headers):
    eml = (
        b"From: Payroll Team <payroll@lookalike.example>\r\n"
        b"To: employee@example.com\r\n"
        b"Reply-To: refunds@other-domain.example\r\n"
        b"Subject: Salary update\r\n"
        b"Authentication-Results: mx.example.com; spf=fail\r\n"
        b"Content-Type: text/plain; charset=utf-8\r\n"
        b"\r\n"
        b"Please confirm your payment details at https://pay.example.com/update\r\n"
    )
    response = client.post(
        "/api/v1/reports",
        files={"eml_file": ("salary-update.eml", eml, "message/rfc822")},
        headers=headers["employee"],
    )
    assert response.status_code == 201, response.text
    report = response.json()

    assert report["received_content"]["sender_address"] == "payroll@lookalike.example"
    assert report["received_content"]["subject"] == "Salary update"
    assert report["safe_metadata"]["source"] == "eml"
    assert report["safe_metadata"]["reply_to_addresses"] == ["refunds@other-domain.example"]

    # credential rule 30 ("payment details") + reply-to domain mismatch 20 = 50, Medium.
    case = wait_for_analysis(client, headers["analyst"], report["case_id"])
    assert case["risk_assessment"]["analysis_status"] == "Completed"
    assert case["risk_assessment"]["score"] == 50
    assert case["risk_assessment"]["risk_category"] == "Medium"


def test_it07_analyst_review_and_final_decision_are_persisted(client, headers, users, engine):
    report = submit_report(client, headers["employee"], PHISHING_REPORT)
    case_id = report["case_id"]
    wait_for_analysis(client, headers["analyst"], case_id)
    analyst = headers["analyst"]

    queue = client.get("/api/v1/cases", params={"risk_category": "Critical"}, headers=analyst)
    assert queue.status_code == 200
    assert [item["id"] for item in queue.json()["items"]] == [case_id]

    start = client.patch(f"/api/v1/cases/{case_id}", json={"investigation_status": "Under Review"}, headers=analyst)
    note = client.post(
        f"/api/v1/cases/{case_id}/notes",
        json={"note_text": "Sender domain is a look-alike; link points to a raw IP address."},
        headers=analyst,
    )
    resolve = client.patch(
        f"/api/v1/cases/{case_id}",
        json={"investigation_status": "Resolved", "final_classification": "Phishing"},
        headers=analyst,
    )
    assert start.status_code == 200 and start.json()["investigation_status"] == "Under Review"
    assert note.status_code == 201
    assert resolve.status_code == 200
    assert resolve.json()["investigation_status"] == "Resolved"
    assert resolve.json()["final_classification"] == "Phishing"

    history = client.get(f"/api/v1/cases/{case_id}/history", headers=analyst).json()
    actions = [entry["action_type"] for entry in history]
    assert actions[0] == "ReportCreated"
    assert sorted(actions) == sorted(["ReportCreated", "StatusChanged", "NoteAdded", "StatusChanged", "ClassificationSet"])
    assert actions.index("NoteAdded") > actions.index("StatusChanged")
    assert all(entry["actor_id"] == users["analyst"]["id"] for entry in history[1:])

    # A resolved case is closed: the decision cannot be changed afterwards.
    change = client.patch(f"/api/v1/cases/{case_id}", json={"final_classification": "Legitimate"}, headers=analyst)
    assert change.status_code == 409

    # Read the decision with a brand-new connection, as a restarted service would.
    fresh_engine = create_engine(engine.url)
    try:
        with Session(fresh_engine) as fresh:
            stored = fresh.get(Case, case_id)
            assert stored.investigation_status == InvestigationStatus.RESOLVED
            assert stored.final_classification == FinalClassification.PHISHING
            assert fresh.query(CaseHistory).filter(CaseHistory.case_id == case_id).count() == 5
    finally:
        fresh_engine.dispose()


def test_it08_employees_only_see_their_own_reports(client, headers):
    own = submit_report(client, headers["employee"], PHISHING_REPORT)
    other = submit_report(client, headers["other"], HARMLESS_REPORT)

    employee_list = client.get("/api/v1/reports", headers=headers["employee"]).json()
    other_list = client.get("/api/v1/reports", headers=headers["other"]).json()
    analyst_list = client.get("/api/v1/reports", headers=headers["analyst"]).json()

    assert [item["id"] for item in employee_list["items"]] == [own["id"]]
    assert employee_list["total"] == 1
    assert [item["id"] for item in other_list["items"]] == [other["id"]]
    assert other_list["total"] == 1
    assert {item["id"] for item in analyst_list["items"]} == {own["id"], other["id"]}
    assert analyst_list["total"] == 2

    # Direct access to another employee's report is refused.
    assert client.get(f"/api/v1/reports/{other['id']}", headers=headers["employee"]).status_code == 403


def test_it09_roles_are_enforced_with_real_tokens(client, headers):
    report = submit_report(client, headers["employee"], HARMLESS_REPORT)

    assert client.get("/api/v1/cases").status_code == 401
    assert client.get("/api/v1/cases", headers={"Authorization": "Bearer not-a-jwt"}).status_code == 401
    assert client.get("/api/v1/cases", headers=headers["employee"]).status_code == 403
    assert client.get(f"/api/v1/cases/{report['case_id']}", headers=headers["employee"]).status_code == 403
    assert client.post("/api/v1/reports", json=HARMLESS_REPORT, headers=headers["analyst"]).status_code == 403
    assert (
        client.patch(
            f"/api/v1/cases/{report['case_id']}", json={"investigation_status": "Under Review"}, headers=headers["employee"]
        ).status_code
        == 403
    )

    # The low-risk report still gets a completed analysis with an explanation.
    case = wait_for_analysis(client, headers["analyst"], report["case_id"])
    assert case["risk_assessment"]["score"] == 0
    assert case["risk_assessment"]["risk_category"] == "Low"
    assert case["risk_assessment"]["evidence"] == ["No configured phishing indicators were detected in the available content"]


def test_it10_token_of_a_deactivated_user_is_rejected(client, headers, users, db_session):
    assert client.get("/api/v1/reports", headers=headers["employee"]).status_code == 200

    employee = db_session.get(User, users["employee"]["id"])
    employee.active = False
    db_session.commit()

    # The token is still validly signed, but the account lookup in PostgreSQL fails.
    assert client.get("/api/v1/reports", headers=headers["employee"]).status_code == 401
    relogin = client.post(
        "/api/v1/auth/login", json={"email": users["employee"]["email"], "password": users["employee"]["password"]}
    )
    assert relogin.status_code == 401
