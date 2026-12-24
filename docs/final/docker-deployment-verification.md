# Final Docker Deployment — Verification Evidence (Issue #68)

**Owner:** Muhammed Ali Bakır (`@muhammedalinux`, DevOps Engineer)
**Related:** #68, #25 (deployment plan), #55
**Scope:** The whole application starts with one command, `docker compose up --build`, on a machine that only has Docker.

## 1. What changed

| File | Change |
| --- | --- |
| `docker-compose.yml` | Health checks for `db` and `backend`; the frontend waits for a healthy backend. Development bind mounts and fixed `container_name`s removed so the images run exactly what was built and several copies can run side by side. Configurable host ports; PostgreSQL published on loopback only. |
| `backend/Dockerfile` | Runs as an unprivileged user; startup = `alembic upgrade head` → `python -m app.seed` → `uvicorn app.main:app`; image health check on `/health`. |
| `backend/app/seed.py` | Idempotent creation of the synthetic demo Employee and Analyst accounts (Argon2 hashes); never runs when `APP_ENV=production`. Covered by `backend/tests/test_seed.py`. |
| `frontend/Dockerfile`, `frontend/nginx.conf` | Multi-stage build: Vite bundle built with `VITE_API_URL`, served by nginx on host port 5173 (same port as before, so the #69 E2E tests are unaffected). |
| `backend/.dockerignore`, `frontend/.dockerignore` | Keep `.env`, virtualenvs, `node_modules` and build output out of the images. |
| `.env.example`, `README.md` | Every variable documented; start/stop/reset commands, service URLs, demo accounts, troubleshooting. |
| `.gitattributes` | Shell scripts, Dockerfiles and nginx config keep LF endings on Windows checkouts. |

## 2. Verification procedure

Run on 20 December 2026, Windows 11 + Docker Desktop (Engine 29.1.3, Compose v2.40.3), from a **clean copy** of the branch in a separate directory with **no `.env` file**, a separate Compose project name and no pre-existing volumes:

```bash
docker compose -p triage-cleanroom up --build -d
docker compose -p triage-cleanroom ps
curl -i http://localhost:8000/health
docker compose -p triage-cleanroom exec -T backend alembic current
# main-flow smoke test through the REST API (employee report → analysis → analyst decision)
docker compose -p triage-cleanroom restart backend          # seed idempotency
docker compose -p triage-cleanroom down -v                  # cleanup
```

> This run used the branch before merge. It is repeated on the final release candidate (after Ezgi's check on 24 December) and the final commit/tag is recorded in §4.

## 3. Results (observed output)

### 3.1 Services

```
NAME                          SERVICE    STATUS                    PORTS
triage-cleanroom-backend-1    backend    Up 18 seconds (healthy)   0.0.0.0:8000->8000/tcp
triage-cleanroom-db-1         db         Up 23 seconds (healthy)   127.0.0.1:5432->5432/tcp
triage-cleanroom-frontend-1   frontend   Up 12 seconds (healthy)   0.0.0.0:5173->80/tcp
```

### 3.2 Migrations and demo accounts (backend startup log)

```
INFO  [alembic.runtime.migration] Running upgrade  -> 0001_initial, Create initial identity, report, case, assessment, and audit tables.
INFO  [alembic.runtime.migration] Running upgrade 0001_initial -> 0002_report_safe_metadata, ...
INFO [app.seed] Created demo account demo.employee@example.com
INFO [app.seed] Created demo account demo.analyst@example.com
INFO:     Uvicorn running on http://0.0.0.0:8000
```

`alembic current` → `0002_report_safe_metadata (head)`.

After `docker compose restart backend` the seed kept the accounts unchanged and the `users` table still had exactly two rows:

```
INFO [app.seed] Demo account demo.employee@example.com already exists; kept unchanged
INFO [app.seed] Demo account demo.analyst@example.com already exists; kept unchanged
```

### 3.3 Health, frontend and CORS

```
GET http://localhost:8000/health  → HTTP/1.1 200 OK  {"status":"ok","service":"phishing-triage-backend"}
GET http://localhost:5173/        → 200 text/html
OPTIONS /api/v1/auth/login (Origin: http://localhost:5173) → 200, access-control-allow-origin: http://localhost:5173
```

The built JavaScript bundle contains the API base URL `http://localhost:8000` (browser → host port), while the backend reaches PostgreSQL through the service name `db`.

### 3.4 Main flow through the API (synthetic email)

```
1. employee login: 200 Employee
   wrong password: 401
2. report submitted: 201
3. analyst login: 200 Analyst
4. analysis: Completed score= 70 category= Critical evidence_items= 3
5a. start review: 200 Under Review
    invalid transition back to New: 409
5b. analyst decision: 200 Resolved Phishing
6. audit history entries: 200 ['ReportCreated', 'StatusChanged', 'StatusChanged', 'ClassificationSet']
7. employee cannot decide (RBAC): 403
```

### 3.5 Web interface

Analyst signed in through the containerised frontend (no browser console errors), case queue served by the real API:

![Analyst case queue served from Docker](assets/docker-analyst-queue.jpg)

### 3.6 Unit tests

`python -m pytest --cov=app --cov-fail-under=50` in `backend/`: **91 passed**, total coverage **86.40%** (local run, same command as CI).

## 4. Final release record

| Item | Value |
| --- | --- |
| Final commit / tag | _to be filled after the develop → main merge_ |
| Clean-start re-run on final tag | _to be filled_ |
| CI run link | _to be filled_ |
