"""E2E-01 to E2E-04: browser tests of the critical workflows (issue #69).

E2E-01 is the main flow the jury will see: an employee reports a suspicious
email, the system scores it, and an analyst reviews it and records the final
decision. The others cover a sign-in error, a report the API rejects, and the
.eml upload path. All data is synthetic.
"""

from playwright.sync_api import Page, expect

from helpers import ANALYST, BASE_URL, EMPLOYEE, sign_in, sign_out


def test_e2e01_report_analysis_review_and_decision(page: Page, run_id: str, shot) -> None:
    subject = f"Urgent: password reset required [E2E {run_id}]"
    note = f"Look-alike sender and raw IP link. Confirmed phishing. [E2E {run_id}]"

    # 1. Employee reports the email.
    sign_in(page, EMPLOYEE)
    expect(page.get_by_role("button", name="Case Queue", exact=True)).to_have_count(0)
    page.get_by_label("Suspicious Sender Address").fill("it-desk@lookalike.example")
    page.get_by_label("Email Subject").fill(subject)
    page.get_by_label("Email Body").fill("Your mailbox will be closed. Confirm at http://192.0.2.10/reset today.")
    report_form = page.get_by_role("region", name="Report Suspicious Email")
    expect(report_form.get_by_text("hxxp://192[.]0[.]2[.]10/reset")).to_be_visible()
    page.get_by_role("button", name="Submit for Analysis").click()
    expect(page.get_by_text("Report accepted and case")).to_be_visible()
    my_report = page.get_by_role("row").filter(has_text=subject)
    expect(my_report).to_be_visible()
    expect(my_report).to_contain_text("New")
    shot(page, "1-employee-report-submitted")
    sign_out(page)

    # 2. Analyst finds the case and sees the advisory risk score.
    sign_in(page, ANALYST)
    expect(page.get_by_role("button", name="Report Email", exact=True)).to_have_count(0)
    expect(page.get_by_role("heading", name="Triage Queue (Case List)")).to_be_visible()
    queue_row = page.get_by_role("row").filter(has_text=subject)
    expect(queue_row).to_be_visible()
    queue_row.get_by_role("button", name="Inspect").click()

    expect(page.get_by_role("heading", name=subject)).to_be_visible()
    assessment = page.get_by_role("complementary", name="Advisory AI risk assessment")
    expect(assessment).to_contain_text("Status: Completed")
    expect(assessment).to_contain_text("75/100")
    expect(assessment).to_contain_text("Critical")
    expect(assessment).to_contain_text("credential-request rule")
    expect(assessment).to_contain_text("link was not visited")
    shot(page, "2-analyst-case-detail")

    # 3. Analyst records the final decision.
    page.get_by_role("button", name="Start Analyst Review").click()
    expect(page.get_by_role("heading", name="Analyst Review & Final Verdict")).to_be_visible()
    page.get_by_role("radio", name="Phishing").check()
    page.get_by_label("Investigation Status").select_option("Resolved")
    page.get_by_label("Investigation Notes").fill(note)
    shot(page, "3-analyst-verdict-form")
    page.get_by_role("button", name="Confirm & Submit Verdict").click()
    expect(page.get_by_text("Verdict saved: Phishing (Resolved).")).to_be_visible()
    expect(queue_row).to_contain_text("Resolved")

    # 4. After a page reload the decision is read back from the database.
    page.reload()
    expect(page.get_by_role("heading", name="Triage Queue (Case List)")).to_be_visible()
    expect(queue_row).to_contain_text("Resolved")
    queue_row.get_by_role("button", name="Inspect").click()
    verdict = assessment.get_by_text("Recorded Final Verdict:").locator("..")
    expect(verdict).to_have_text("Recorded Final Verdict: Phishing")
    page.get_by_role("button", name="View Analyst Verdict").click()
    audit_trail = page.get_by_role("complementary", name="Case audit trail")
    for action in ("ReportCreated", "StatusChanged", "ClassificationSet", "NoteAdded"):
        expect(audit_trail).to_contain_text(action)
    expect(audit_trail).to_contain_text(note)
    shot(page, "4-analyst-audit-trail")


def test_e2e02_wrong_password_is_rejected(page: Page, shot) -> None:
    page.goto(BASE_URL)
    page.get_by_label("Email", exact=True).fill(EMPLOYEE.email)
    page.get_by_label("Password", exact=True).fill("not-the-right-password")
    page.get_by_role("button", name="Sign In").click()

    expect(page.get_by_role("alert")).to_have_text("Invalid email or password.")
    expect(page.get_by_role("button", name="Sign In")).to_be_visible()
    expect(page.get_by_role("button", name="Sign Out")).to_have_count(0)
    shot(page, "wrong-password")


def test_e2e03_report_rejected_by_the_api_shows_an_error(page: Page, run_id: str, shot) -> None:
    subject = f"Invalid sender test [E2E {run_id}]"

    sign_in(page, EMPLOYEE)
    page.get_by_label("Suspicious Sender Address").fill("not-an-email")
    page.get_by_label("Email Subject").fill(subject)
    page.get_by_role("button", name="Submit for Analysis").click()

    # The form sends the request; the backend answers 400 and the page shows why.
    expect(page.get_by_role("alert")).to_contain_text("not a valid email address")
    expect(page.get_by_text("Report accepted and case")).to_have_count(0)
    page.get_by_role("button", name="Refresh reports").click()
    expect(page.get_by_role("row").filter(has_text=subject)).to_have_count(0)
    shot(page, "invalid-report")


def test_e2e04_eml_upload_creates_a_report(page: Page, run_id: str, shot) -> None:
    subject = f"Salary update [E2E {run_id}]"
    eml = (
        "From: Payroll Team <payroll@lookalike.example>\r\n"
        "To: e2e.employee@example.com\r\n"
        "Reply-To: refunds@other-domain.example\r\n"
        f"Subject: {subject}\r\n"
        "Content-Type: text/plain; charset=utf-8\r\n"
        "\r\n"
        "Please confirm your payment details at https://pay.example.com/update\r\n"
    ).encode()

    sign_in(page, EMPLOYEE)
    page.get_by_role("tab", name="Upload .eml").click()
    page.get_by_label("Original Email File").set_input_files(
        files=[{"name": f"salary-{run_id}.eml", "mimeType": "message/rfc822", "buffer": eml}]
    )
    expect(page.get_by_text(f"Selected: salary-{run_id}.eml")).to_be_visible()
    page.get_by_role("button", name="Submit for Analysis").click()

    expect(page.get_by_text("Report accepted and case")).to_be_visible()
    uploaded = page.get_by_role("row").filter(has_text=subject)
    expect(uploaded).to_be_visible()
    expect(uploaded).to_contain_text("payroll@lookalike.example")
    shot(page, "eml-upload")
