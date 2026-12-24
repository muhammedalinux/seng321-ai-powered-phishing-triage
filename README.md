# AI-Assisted Phishing Triage System

SENG 321 term project. Employees report suspicious emails (`.eml` upload or form), the backend parses them and computes a rules-based risk score, and SOC/IT analysts review each case and record the final decision:

**Report suspicious email → analysis & risk score → review in the analyst panel → record the decision**

| Layer | Technology |
| --- | --- |
| Backend | Python 3.11, FastAPI, SQLAlchemy 2, Alembic migrations, JWT (PyJWT) + Argon2 password hashes |
| Database | PostgreSQL 16 |
| Frontend | React 18 + Vite, served as a static bundle by nginx in Docker |
| Delivery | Docker Compose, GitHub Actions CI, SonarQube |

The public API contract is [`docs/OPENAPI.yaml`](docs/OPENAPI.yaml); requirements are in [`docs/SRS.md`](docs/SRS.md).

## Quick start (Docker Compose, one command)

### Prerequisites

- Docker Desktop (Windows/macOS) or Docker Engine (Linux) with **Compose v2** (`docker compose version`)
- Git
- Free host ports `5173` (frontend), `8000` (backend) and `5432` (PostgreSQL, loopback only). They can be changed in `.env`.

Nothing else (Python, Node.js, PostgreSQL) is needed on the host.

### Start

```bash
git clone https://github.com/muhammedalinux/seng321-ai-powered-phishing-triage.git
cd seng321-ai-powered-phishing-triage
docker compose up --build
```

`.env` is **optional**: every variable has a safe local default in `docker-compose.yml`. To override values, copy the template first and edit it:

```bash
cp .env.example .env            # PowerShell: Copy-Item .env.example .env
```

On startup Compose:

1. starts PostgreSQL and waits for its health check,
2. builds the backend, applies all Alembic migrations (`alembic upgrade head`) and creates the demo accounts (idempotent; existing accounts are kept unchanged),
3. starts the API and waits until `GET /health` is healthy,
4. builds the React bundle and serves it with nginx.

### Service URLs

| Service | URL |
| --- | --- |
| Web application | http://localhost:5173 |
| API health check | http://localhost:8000/health |
| Interactive API docs (Swagger) | http://localhost:8000/docs |
| PostgreSQL (host, loopback only) | `localhost:5432` |

### Demo accounts

Created automatically at backend startup when `SEED_DEMO_USERS=true` (the default in Compose). They are synthetic, local-only accounts and are **never** created when `APP_ENV=production`.

| Role | Email | Default password |
| --- | --- | --- |
| Employee (reports emails) | `demo.employee@example.com` | `DemoEmployee#2026` |
| Analyst (reviews cases, records decisions) | `demo.analyst@example.com` | `DemoAnalyst#2026` |

Change them with `DEMO_EMPLOYEE_*` / `DEMO_ANALYST_*` in `.env` (at least 12 characters). A new password only applies to an account that does not exist yet, so reset the database (below) after changing it.

Demo flow: sign in as the Employee and submit a synthetic suspicious email, sign out, sign in as the Analyst, open the case, check the risk score and evidence, and record the final classification.

### Stop, reset and inspect

```bash
docker compose ps                    # service state and health
docker compose logs -f backend       # follow backend logs (migrations, seed, API)
docker compose down                  # stop, keep database data
docker compose down -v               # stop and delete the database volume (full reset)
docker compose up --build -d         # start in the background
```

### Troubleshooting

- **Port already in use**: set `FRONTEND_HOST_PORT`, `BACKEND_HOST_PORT` or `POSTGRES_HOST_PORT` in `.env`. If the backend port changes, also set `VITE_API_URL` (e.g. `http://localhost:8001`) and rebuild with `docker compose up --build`.
- **Login fails after changing `POSTGRES_PASSWORD` or demo passwords**: the old database volume still has the previous values; run `docker compose down -v` and start again.
- **Browser shows CORS errors**: the frontend URL must be listed in `CORS_ALLOWED_ORIGINS`.

## Configuration

| Variable | Default (Compose) | Purpose |
| --- | --- | --- |
| `APP_ENV` | `development` | Runtime mode. `production` requires a unique JWT secret of 32+ characters and disables demo seeding. |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | `phishing_user` / `phishing_pass` / `phishing_triage` | Database credentials; the backend container derives `DATABASE_URL` from them with host `db`. |
| `DATABASE_URL` | built by Compose | Only needed when running the backend directly on the host. |
| `JWT_SECRET_KEY` | local development value | JWT signing secret; set your own random value in `.env`. |
| `JWT_ALGORITHM` | `HS256` | JWT signing algorithm. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | Access-token lifetime. |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000` | Trusted browser origins. |
| `VITE_API_URL` | `http://localhost:8000` | API URL used by the browser; baked into the frontend at build time. |
| `RISK_MEDIUM_THRESHOLD` / `RISK_CRITICAL_THRESHOLD` | `30` / `70` | Risk category thresholds (`0 < medium < critical <= 100`). |
| `SEED_DEMO_USERS` | `true` | Create the demo accounts at startup. |
| `DEMO_EMPLOYEE_EMAIL` / `DEMO_EMPLOYEE_PASSWORD` | see above | Demo Employee account. |
| `DEMO_ANALYST_EMAIL` / `DEMO_ANALYST_PASSWORD` | see above | Demo Analyst account. |
| `BACKEND_HOST_PORT` / `FRONTEND_HOST_PORT` / `POSTGRES_HOST_PORT` | `8000` / `5173` / `5432` | Host ports. |

Never commit `.env` files or real secrets; CI fails if one is committed. See [`.env.example`](.env.example).

## Creating additional users

The API intentionally has no public user-administration endpoint. Create accounts with the interactive CLI (the password is prompted and stored as an Argon2 hash):

```bash
docker compose exec backend python -m app.cli create-user --email analyst2@example.com --role Analyst
```

Roles: `Employee`, `Analyst`, `Administrator`.

## Run without Docker (development)

Use Python 3.11+, Node.js 20 and a PostgreSQL 16 instance (for example only the Compose database: `docker compose up -d db`).

```bash
cp .env.example .env
cd backend
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
SEED_DEMO_USERS=true python -m app.seed    # PowerShell: $env:SEED_DEMO_USERS="true"; python -m app.seed
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Frontend, in a second terminal:

```bash
cd frontend
npm ci
npm run dev                     # http://localhost:5173
```

## Tests

Backend unit tests (from `backend/`):

```bash
python -m pip install -r requirements-dev.txt
python -m pytest --cov=app --cov-fail-under=50 --cov-report=term-missing
```

Unit tests use an isolated in-memory SQLite database; runtime and migrations use PostgreSQL through Docker Compose. Frontend tests and build run from `frontend/` with `npm ci`, `npm test` and `npm run build`.

Integration tests live under `backend/tests_integration/` (API + PostgreSQL) and end-to-end browser tests live under `e2e/` (Playwright against the Docker Compose stack). Results and run instructions are documented in [`docs/final/integration-e2e-test-report.md`](docs/final/integration-e2e-test-report.md).

## CI

[GitHub Actions](.github/workflows/ci.yml) runs five jobs on pushes and pull requests to `develop`/`main`: **Repository & OpenAPI Validation** (including a committed-secret check), **Backend Build, Unit Tests & Coverage (>=50%)**, **Frontend Build & Tests**, **Backend Integration Tests (PostgreSQL)**, and **End-to-End Tests (Docker Compose + Playwright)**. Test and coverage reports are uploaded as downloadable workflow artifacts.
