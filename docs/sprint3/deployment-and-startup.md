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
* **Database / LLM Access:** PostgreSQL instance (or configured local MVP database) and valid LLM API credentials

---

## 2. Environment & Secrets Configuration

All runtime configuration is externalized via environment variables to prevent hardcoding credentials in the repository.

1. Copy the sanitized environment template at the repository root:
   ```bash
   cp .env.example .env
