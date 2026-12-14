# Advisory email analysis (Issue #49)

The backend parses `.eml` files with Python's standard-library MIME parser and reads only bounded `text/plain` bodies. It never opens URLs, runs attachments, renders HTML, or contacts external services. JSON requests are limited to 2 MiB and `.eml` uploads to 5 MiB. MIME parsing is capped at 100 parts, 50 attachment metadata entries, 100 URLs, and 1,000,000 body characters. The parser records allowlisted header and attachment metadata with provenance in `reports.safe_metadata`; attachment bytes are not persisted.

## Deterministic ruleset

The ruleset identifier is `ruleset-1.0.0`. The engine assigns one contribution per independent rule family and caps the total at 100:

| Rule family | Points | Evidence source |
| --- | ---: | --- |
| Credential, account, code, or payment request language | 30 | Subject and body text |
| Urgency or threat-of-loss language | 15 | Subject and body text |
| Reply-To domain differs from sender domain | 20 | Parsed `Reply-To` header |
| URL family | 15–30 | Maximum of insecure HTTP, literal IP, punycode, long hostname, or malformed host signals; characteristics in this family are grouped to avoid double-counting |
| Executable/script-like attachment filename | 25 | Attachment filename metadata |

The URL family uses its single strongest signal. The other rule families cover separate evidence classes. The score is the sum of matched rule-family contributions, clamped to 0–100. An absent indicator adds no points and does not imply that a security control passed.

Categories use configurable environment variables `RISK_MEDIUM_THRESHOLD` (default 30) and `RISK_CRITICAL_THRESHOLD` (default 70). Scores below Medium are Low; scores at or above Medium and below Critical are Medium; scores at or above Critical are Critical. Configuration must satisfy `0 < medium < critical <= 100`. Defaults place a single high-weight URL or credential signal in Medium and require multiple independent signal families for Critical.

Evidence strings identify the source field and rule while avoiding full message excerpts. JSON-submitted fields use `json.*` provenance; extracted MIME fields use `eml.*` provenance. A completed score is advisory and never writes `Case.final_classification` or `Case.investigation_status`.

## Lifecycle and execution limits

Accepted reports and their linked Cases and Pending RiskAssessments are committed before work is scheduled. A bounded process-local executor runs at most two analyses at once and queues at most 30 more. Saturation marks an assessment Failed with a retryable diagnostic. `POST /api/v1/reports/{id}/analysis` uses an atomic Failed-to-Pending update and returns 202; Pending and Completed assessments return 409. Analysis failures preserve the Report, Case, investigation status, and analyst classification.

The executor is an MVP mechanism: queue contents are lost on process restart, and multiple application workers have separate queues. A durable shared job queue is needed before horizontal scaling. The current deterministic local rules do not call model or threat-intelligence providers.
