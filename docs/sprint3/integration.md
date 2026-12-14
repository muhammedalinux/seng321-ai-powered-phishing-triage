# Sprint 3 Frontend and Backend Integration

## Contract audit

| Area | Finding | Resolution |
| --- | --- | --- |
| API origin | Frontend uses `VITE_API_URL`, but the sample environment used a different variable; OpenAPI pointed to port 8080 while Compose exposes 8000. | Aligned `.env.example` and OpenAPI with the frontend and Compose URL (`http://localhost:8000/api/v1`). |
| Case review | Frontend called `PATCH /cases/{id}`, `POST /cases/{id}/notes`, and `GET /cases/{id}/history`, but the backend only implemented case reads. | Implemented the missing analyst-only routes, lifecycle checks, assignment validation, note persistence, and append-only history. Added CORS support for PATCH. |
| Authentication and roles | The frontend initially exposed fabricated cases and allowed mode toggling without authentication. | Removed the simulated workflow. Employee sessions can submit reports; Analyst sessions can inspect and review real cases. A 401 clears the session and requests sign-in. Backend role checks remain authoritative. |
| Employee report status | `GET /reports` enforced ownership in the backend but was not connected to the frontend. | Added an Employee report history showing each owned report's ID, subject, timestamp, linked case, and investigation status. It does not expose risk scores, evidence, or analyst notes. |
| Analysis state | Case details did not refresh while analysis was Pending. | Case inspection polls the real case endpoint up to eight times at 1.25 second intervals, then leaves Pending visible with a manual refresh option. |
| Errors and empty states | Demo records could mask unavailable APIs, and case history errors were silently ignored. | Empty/error/loading states use API results only; history failures surface as errors. |
| Metrics | `/metrics/summary` is declared as a Could priority contract but is not implemented or used by the MVP interface. | Deferred outside the MVP workflow; no frontend call depends on it. |

## Local startup and safe test users

Prerequisites: Docker Engine/Desktop with Compose v2, Node.js 20+, and Python 3.11+ for the CLI. Copy `.env.example` to `.env`, replace the JWT secret with a random local value, then run:

```bash
docker compose up --build
```

Compose waits for PostgreSQL health, runs `alembic upgrade head`, then starts the API and Vite frontend. The API is at `http://localhost:8000`; the UI is at `http://localhost:5173`. The browser calls the host API URL configured by `VITE_API_URL`.

In another terminal, provision local-only users from `backend/`:

```bash
python -m app.cli create-user --email analyst@example.com --role Analyst
python -m app.cli create-user --email employee@example.com --role Employee
```

The CLI prompts for passwords and stores Argon2 hashes. Use syntactically valid `example.com` account addresses; `.test` is a special-use email suffix rejected by the API's email validator. Submit only harmless synthetic messages. Sign in as Employee to create a report, then sign out and sign in as Analyst to inspect its case, review the advisory assessment, add a note, and save a final classification. The analysis worker never visits URLs or opens attachments.

## Validation commands and evidence

```bash
# backend/
python -m pytest --cov=app --cov-fail-under=50 --cov-report=term-missing

# frontend/
npm ci
npm test
npm run build
```

Runtime verification in the local Compose environment:

- Docker Engine 29.1.5 started the existing PostgreSQL 16, FastAPI, and Vite services successfully.
- PostgreSQL health check passed; `alembic current` reported `0002_report_safe_metadata (head)`; `/health` returned `200`.
- Vite served the frontend on port 5173. CORS preflight from `http://localhost:5173` to authenticated `POST /api/v1/reports` returned `200` and allowed `Authorization`, `Content-Type`, and `PATCH`.
- A synthetic Employee authenticated, submitted JSON report `362a9ce7-a59a-4ea5-ad98-e8199939a3e7`, and retrieved it in report history. The linked case was `f56f38c2-f14f-403e-9ce9-f3c3604cf612`.
- Analysis reached `Completed` with Low risk, score 15, and one evidence item. A synthetic Analyst moved the case to Under Review, added a note, retrieved history, and resolved it as `Inconclusive`.
- No-token case access returned `401`; Employee access to the analyst queue returned `403`; invalid report submission returned `400`.
- After restarting the backend container, PostgreSQL still returned the same Completed assessment, score, evidence, and Inconclusive final classification.
- Focused backend auth/report regression tests: 11 passed. Frontend tests: 5 passed, including API failure, loading, empty queue, and expired-session states. Frontend production build passed.

The in-app browser-control tool was not available in this session, so the browser-based interaction itself could not be performed. The API workflow and UI component regression tests provide verification evidence, but they do not substitute for that browser walkthrough. GitHub Actions run [49363571267](https://github.com/muhammedalinux/seng321-ai-powered-phishing-triage/actions/runs/49363571267) also completed successfully on the pushed source: 85 backend tests passed at 87.01% application coverage; frontend production build and 3 frontend tests passed; OpenAPI validation and secret hygiene passed.

## Known limitations

- Repeating the runtime checks requires Docker Engine and PostgreSQL through Compose.
- The current app session lacks the in-app browser control tool; a real browser walkthrough remains outstanding.
- The merged risk-analysis queue is process-local. Completed assessments persist in PostgreSQL, but an application restart during a pending analysis may leave it Pending until a durable queue/reconciliation mechanism is added.
- Admin workflows, metrics, email forwarding, and other Could/out-of-scope features remain deferred.
