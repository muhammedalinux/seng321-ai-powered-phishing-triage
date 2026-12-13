# seng321-ai-powered-phishing-triage

AI-Powered Phishing Triage System (SENG 321 – Fall 2026).

## Project Structure
- `backend/` — FastAPI backend service and `requirements.txt`
- `frontend/` — React (Vite) frontend application and `package.json`
- `docs/` — Project documentation
- `docker-compose.yml` — PostgreSQL, FastAPI backend, and React frontend services

## Quick Start
1. Copy `.env.example` to `.env` if needed.
2. Run `docker compose up --build`
3. Open `http://localhost:5173` (frontend) and `http://localhost:8000/health` (backend).
