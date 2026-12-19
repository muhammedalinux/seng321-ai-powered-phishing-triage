"""IT-11 to IT-15: error scenarios and rollback on PostgreSQL (issue #69)."""

from sqlalchemy import func, select

from app.models.entities import AnalysisStatus, Case, CaseHistory, InvestigationStatus, Report, RiskAssessment
from tests_integration.helpers import PHISHING_REPORT, submit_report, wait_for_analysis

UNKNOWN_ID = "00000000-0000-0000-0000-000000000000"


def _row_counts(db_session) -> dict[str, int]:
    return {
        model.__tablename__: db_session.scalar(select(func.count()).select_from(model))
        for model in (Report, Case, RiskAssessment, CaseHistory)
    }


def test_it11_invalid_report_is_rejected_and_nothing_is_stored(client, headers, db_session):
    invalid = {**PHISHING_REPORT, "sender_address": "not-an-email"}
    blank_subject = {**PHISHING_REPORT, "subject": "   "}

    first = client.post("/api/v1/reports", json=invalid, headers=headers["employee"])
    second = client.post("/api/v1/reports", json=blank_subject, headers=headers["employee"])
    wrong_type = client.post(
        "/api/v1/reports",
        files={"eml_file": ("invoice.pdf", b"%PDF-1.4", "application/pdf")},
        headers=headers["employee"],
    )

    assert first.status_code == 400
    assert first.json()["code"] == 400
    assert second.status_code == 400
    assert wrong_type.status_code == 415
    assert _row_counts(db_session) == {"reports": 0, "cases": 0, "risk_assessments": 0, "case_history": 0}


def test_it12_invalid_lifecycle_change_leaves_the_case_unchanged(client, headers, db_session):
    report = submit_report(client, headers["employee"])
    case_id = report["case_id"]
    wait_for_analysis(client, headers["analyst"], case_id)
    before = _row_counts(db_session)

    skip_review = client.patch(
        f"/api/v1/cases/{case_id}",
        json={"investigation_status": "Resolved", "final_classification": "Phishing"},
        headers=headers["analyst"],
    )

    assert skip_review.status_code == 409
    assert skip_review.json() == {"code": 409, "message": "Invalid case lifecycle transition."}
    db_session.expire_all()
    stored = db_session.get(Case, case_id)
    assert stored.investigation_status == InvestigationStatus.NEW
    assert stored.final_classification is None
    assert _row_counts(db_session) == before


def test_it13_case_cannot_be_resolved_without_a_final_classification(client, headers, db_session):
    report = submit_report(client, headers["employee"])
    case_id = report["case_id"]
    wait_for_analysis(client, headers["analyst"], case_id)
    client.patch(f"/api/v1/cases/{case_id}", json={"investigation_status": "Under Review"}, headers=headers["analyst"])

    response = client.patch(f"/api/v1/cases/{case_id}", json={"investigation_status": "Resolved"}, headers=headers["analyst"])

    assert response.status_code == 400
    assert response.json()["message"] == "Final classification is required to resolve a case."
    db_session.expire_all()
    assert db_session.get(Case, case_id).investigation_status == InvestigationStatus.UNDER_REVIEW


def test_it14_unknown_ids_return_404_with_the_standard_error_body(client, headers):
    analyst = headers["analyst"]

    responses = [
        client.get(f"/api/v1/cases/{UNKNOWN_ID}", headers=analyst),
        client.patch(f"/api/v1/cases/{UNKNOWN_ID}", json={"investigation_status": "Under Review"}, headers=analyst),
        client.post(f"/api/v1/cases/{UNKNOWN_ID}/notes", json={"note_text": "check"}, headers=analyst),
        client.get(f"/api/v1/cases/{UNKNOWN_ID}/history", headers=analyst),
        client.get(f"/api/v1/reports/{UNKNOWN_ID}", headers=analyst),
    ]

    for response in responses:
        assert response.status_code == 404
        assert response.json()["code"] == 404
        assert response.json()["message"].endswith("not found.")


def test_it15_failed_analysis_can_be_retried_by_an_analyst(client, headers, db_session):
    report = submit_report(client, headers["employee"])
    case_id = report["case_id"]
    wait_for_analysis(client, headers["analyst"], case_id)

    # Only a failed analysis may be retried.
    not_failed = client.post(f"/api/v1/reports/{report['id']}/analysis", headers=headers["analyst"])
    assert not_failed.status_code == 409

    # Simulate a failure recorded by the worker, then retry through the API.
    assessment = db_session.scalar(select(RiskAssessment).where(RiskAssessment.case_id == case_id))
    assessment.analysis_status = AnalysisStatus.FAILED
    assessment.score = None
    assessment.risk_category = None
    assessment.evidence = []
    assessment.failure_reason = "Analysis could not be completed safely."
    db_session.commit()

    employee_retry = client.post(f"/api/v1/reports/{report['id']}/analysis", headers=headers["employee"])
    retry = client.post(f"/api/v1/reports/{report['id']}/analysis", headers=headers["analyst"])

    assert employee_retry.status_code == 403
    assert retry.status_code == 202
    case = wait_for_analysis(client, headers["analyst"], case_id)
    assert case["risk_assessment"]["analysis_status"] == "Completed"
    assert case["risk_assessment"]["score"] == 75
    assert case["risk_assessment"]["failure_reason"] is None
