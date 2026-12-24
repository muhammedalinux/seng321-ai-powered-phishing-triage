# Sprint 3 Test Report

| Field | Value |
| --- | --- |
| Project | AI-Assisted Phishing Triage System |
| Course | SENG 321 – Software Engineering Project |
| Owner | Sema (QA Engineer) |
| Sprint | Sprint 3 (MVP) |
| Related issue | #52 Automated Unit Tests and Code Coverage |

This report covers the automated unit tests for the Sprint 3 MVP backend and frontend, and the coverage result from the CI pipeline (#53). It follows the test levels in `docs/sprint2/QA_TEST_PLAN.md`.

## 1. Scope

The tests run against the backend from #48 (authentication, reports, cases), #49 (offline risk analysis) and #51 (case review), and the frontend from #50.

| Area | Tested by | File |
| --- | --- | --- |
| Application setup: `/health`, error codes, API docs, CORS | QA (this issue) | `test_health.py`, `test_app_setup.py` |
| Risk rules, category thresholds, URL extraction, `.eml` parsing limits | QA (this issue) | `test_qa_risk_rules.py` |
| Settings validation (secrets, CORS list, risk thresholds) | QA (this issue) | `test_qa_config.py` |
| Sign-in, report creation, ownership, case access | Backend (#48) | `test_auth_reports.py` |
| Advisory analysis, retry, failure handling | Backend (#49) | `test_email_analysis.py` |
| Case review: status changes, notes, history | Integration (#51) | `test_auth_reports.py` |
| Sign-in, report submission, analyst queue loading, empty and error states, expired session, link defanging | Frontend (#50) | `frontend/src/App.test.jsx` |

Not covered in this sprint:

- **Frontend coverage:** the frontend tests run in CI, but no coverage tool is set up for them. The 50% coverage figure in this report is for the backend only.
- **Browser walkthrough:** `docs/sprint3/integration.md` notes that a full walkthrough in a real browser has not been done yet.
- **Performance and usability scenarios** from the test plan (QM-03 to QM-05, QM-13): these need a running system and are planned for the next sprint.

All test data is synthetic. Email content uses `example.test`, sign-in accounts use `example.com` (the API's email validator rejects `.test`), IP addresses use the documentation range `192.0.2.0/24`, and no link is opened or attachment run.

## 2. How to Run

Backend, from the `backend/` folder:

```bash
pip install -r requirements-dev.txt
python -m pytest --cov=app --cov-fail-under=50 --cov-report=term-missing
```

This is the same command the CI pipeline (#53, `.github/workflows/ci.yml`) runs on every pull request to `develop` and `main`, and fails if coverage is below 50%. Coverage is measured on the `app` package only, so test files do not raise the figure. `backend/setup.cfg` also excludes `tests/` as a second safeguard.

Frontend, from the `frontend/` folder (Node.js 20):

```bash
npm ci
npm test
```

The CI job "Frontend Build & Tests" runs the same tests after `npm run build`.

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
| Local run | Backend: 85 passed (Python 3.12.6 on macOS), `develop` after #64 and #65. Frontend: not run locally (Node.js not installed on the test machine); CI result used. |
| CI run | [GitHub Actions checks for `develop` commit 06f50e9](https://github.com/muhammedalinux/seng321-ai-powered-phishing-triage/commit/06f50e9ffde1eef61ba685526cda22546ac8de28/checks) (merge of #65). Jobs "Backend Build, Unit Tests & Coverage (>=50%)" and "Frontend Build & Tests" passed. |
| Backend tests passed | 85 / 85: 58 QA tests from this issue (48 for the #48 and #49 code, 10 for the application setup) and 27 backend tests from #48, #49 and #51 |
| Frontend tests passed | 5 / 5 in `src/App.test.jsx` (Vitest 2.1.9, CI) |
| Coverage | 87.01% of the `app` package (893 statements, 116 not covered) |
| Coverage threshold | 50% |
| Reports | `junit.xml`, `coverage.xml`, and `htmlcov` in the `backend-test-and-coverage-reports` artifact |

## 5. Remaining Coverage Gaps

| File | Coverage | Not covered |
| --- | --- | --- |
| `app/cli.py` | 0% | Command-line tool for creating users. It runs outside the API and has no tests yet. |
| `app/db/session.py` | 72% | The real database session. Tests use an in-memory SQLite database instead. |
| `app/api/routes.py` | 79% | The report list (`GET /reports`) with a valid token; the path that marks an analysis as Failed when the queue is full; `404` for unknown report and case IDs; invalid case-list filters and sort values; invalid lifecycle transitions; resolving a case without a final classification; assignee checks and changes. |
| `app/services/analysis_runner.py` | 81% | Queue saturation and shutdown branches. |
| `app/api/errors.py` | 89% | The handler for unexpected server errors (`500`). |
| `app/core/security.py` | 91% | `verify_password` with a corrupted password hash. |

All other application files are at 95% or higher.

## 6. Findings

| ID | Finding | Status | Owner |
| --- | --- | --- | --- |
| F-01 | The first backend skeleton allowed all CORS origins with credentials. | Fixed in #48: origins now come from `CORS_ALLOWED_ORIGINS`. | Burak |
| F-02 | Sprint 3 documents are split between `docs/sprint3/` and `docs/sprint-3/`. | Open | Ezgi |
| F-03 | `README.md` used "AI-Powered" while the other documents use "AI-Assisted". | Fixed in #48 | Burak |
| F-04 | The report list (`GET /reports`), now used by the Employee report history screen, is only tested without a valid token (`401`). No test checks that an Employee sees only their own reports in the list. | Open | Burak |
| F-05 | The CI frontend test step first calls `vitest run --watchAll=false`, a Jest option that Vitest does not accept. That call fails (its error is hidden by `2>/dev/null`), and the tests then run through the fallback `npm run test`. The tests do run, but the first command should be `npm test`. | Open | Muhammed Ali |

## 7. Next Steps

- Add tests for the gaps in Section 5, starting with `GET /reports` ownership (F-04) and the case review error paths (TC-24 to TC-32).
- Add coverage reporting for the frontend tests.
- Run the browser walkthrough listed in `docs/sprint3/integration.md`.
- Keep coverage at or above 50% on every pull request.
