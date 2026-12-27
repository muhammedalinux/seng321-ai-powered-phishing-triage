# Sprint 3 MVP – Runtime Configuration, Startup & Release Guide

**Project:** AI-Assisted Phishing Triage System  
**Sprint:** Sprint 3 (MVP)  
**Target Release Tag:** `v0.1.0-mvp`  
**CI Workflow:** [GitHub Actions CI Pipeline](../../.github/workflows/ci.yml)

---

## 1. Prerequisites

Ensure the following tools are installed on the host machine before starting the MVP:
* **Python:** 3.11 or higher
* **Node.js & npm:** Node.js 20.x LTS or higher
* **Git:** Latest stable version
* **Database:** PostgreSQL 16 (the MVP rules-based intake backend does not require LLM credentials)

---

## 2. Environment & Secrets Configuration

All runtime configuration is externalized via environment variables to prevent hardcoding credentials in the repository.

1. Copy the sanitized environment template at the repository root:

        cp .env.example .env

2. Open `.env` and populate local values (`DATABASE_URL`, `POSTGRES_PASSWORD`, `JWT_SECRET_KEY`, `CORS_ALLOWED_ORIGINS`).
3. Optionally set `RISK_MEDIUM_THRESHOLD` (default `30`) and `RISK_CRITICAL_THRESHOLD` (default `70`); both must satisfy `0 < medium < critical <= 100`.
4. **Security Rule:** `.env` files are excluded via `.gitignore` and validated by the CI secret hygiene check. Never commit `.env` or real API keys.

---

## 3. Local Startup Instructions

### 3.1 Docker Compose (recommended)

From the repository root, run `docker compose up --build`. Compose waits for PostgreSQL, applies Alembic migrations, and starts the API and the React/Vite frontend (dev server on port 5173). The API health endpoint is `http://localhost:8000/health` and its interactive documentation is `http://localhost:8000/docs`.

### 3.2 Backend API (`backend/`)

1. Navigate to the backend directory and create a virtual environment:

        cd backend
        python -m venv .venv
        source .venv/bin/activate   # Windows: .venv\Scripts\activate

2. Install dependencies:

        pip install -r requirements.txt

3. Apply migrations and start the FastAPI server (default port `8000`):

        alembic upgrade head
        uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

4. Verify interactive API documentation at `http://localhost:8000/docs`.

### 3.3 Frontend Web Application (`frontend/`)

1. Open a second terminal and navigate to the frontend directory:

        cd frontend

2. Install Node.js dependencies:

        npm install

3. Start the development server:

        npm run dev

4. Access the web interface at `http://localhost:5173`.

---

## 4. Automated CI & Test Verification

Before tagging any MVP release, verify that the **Sprint 3 MVP CI Pipeline** (`.github/workflows/ci.yml`) passes on the target `develop` commit:
* **Repository & OpenAPI Validation:** Confirms valid YAML/OpenAPI schemas and zero committed `.env` secrets.
* **Backend Unit Tests & Coverage Gate:** From `backend/`, runs `python -m pytest --cov=app --cov-fail-under=50`; coverage measures application code in `app/` and enforces **`>= 50%`**.
* **Frontend Build & Tests:** Runs `npm run build` and test suites.
* **Artifacts:** Test (`junit.xml`) and coverage (`coverage.xml`, `htmlcov`) reports are published in the GitHub Actions run summary.

---

## 5. Pre-Release Smoke Test Checklist

Execute the following smoke tests on the candidate release commit prior to publishing `v0.1.0-mvp`:

> **Test users:** Create accounts first with `python -m app.cli create-user --email <address> --role <Employee|Analyst>`. Use an email with a valid domain such as `example.com`; addresses ending in `.test` are rejected by the API.

- [ ] **Health Check:** `GET /health` (or `/docs`) returns HTTP `200 OK`.
- [ ] **Authentication:** Test user/analyst login issues a valid JWT token.
- [ ] **Phishing Report Submission:** Submitting a sample email payload or `.eml` file creates a report and linked case (`investigation_status=New`).
- [ ] **AI Risk Assessment:** Risk analysis completes (or becomes `Failed` on an error, the 30-second limit, or a full analysis queue) and returns a risk score/verdict.
- [ ] **Frontend End-to-End Flow:** Web UI loads without console errors, displays submitted cases, and allows analyst review actions.
