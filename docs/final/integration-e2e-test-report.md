# Integration and E2E Test Report

| Field | Value |
| --- | --- |
| Project | AI-Assisted Phishing Triage System |
| Course | BM321 / SENG 321 – Software Engineering Project |
| Owner | Sema (QA Engineer) |
| Milestone | Final Project Delivery |
| Related issue | #69 Automated Integration and E2E Testing |
| Pull request | #74 |
| Tested code | `develop` at `8524a82` plus the tests in #74 (commit `a7fbfec`) |
| CI evidence | [GitHub Actions run 50530255026](https://github.com/muhammedalinux/seng321-ai-powered-phishing-triage/actions/runs/50530255026) |

This report covers the two test levels added for the final delivery. Unit tests and their coverage are reported separately in `docs/sprint3/test-report.md`.

## 1. Summary

| Suite | Runs against | Tests | Passed | Failed |
| --- | --- | --- | --- | --- |
| Integration | FastAPI app, Alembic migrations and analysis worker on PostgreSQL 16 | 15 | 15 | 0 |
| End-to-end (E2E) | Full app started with `docker compose up -d --build`, driven in Chromium | 4 | 4 | 0 |

Both suites run in CI on every pull request to `develop` and `main` and on every push to `develop`, `main`, `issue*` and `feature/**` branches. Neither suite replaces any part of the application with a mock.

## 2. What Each Level Proves

- **Integration tests** show that the API and the database work together: the real migrations build the schema, sign-in checks Argon2 hashes stored in PostgreSQL, reports and cases are written in one transaction, the background worker saves the risk score, and the analyst's decision and history are stored and read back over a new database connection.
- **E2E tests** show that a user can complete the main workflow in a browser: an employee reports a suspicious email, the system scores it, and an analyst reviews it and records the final decision. They also check two error scenarios and the `.eml` upload path.

The unit tests use an in-memory SQLite database. The integration tests add checks that only a real PostgreSQL database can give, such as foreign keys (IT-03) and migrations (IT-01).

## 3. Test Environment

| Item | Integration job | E2E job |
| --- | --- | --- |
| CI job | Backend Integration Tests (PostgreSQL) | End-to-End Tests (Docker Compose + Playwright) |
| Runner | GitHub Actions, `ubuntu-latest` | GitHub Actions, `ubuntu-latest` |
| Application | Python 3.11, FastAPI test client | `docker-compose.yml`: PostgreSQL 16, FastAPI backend, Vite frontend |
| Database | `postgres:16-alpine` service, database `phishing_triage_test` | `postgres:16-alpine` container from Compose |
| Browser | — | Chromium (Playwright for Python, `pytest-playwright`) |
| Test accounts | Created per test with Argon2 hashes | Created with the backend CLI by `e2e/seed_users.sh` |

All test data is synthetic: `example.com` and `.example` addresses, the documentation IP range `192.0.2.0/24`, and no real email content. No link is opened and no attachment is run.

## 4. How to Run

Both suites need Docker. In CI they run automatically.

**Integration tests** (from the repository root):

```bash
docker compose up -d db
docker compose exec db createdb -U phishing_user phishing_triage_test
cd backend
pip install -r requirements-dev.txt
DATABASE_URL=postgresql://phishing_user:phishing_pass@localhost:5432/phishing_triage_test \
  python -m pytest tests_integration
```

The suite migrates the database down and up and empties it before every test. To protect real data it refuses any database whose name does not contain `test`.

**E2E tests** (from the repository root):

```bash
docker compose up -d --build
bash e2e/seed_users.sh
pip install -r e2e/requirements.txt
python -m playwright install chromium
cd e2e
python -m pytest --browser chromium
```

The tests stop early with a clear message if the app is not reachable or the test accounts are missing. Each run tags its data with a unique ID, so the tests can run again on the same database.

## 5. Integration Test Cases

| ID | Test | Expected result |
| --- | --- | --- |
| IT-01 | Alembic migrations from an empty database | Schema reaches the head revision; all five tables exist; `reports.safe_metadata` from migration 0002 exists |
| IT-02 | Two users with the same email | PostgreSQL rejects the second one |
| IT-03 | Case that points to a report that does not exist | PostgreSQL rejects it (foreign key) |
| IT-04 | Sign-in with correct password, upper-case email, wrong password, unknown user | `200` for the first two; `401` with the same message for the last two |
| IT-05 | Employee submits a JSON report | Report, case, risk assessment and `ReportCreated` history are stored; worker completes the analysis with score 75, Critical, and evidence for the credential, urgency and IP-address rules |
| IT-06 | Employee uploads an `.eml` file | Sender, subject and Reply-To are parsed; score 50, Medium (credential rule and Reply-To mismatch) |
| IT-07 | Analyst reviews a case: filter queue, start review, add note, resolve as Phishing | Status and decision are saved; history has 5 entries; a resolved case cannot be changed (`409`); data is read back over a new connection |
| IT-08 | Two employees list reports | Each sees only their own report; the analyst sees both; direct access to another employee's report is `403` |
| IT-09 | Role checks with real tokens | No or invalid token `401`; employee on analyst endpoints `403`; analyst cannot submit a report (`403`); a harmless email scores 0, Low |
| IT-10 | Token of a user who is deactivated | Further requests `401`; new sign-in `401` |
| IT-11 | Invalid sender, blank subject, non-`.eml` upload | `400`, `400`, `415`; no rows are stored |
| IT-12 | Case moved from New straight to Resolved | `409`; case and history unchanged |
| IT-13 | Case resolved without a final classification | `400`; case stays Under Review |
| IT-14 | Unknown case and report IDs on five endpoints | `404` with the standard `{"code", "message"}` body |
| IT-15 | Retry of analysis | `409` while not failed; employee `403`; analyst `202`, then Completed with score 75 |

## 6. E2E Test Cases

| ID | Scenario | Steps | Expected result |
| --- | --- | --- | --- |
| E2E-01 | Main workflow: report → analysis → review → decision | Employee signs in, fills in the report form and submits; signs out. Analyst signs in, opens the case, starts the review, selects Phishing and Resolved, adds a note and submits. The page is then reloaded. | Report appears in "My Submitted Reports"; the case shows "Status: Completed", "75/100", Critical and the evidence; "Verdict saved: Phishing (Resolved)."; after the reload the case is still Resolved with "Recorded Final Verdict: Phishing" and the audit trail shows every step and the note. Each role sees only its own menu. |
| E2E-02 | Error: wrong password | Sign in with a wrong password | Error "Invalid email or password."; user stays on the sign-in page |
| E2E-03 | Error: report rejected by the API | Employee submits a report with sender `not-an-email` | The API's `400` message is shown; no report is added to the list |
| E2E-04 | `.eml` upload | Employee chooses the Upload .eml tab and submits a synthetic file | Report accepted; it appears in the list with the parsed sender and subject |

E2E-01 saves four screenshots (report submitted, case detail, verdict form, audit trail) and the other tests save one each.

## 7. Results

Run: [GitHub Actions run 50530255026](https://github.com/muhammedalinux/seng321-ai-powered-phishing-triage/actions/runs/50530255026) for pull request #74. All five jobs in the run passed, including the existing unit test, frontend and repository checks. The push run for the same commit also passed, so the pull request shows 10 successful checks.

| Suite | Result |
| --- | --- |
| Integration | 15 passed, 0 failed, 0 errors, 0 skipped |
| E2E (Chromium) | 4 passed, 0 failed, 0 errors, 0 skipped, 3.2 s of test time |

The run's Summary page shows both result tables. The run also keeps these artifacts:

| Artifact | Contents |
| --- | --- |
| `integration-test-reports` | `junit.xml`, `summary.md`, `coverage.xml` for the `app` package during the integration run |
| `e2e-test-reports` | `junit.xml`, `summary.md`, `screenshots/`, `docker-compose.log`; Playwright traces are kept only for failed tests |

## 8. Traceability to the Final Acceptance Criteria

The Product Owner's acceptance criteria for the final delivery are listed in #67. Each one is covered by at least one automated test:

| Criterion (#67) | Integration tests | E2E tests | Other evidence |
| --- | --- | --- | --- |
| AC-1 Auth & Submission: an employee can submit a report and gets a confirmation, no `500` errors | IT-04, IT-05, IT-06, IT-11 | E2E-01 (step 1), E2E-04 | — |
| AC-2 Risk Analysis: the risk score and assessment are visible in the analyst view | IT-05, IT-06, IT-09 | E2E-01 (step 2) | — |
| AC-3 Triage & Persistence: the analyst's decision persists across page reloads | IT-07 | E2E-01 (steps 3 and 4) | — |
| AC-4 Resilience: empty lists, invalid inputs and failed requests show clear feedback | IT-11 to IT-15 | E2E-02, E2E-03 | Frontend unit tests in `frontend/src/App.test.jsx` cover the empty queue and API error states |
| AC-5 Release Readiness: integration and E2E checks pass on the candidate build | All 15 | All 4 | Section 7; both suites run in CI on every pull request, so the release commit is checked too |

## 9. Findings

| ID | Finding | Status | Owner |
| --- | --- | --- | --- |
| F-04 | `GET /reports` had no test that an employee sees only their own reports (Sprint 3 test report). | Closed: covered by IT-08, which passes. | Sema |
| F-05 | The CI frontend test step first calls Vitest with the Jest option `--watchAll`, which fails silently before the fallback command runs the tests. | Open. Not changed by #74. | Muhammed Ali |
| F-06 | `docs/sprint3/integration.md` listed a real-browser walkthrough of the main workflow as outstanding. | Closed: E2E-01 now runs it automatically in Chromium on every CI run. | Sema |

The integration and E2E runs found no new defects in the application.

## 10. Not Covered

- **Browsers other than Chromium.** Firefox and WebKit are not run, to keep CI time short.
- **Performance and usability** scenarios from the test plan.
- **Features outside the MVP:** email forwarding from a test mailbox (US-22), administrator workflows and `/metrics/summary` are not implemented, so they are not tested.
- **Analysis queue saturation.** The path that marks an analysis as Failed when the queue is full is not triggered; IT-15 checks the retry by setting the Failed state directly.
