MVP Scope and Acceptance Criteria (#47)

Sprint 2 & Backlog Review: Aligned with INITIAL_PRODUCT_BACKLOG.md (v2.0) and SRS.md (v1.0) — 27 Must items (95 SP) and 2 Could items (6 SP), scoped for Sprint 3 MVP.
Core MVP Features (In Scope):
Authentication (POST /auth/login) and RBAC across Employee and Analyst roles; Administrator exists as a role but has no API or UI access (accounts are created with the CLI).
Report submission via JSON or .eml upload (POST /reports). Not implemented in the MVP: controlled test-mailbox forwarding (US-22) and idempotent duplicate prevention (US-07).
1:1 creation of Report, Case (New), and RiskAssessment (Pending), plus safe text-only parsing (no attachment execution or automatic link visiting).
Advisory AI risk scoring (0–100, Low / Medium / Critical, evidence, model_version) and retry (POST /reports/{id}/analysis) only when analysis_status = Failed.
Analyst triage queue (GET /cases) with Critical > Medium > Low priority sorting, filtering, assignment, notes (POST /cases/{id}/notes), mandatory human final_classification (Phishing / Legitimate / Inconclusive) for Under Review -> Resolved, and append-only CaseHistory (GET /cases/{id}/history).
Acceptance Criteria:
All Must workflows return expected status codes (200/201/202/400/401/403/404/409/413/415) and enforce role/ownership boundaries (401/403).
AI risk scores remain strictly advisory and never auto-resolve a case or overwrite analyst decisions.
Employees see only their own Verified reports in GET /reports. Unverified/Forwarded reports are not produced by the MVP.
No critical release blockers remain open.
Out of Scope (MVP):
Automatic email quarantine/deletion, Outlook/Gmail add-ins, production SSO/Active Directory sync, cross-employee case merging, custom LLM training, full admin UI and API, mailbox ingestion, and Could items (US-20 notifications, US-21 triage metrics; /metrics/summary is not implemented)