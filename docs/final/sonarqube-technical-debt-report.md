# SonarQube Analysis and Technical Debt Report (Issue #70)

## 1. Executive Summary

Static code analysis for the **AI-Assisted Phishing Triage System** (`seng321-ai-powered-phishing-triage`) was executed against the integrated codebase (post PR `#74`, commit `34b4a69` on `develop`) using a dedicated, reproducible local SonarQube Community Build stack (`docker-compose.sonar.yml`).

- **Quality Gate:** **PASSED** (all default *Sonar way* conditions met)
- **Blocker / High / Security Findings:** **0 Blocker, 0 High, 0 Security issues, 0 Security Hotspots**
- **Maintainability Issues:** **0**
- **Duplications:** **0.0%**
- **Reliability Issues:** **1 Medium** (`15 min` estimated remediation effort; non-blocking)
- **Backend Unit Tests & Line Coverage:** **85 passed / 0 failed**, **87.01%** line coverage (`777 / 893` valid lines)
- **SonarQube Overall Coverage:** **64.4%** (lower than backend-only coverage because frontend Vitest `lcov` output is not yet imported into SonarQube; see TD-2)

> **Release Version Note:** This report records the analysis of commit `c8f563a6461d74398ba30ced42e4ae18c2214e20` (`c8f563a`) on `issue70-sonarqube-setup`, which already includes `origin/develop` (`34b4a69`). If subsequent merges (such as PR `#75` or an optional frontend fix) modify `backend/app`, `backend/migrations`, or `frontend/src`, re-run the analysis command below on the final released `main` commit/tag before closing the final submission package (`#72`).

---

## 2. Analysis Metadata & Reproducible Environment

| Field | Value |
| :--- | :--- |
| **Project Key** | `seng321-ai-powered-phishing-triage` |
| **Project Version (`sonar.projectVersion`)** | `c8f563a` |
| **Analysed Commit SHA** | `c8f563a6461d74398ba30ced42e4ae18c2214e20` |
| **Base Branch Included** | `origin/develop` (`34b4a69` — post PR `#74`) |
| **Analysis Date** | 2026-12-24 |
| **SonarQube Server Image** | `sonarqube:26.11.0.134175-community` (Community Build `26.11.0.134175`) |
| **SonarQube Server ID** | `147B411E-AaKUBYuRrwhjSDlYmzqs` |
| **SonarScanner CLI Image** | `sonarsource/sonar-scanner-cli@sha256:8bb84373f00346f9a579adb7ccb2999f8cd050ab7167fa9ae08a16069de03c84` (CLI `8.5.0.16571`) |
| **Scanner Runtime** | Java `21.0.13` (Eclipse Adoptium), Linux `x86_64` |
| **Total Execution Time** | `34.133 s` (`30.749 s` analysis engine) |
| **Quality Profiles** | `Sonar way core` (`py`, `js`, `css`) |

### Configuration Highlights (`docker-compose.sonar.yml` & `sonar-project.properties`)
- **Isolated from production Compose:** SonarQube lives in `docker-compose.sonar.yml` so the product's single-command startup (`docker compose up --build`, issue `#68`) stays lightweight.
- **Pinned images:** Both the SonarQube server tag and the SonarScanner CLI image digest are pinned for repeatable scans.
- **Container healthcheck:** Uses `curl -fsS` against `/api/system/status` (because `wget` is not bundled in `sonarqube:26.11.0.134175-community`).
- **Scope & exclusions:**
  - `sonar.sources=backend/app,backend/migrations,frontend/src`
  - `sonar.tests=backend/tests,backend/tests_integration,e2e,frontend/src`
  - `sonar.test.inclusions=backend/tests/**/*.py,backend/tests_integration/**/*.py,e2e/**/*.py,frontend/src/**/*.test.jsx,frontend/src/**/*.test.js,frontend/src/testSetup.js`
  - `sonar.exclusions=**/node_modules/**,**/dist/**,**/__pycache__/**,**/.pytest_cache/**,frontend/src/**/*.test.jsx,frontend/src/**/*.test.js,frontend/src/testSetup.js`
  - `sonar.cpd.exclusions=backend/migrations/**` and `sonar.coverage.exclusions=backend/migrations/**` (declarative Alembic scripts excluded from duplication and coverage denominators)
- **Secret hygiene:** `SONAR_TOKEN` is passed strictly via shell environment variables; no tokens or passwords are stored in the repository.

### Indexed Scope
- **50 indexed files** (15 excluded via inclusion/exclusion patterns)
- **Python analyzer:** `38 / 38` source files analyzed
- **JavaScript / TypeScript / CSS analyzer:** `11 / 11` source files analyzed
- **Text & Secrets analyzer:** `49 / 49` source files analyzed
- **Lines of Code (UI):** `3k`

---

## 3. Quality Gate & Metrics Summary

| Metric | Value | Status / Notes |
| :--- | :--- | :--- |
| **Quality Gate** | **Passed** | All conditions passed (`sonar.qualitygate.wait=false`; UI checked manually) |
| **Security Issues** | `0` | Open: `0`, Closed: `0` |
| **Security Hotspots** | `0` | Community Build `26.11` deprecates the standalone Hotspots view; security findings appear under *Issues* |
| **Reliability Issues** | `1` | `Medium` severity, `15 min` effort (see Finding #1 below) |
| **Maintainability Issues** | `0` | No code smells flagged by *Sonar way core* |
| **Blocker / High Issues** | `0` / `0` | No blocking defects |
| **Duplications (Overall code)** | `0.0%` | Calculated across 19 non-trivial files (`backend/migrations/**` excluded) |
| **Coverage (SonarQube Overall)** | `64.4%` | Backend XML imported; frontend Vitest `lcov` not imported yet (see TD-2) |
| **Backend Line Coverage (Cobertura XML)** | `87.01%` | `777 / 893` valid lines (`line-rate=0.8701`, `branch-rate=0`) |
| **Backend Unit Tests (JUnit XML)** | `85 passed` | `0` failures, `0` errors, `0` skipped (`5.61 s`, `2` Starlette deprecation warnings) |

> **Integration & E2E Evidence:** Integration and Playwright E2E tests added in PR `#74` are executed and archived in GitHub Actions (run `#47`, commit `34b4a69`: `backend-test-and-coverage-reports`, `integration-test-reports`, `e2e-test-reports`, `repo-validation-report`). See `docs/final/integration-e2e-test-report.md`.

---

## 4. Detailed Findings

### Finding #1 — Redundant Conditional Expression (Reliability · Medium)
- **File:** `frontend/src/components/AnalystReviewScreen.jsx` (Line `18`)
- **Rule Message:** *"This conditional operation returns the same value whether the condition is 'true' or 'false'."*
- **Severity / Effort:** `Medium` / `15 min`
- **Status:** Open (non-blocking; assigned for owner review)
- **Code Excerpt:**
  ```jsx
  const [targetStatus, setTargetStatus] = useState(
    caseItem?.investigation_status === 'Resolved' ? 'Resolved' : 'Resolved'
  );
  ```
- **Assessment & Recommendation:** Both branches evaluate to `'Resolved'`, so the ternary expression is redundant (likely left over when defaulting analyst verdicts to `Resolved`). Recommended action for `@cagankocaks`: simplify to `useState('Resolved')`—or confirm if unresolved cases should initialize to a different status. Because this does not break behavior or security, it was **not** modified directly on the DevOps branch.

---

## 5. Technical Debt Register

| ID | Category | Priority | Est. Effort | Description & Impact | Mitigation / Owner |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **TD-1** | Reliability / Code Clarity | Medium | `15 min` | Redundant ternary in `AnalystReviewScreen.jsx:18` always returns `'Resolved'`. | Optional cleanup to `useState('Resolved')` by `@cagankocaks`; does not block release or Quality Gate. |
| **TD-2** | Coverage Visibility | Low | `30–60 min` | Frontend Vitest `lcov` report (`sonar.javascript.lcov.reportPaths`) is not generated/imported, causing SonarQube overall coverage (`64.4%`) to underreport compared to backend line coverage (`87.01%`). Integration/E2E coverage is also not merged into `backend-coverage.xml`. | Track as post-course improvement: add Vitest `lcov` reporter and pass `sonar.javascript.lcov.reportPaths`. |
| **TD-3** | Test Report Mapping | Low | `15 min` | `PythonXUnitSensor` logs warnings (`The resource for 'tests.test_app_setup' is not found`) because pytest emits dotted module classnames in `backend-junit.xml` instead of repository-relative file paths. Test execution (`85/85`) and line coverage are unaffected. | Optional future tweak: generate SonarQube generic test execution XML or adjust junit suite naming. |
| **TD-4** | Reproducibility & Warnings | Low | `10 min` | The `coverage` helper service in `docker-compose.sonar.yml` uses floating `python:3.11-slim` and installs packages as `root`; backend pytest emits 2 Starlette deprecation warnings (`import multipart`, `anyio.abc.BlockingPortal`). SonarQube's embedded H2 database displays an evaluation-only warning (acceptable for offline local analysis). | Pin `coverage` image digest and update Starlette/FastAPI usage in future maintenance. |
| **TD-5** | Tooling / Deprecation | Info | `0 min` | SonarQube Community Build `26.11` deprecates the standalone *Security Hotspots* tab in favor of Security issues in *Issues*. Both currently report `0`. | Use the *Issues* Security filter during future reviews and jury demos. |

---

## 6. How to Reproduce This Scan

```powershell
# 1. Start SonarQube locally (wait until healthy at http://localhost:9000)
docker compose -f docker-compose.sonar.yml up -d sonarqube

# 2. Generate backend coverage XML and JUnit XML
docker compose -f docker-compose.sonar.yml run --rm coverage

# 3. Create a Global Analysis Token in http://localhost:9000/account/security, then scan
$sha = git rev-parse --short HEAD
$env:SONAR_TOKEN = "<YOUR_GLOBAL_ANALYSIS_TOKEN>"
$env:SONAR_SCANNER_OPTS = "-Dsonar.projectVersion=$sha"
docker compose -f docker-compose.sonar.yml run --rm scanner
Remove-Item Env:SONAR_TOKEN, Env:SONAR_SCANNER_OPTS -ErrorAction SilentlyContinue
```

To inspect results: open `http://localhost:9000/dashboard?id=seng321-ai-powered-phishing-triage`.
To stop the server without losing historical scan data: `docker compose -f docker-compose.sonar.yml down`.

---

## 7. Checklist Alignment (Issue #70 & PR #76 Review)

- [x] Separate SonarQube stack (`docker-compose.sonar.yml`) and scanner config (`sonar-project.properties`) for backend and frontend
- [x] Server image tag and scanner image digest pinned; `curl` healthcheck fixed for `26.11.0.134175-community`
- [x] `backend/tests_integration` and `e2e` added to `sonar.tests` and `sonar.test.inclusions`
- [x] Analysis executed on integrated codebase (`c8f563a`, post PR `#74` / `34b4a69`)
- [x] Bugs/reliability, security findings, maintainability/code smells, and duplication reviewed
- [x] Zero blocking/high/security findings confirmed; medium finding documented for owner review
- [x] Missing frontend `lcov` coverage import explicitly documented in Technical Debt Register (TD-2)
- [x] Quality Gate (`Passed`) and technical debt report committed under `docs/final/`
