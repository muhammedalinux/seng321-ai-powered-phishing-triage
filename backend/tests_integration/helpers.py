"""Shared accounts, sample reports and API helpers for the integration tests."""

from __future__ import annotations

import time

import pytest

EMPLOYEE = {"email": "it.employee@example.com", "password": "it-employee-password-1", "role": "Employee"}
OTHER_EMPLOYEE = {"email": "it.other@example.com", "password": "it-other-password-12", "role": "Employee"}
ANALYST = {"email": "it.analyst@example.com", "password": "it-analyst-password-1", "role": "Analyst"}


def login(client, account: dict) -> dict[str, str]:
    response = client.post("/api/v1/auth/login", json={"email": account["email"], "password": account["password"]})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def wait_for_analysis(client, analyst_headers: dict[str, str], case_id: str, timeout: float = 20.0) -> dict:
    """Poll the case until the background worker has finished the analysis."""
    deadline = time.monotonic() + timeout
    while True:
        response = client.get(f"/api/v1/cases/{case_id}", headers=analyst_headers)
        assert response.status_code == 200, response.text
        body = response.json()
        if body["risk_assessment"]["analysis_status"] != "Pending":
            return body
        if time.monotonic() > deadline:
            pytest.fail(f"Analysis for case {case_id} was still Pending after {timeout} seconds")
        time.sleep(0.2)


# Synthetic phishing sample. Expected score: credential rule 30 (subject),
# urgency rule 15 (subject) and a literal IP address URL 30 = 75, Critical.
PHISHING_REPORT = {
    "sender_address": "it-desk@lookalike.example",
    "subject": "Urgent: password reset required",
    "body_text": "Your mailbox will be closed. Confirm at http://192.0.2.10/reset today.",
    "urls": [],
}

# Synthetic harmless sample with no indicators. Expected score 0, Low.
HARMLESS_REPORT = {
    "sender_address": "newsletter@example.com",
    "subject": "Team lunch on Friday",
    "body_text": "Pizza at noon in the second floor kitchen.",
    "urls": [],
}


def submit_report(client, employee_headers: dict[str, str], payload: dict | None = None) -> dict:
    response = client.post("/api/v1/reports", json=payload or PHISHING_REPORT, headers=employee_headers)
    assert response.status_code == 201, response.text
    return response.json()
