# Sprint 3 Test Report

| Field | Value |
| --- | --- |
| Project | AI-Assisted Phishing Triage System |
| Course | SENG 321 – Software Engineering Project |
| Owner | Sema (QA Engineer) |
| Sprint | Sprint 3 (MVP) |
| Related issue | #52 Automated Unit Tests and Code Coverage |

This report covers the automated unit tests for the Sprint 3 MVP backend and the coverage result from the CI pipeline (#53). It follows the test levels in `docs/sprint2/QA_TEST_PLAN.md`.

## 1. Scope

The tests run against the backend from #48 (authentication, reports, cases) and #49 (offline risk analysis).

| Area | Tested by | File |
| --- | --- | --- |
| Application setup: `/health`, error codes, API docs, CORS | QA (this issue) | `test_health.py`, `test_app_setup.py` |
| Risk rules, category thresholds, URL extraction, `.eml` parsing limits | QA (this issue) | `test_qa_risk_rules.py` |
| Settings validation (secrets, CORS list, risk thresholds) | QA (this issue) | `test_qa_config.py` |
| Sign-in, report creation, ownership, case access | Backend (#48) | `test_auth_reports.py` |
| Advisory analysis, retry, failure handling | Backend (#49) | `test_email_analysis.py` |

Not covered in this sprint:

- **Frontend:** `frontend/` contains only the React entry point and has no test script, so there is no frontend logic to test yet.
- **Performance and usability scenarios** from the test plan (QM-03 to QM-05, QM-13): these need a running system and are planned for the next sprint.

All test data is synthetic. Addresses use `example.test`, IP addresses use the documentation range `192.0.2.0/24`, and no link is opened or attachment run.

## 2. How to Run

From the `backend/` folder:

```bash
pip install -r requirements-dev.txt
python -m pytest --cov=app --cov-fail-under=50 --cov-report=term-missing
```

This is the same command the CI pipeline (#53, `.github/workflows/ci.yml`) runs on every pull request to `develop` and `main`, and fails if coverage is below 50%. Coverage is measured on the `app` package only, so test files do not raise the figure. `backend/setup.cfg` also excludes `tests/` as a second safeguard.

## 3. QA Test Cases

| ID | Test | Expected result | Test plan link |
| --- | --- | --- | --- |
| UT-01 – UT-05 | `/health` status, body, and content type; `POST /health`; unknown path | `200`, expected JSON, `405`, `404` | — |
| UT-06 – UT-08 | OpenAPI schema and `/docs` | Title "AI-Assisted Phishing Triage API", `/health` listed, HTML docs | OpenAPI |
| UT-09 – UT-10 | CORS request and preflight from `http://localhost:5173` | Origin allowed | NFR-001 |
| UT-11 | Scores below 0 or above 100 | Clamped to Low or Critical | FR-009 |
| UT-12 | Invalid category thresholds | Rejected | FR-009 |
| UT-13 | Custom thresholds 40 and 80 | Low, Medium, Critical at the right boundaries | FR-009 |
| UT-14 – UT-16 | URL extraction: no links, duplicates and trailing punctuation, 100-URL limit | Clean, unique list within the limit | FR-006 |
| UT-17 | Message with no indicators | Score 0 with an explanation | FR-009 |
| UT-18 – UT-19 | Urgency (15) and credential request (30) rules | Correct points and evidence source | FR-009 |
| UT-20 – UT-21 | Reply-To domain same (any case) or different | 0 or 20 points | FR-009 |
| UT-22 – UT-23 | Executable vs. document attachment names | 25 or 0 points | FR-009 |
| UT-24 | Each URL rule (HTTP, IP, punycode, long host, no host, broken host) | Correct points; evidence says the link was not visited | FR-006, TC-22 |
| UT-25 | Several URL signals | Only the strongest counts | FR-009 |
| UT-26 | All signals together | Score capped at 100 | FR-009 |
| UT-27 | Email text tells the system to classify it as legitimate | Score unchanged | TC-19 |
| UT-28 – UT-29 | `.eml` without `From`; HTML-only body | No sender domain; no body or URLs | FR-003 |
| UT-30 | `.eml` without authentication headers | SPF/DKIM results not invented | TC-23 |
| UT-31 | Attachment names with folder paths | Only the file name is kept | FR-006 |
| UT-32 | `.eml` with more than 100 MIME parts | Rejected | FR-006 |
| UT-33 – UT-38 | Settings: defaults, CORS list, weak production secret, strong secret, invalid thresholds, cache | Correct values or `RuntimeError` | NFR-001 |

## 4. Results

| Item | Result |
| --- | --- |
| Local run | 84 passed (Python 3.12.6 on macOS), branch `issue52-unit-tests` with #48 and #49 merged in |
| CI run | [GitHub Actions checks for PR #60](https://github.com/muhammedalinux/seng321-ai-powered-phishing-triage/pull/60/checks), job "Backend Build, Unit Tests & Coverage (>=50%)" |
| Tests passed | 84 / 84: 58 QA tests from this issue (48 for the #48 and #49 code, 10 for the application setup) and 26 backend tests from #48 and #49 |
| Coverage | 87% of the `app` package (805 statements, 104 not covered) |
| Coverage threshold | 50% |
| Reports | `junit.xml`, `coverage.xml`, and `htmlcov` in the `backend-test-and-coverage-reports` artifact |

## 5. Remaining Coverage Gaps

| File | Coverage | Not covered |
| --- | --- | --- |
| `app/cli.py` | 0% | Command-line tool for creating users. It runs outside the API and has no tests yet. |
| `app/db/session.py` | 72% | The real database session. Tests use an in-memory SQLite database instead. |
| `app/api/routes.py` | 79% | The path that marks an analysis as Failed when the analysis queue is full, and some rarely used error branches. |
| `app/api/errors.py` | 79% | The handler for unexpected server errors (`500`). |
| `app/services/analysis_runner.py` | 81% | Queue saturation and shutdown branches. |
| `app/core/security.py` | 91% | `verify_password` with a corrupted password hash. |

All other application files are at 95% or higher.

## 6. Findings

| ID | Finding | Status | Owner |
| --- | --- | --- | --- |
| F-01 | The first backend skeleton allowed all CORS origins with credentials. | Fixed in #48: origins now come from `CORS_ALLOWED_ORIGINS`. | Burak |
| F-02 | Sprint 3 documents are split between `docs/sprint3/` and `docs/sprint-3/`. | Open | Ezgi |
| F-03 | `README.md` used "AI-Powered" while the other documents use "AI-Assisted". | Fixed in #48 | Burak |

## 7. Next Steps

- Add tests for the gaps in Section 5, starting with the full-queue path in `routes.py` and `analysis_runner.py`.
- Add API tests for the remaining test plan scenarios as the endpoints are completed (case status changes TC-24 to TC-32).
- Add frontend tests once the frontend has a test script.
- Keep coverage at or above 50% on every pull request.
