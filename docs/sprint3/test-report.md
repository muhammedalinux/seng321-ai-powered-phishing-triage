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

The backend on `develop` currently provides the FastAPI application setup (`backend/app/main.py`) with the `/health` endpoint, CORS configuration, and the generated API documentation. The unit tests cover all of this code.

Not covered yet:

- **Risk scoring and request validation:** planned in #48 and #49 and not merged yet. Their tests will be added with that code.
- **Frontend:** `frontend/` currently contains only the React entry point and has no test script, so there is no frontend logic to test in this sprint.

## 2. How to Run

From the `backend/` folder:

```bash
pip install -r requirements-dev.txt
pytest --cov=. --cov-report=term-missing
```

The CI pipeline (#53, `.github/workflows/ci.yml`) runs `pytest --cov=. --cov-fail-under=50` in the same folder on every pull request to `develop` and `main`, and fails if coverage is below 50%. The test setup follows this command, so no change to the CI file was needed.

Coverage is measured on application code only. `backend/setup.cfg` excludes the `tests/` folder, so the test files do not raise the coverage figure.

## 3. Test Cases

| ID | Test | Expected result | File |
| --- | --- | --- | --- |
| UT-01 | `GET /health` | `200` | `test_health.py` |
| UT-02 | `GET /health` body | `{"status": "ok", "service": "phishing-triage-backend"}` | `test_health.py` |
| UT-03 | `GET /health` content type | `application/json` | `test_health.py` |
| UT-04 | `POST /health` | `405` | `test_health.py` |
| UT-05 | `GET` an unknown path | `404` | `test_health.py` |
| UT-06 | `GET /openapi.json` | `200`, title is "AI-Assisted Phishing Triage API" | `test_app_setup.py` |
| UT-07 | OpenAPI schema | Lists `GET /health` | `test_app_setup.py` |
| UT-08 | `GET /docs` | `200`, HTML page | `test_app_setup.py` |
| UT-09 | Request from the frontend origin | CORS header allows `http://localhost:5173` | `test_app_setup.py` |
| UT-10 | CORS preflight from the frontend origin | `200`, origin allowed | `test_app_setup.py` |

## 4. Results

| Item | Result |
| --- | --- |
| Local run | 10 passed, coverage 100% (7 of 7 statements in `app/main.py`), Python 3.12.6 on macOS |
| CI run | [GitHub Actions run #16](https://github.com/muhammedalinux/seng321-ai-powered-phishing-triage/pull/60/checks), job "Backend Build, Unit Tests & Coverage (>=50%)" |
| Tests passed | 10 / 10 (Python 3.11.18 on ubuntu-latest) |
| Coverage | 100.00% (7 of 7 statements in `app/main.py`) |
| Coverage threshold | 50% |
| Reports | `junit.xml`, `coverage.xml`, and `htmlcov` in the `backend-test-and-coverage-reports` artifact |

## 5. Findings

| ID | Finding | Owner |
| --- | --- | --- |
| F-01 | `backend/app/main.py` allows all origins (`*`) with credentials. `.env.example` already defines `CORS_ALLOWED_ORIGINS` for this. The app should read the allowed origins from this variable. | Burak |
| F-02 | The business endpoints in `docs/OPENAPI.yaml` are not implemented yet, so test plan scenarios TC-01 to TC-38 cannot be automated in this sprint. | Burak, Çağan |
| F-03 | `README.md` uses "AI-Powered"; the other documents use "AI-Assisted". | Ezgi |

## 6. Next Steps

- Add unit tests for each business endpoint as it is merged, starting with sign-in (TC-01 to TC-06) and report submission (TC-07 to TC-12).
- Keep coverage at or above 50% on every pull request.
