# AI-Assisted Phishing Triage System

SENG 321 Sprint 3 MVP. The backend is a Python/FastAPI modular monolith backed by PostgreSQL. The public contract is maintained in [`docs/OPENAPI.yaml`](docs/OPENAPI.yaml); MVP scope and acceptance criteria are in [`docs/sprint-3/MVP_SCOPE.md`](docs/sprint-3/MVP_SCOPE.md).

## Run locally with Docker Compose

Prerequisites: Docker Engine/Desktop with Compose v2.

1. Copy `.env.example` to `.env` and replace `JWT_SECRET_KEY` with a local random value. PostgreSQL compose credentials default to local development values; override `POSTGRES_USER`, `POSTGRES_PASSWORD`, and `POSTGRES_DB` in `.env` if desired.
2. Start PostgreSQL and the API:

   ```bash
   docker compose up --build
   ```

   Compose applies Alembic migrations before starting the API and also starts the frontend.
3. Check `http://localhost:8000/health`, open `http://localhost:8000/docs`, and use the frontend at `http://localhost:5173`.
4. In a second terminal, create test users from `backend/` with the interactive CLI:

   ```bash
   python -m app.cli create-user --email analyst@example.test --role Analyst
   python -m app.cli create-user --email employee@example.test --role Employee
   ```

   The CLI prompts for a password and stores only its Argon2 hash. Sign in to the frontend as an Employee to submit a synthetic report and track its case status, then sign out and in as an Analyst to review the resulting case. Analysis runs asynchronously; case details refresh for a bounded period while it is pending and display the API's eventual status and evidence.

## Run the backend directly

Use Python 3.11+ and a PostgreSQL 16 instance. From the repository root:

```bash
cp .env.example .env
cd backend
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
python -m app.cli create-user --email analyst@example.com --role Analyst
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Create an Employee account using the same command with `--role Employee`. Passwords are entered interactively and stored as Argon2 hashes. The API intentionally has no public user-administration endpoint in the MVP.

## Configuration

| Variable | Purpose |
| --- | --- |
| `APP_ENV` | Runtime mode. Production requires a unique JWT secret. |
| `DATABASE_URL` | SQLAlchemy PostgreSQL connection URL, e.g. `postgresql://user:password@localhost:5432/phishing_triage`. |
| `JWT_SECRET_KEY` | JWT signing secret; use at least 32 random characters in production. |
| `JWT_ALGORITHM` | JWT signing algorithm; defaults to `HS256`. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access-token lifetime; defaults to 60 minutes. |
| `CORS_ALLOWED_ORIGINS` | Comma-separated list of trusted browser origins. |

Do not commit `.env` files or real secrets. See `.env.example` for a sanitized local template.

## Backend tests

From `backend/`, install the test packages and run:

```bash
python -m pip install -r requirements.txt pytest pytest-cov httpx
python -m pytest --cov=app --cov-fail-under=50 --cov-report=term-missing
```

Coverage is measured against application code in `app/`; tests are excluded. CI uses the same test invocation and enforces a 50% minimum.

Automated backend tests use an isolated in-memory SQLite database for repeatable checks. Runtime integration and migrations use PostgreSQL through Docker Compose; SQLite is not a substitute for that verification. Frontend tests and build run from `frontend/` with `npm ci`, `npm test`, and `npm run build`.
