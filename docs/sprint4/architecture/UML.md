# UML Diagrams

## 1. Document Information

| Field | Value |
| --- | --- |
| Project | AI-Assisted Phishing Triage System |
| Course | SENG 321 – Software Engineering Project |
| Document | UML Diagrams |
| Version | 1.1 final |
| Status | Final (matches main @ 74616dc) |
| Related issues | GitHub Issue #24, GitHub Issue #71 |

This document describes the implemented structure and behavior of the system. The diagrams are Mermaid sources, so they stay editable and version-controlled.

The models are aligned with [C4.md](C4.md), [OPENAPI.yaml](../../OPENAPI.yaml), and the code in `backend/app/`. Parts of the original design that were not built are listed in [C4.md, Section 9](C4.md#9-not-implemented-in-the-mvp) and are not drawn here.

## 2. Modeling Conventions

- `Report` is one submitted suspicious email. `Case` is the investigation record for exactly one Report. `RiskAssessment` is the advisory automated result of one Case.
- `Case.investigation_status` and `RiskAssessment.analysis_status` have independent lifecycles.
- Names, fields, and enum values are the ones used in `backend/app/models/entities.py` (for example `Under Review`).
- Email content, headers, URLs, and attachment metadata are untrusted data.
- Participant names in sequence diagrams are the same as the container names in C4.md.

## 3. UML Use Case Diagram

```mermaid
flowchart LR
    employee["Employee"]
    analyst["Analyst"]
    sys["System<br/>(Analysis Runner)"]
    cli["Account creation<br/>Demo seed at startup (python -m app.seed)<br/>or CLI: python -m app.cli create-user<br/>(not a system use case)"]

    subgraph system["AI-Assisted Phishing Triage System"]
        UC1((Sign in))
        UC2(("Submit report<br/>JSON or .eml"))
        UC3((View own report history))
        UC4((View case queue))
        UC5((View case detail and history))
        UC6(("Update status, assignee<br/>and final classification"))
        UC7((Add note))
        UC8((Retry failed analysis))
        UC9((Parse email content))
        UC10((Assess risk))
    end

    employee --> UC1
    employee --> UC2
    employee --> UC3
    analyst --> UC1
    analyst --> UC4
    analyst --> UC5
    analyst --> UC6
    analyst --> UC7
    analyst --> UC8
    sys --> UC9
    sys --> UC10
    UC2 -.->|includes| UC9
    UC2 -.->|starts| UC10
    UC8 -.->|starts| UC10
    cli -.->|creates accounts| UC1
```

### 3.1 Use case notes

| Use case | Actor | Important rule |
| --- | --- | --- |
| Sign in | Employee, Analyst | `POST /auth/login` returns a JWT. An Administrator can sign in but has no allowed endpoint, and the web UI shows no workflow for it. |
| Submit report | Employee | `POST /reports` with JSON (up to 2 MB) or an `.eml` file (up to 5 MB). Creates one Report, one Case (`New`), and one RiskAssessment (`Pending`). |
| View own report history | Employee | `GET /reports` and `GET /reports/{id}` return only the employee's own `Verified` reports, with no risk details or notes. |
| View case queue | Analyst | `GET /cases` with filters and `priority` or `newest` sort. |
| View case detail and history | Analyst | `GET /cases/{id}` and `GET /cases/{id}/history`. Analysts can also read any report with `GET /reports/{id}`. |
| Update status, assignee, classification | Analyst | `PATCH /cases/{id}`. Allowed transitions: `New` → `Under Review` → `Resolved`. Resolving needs a `final_classification`. |
| Add note | Analyst | `POST /cases/{id}/notes` adds a `NoteAdded` history entry. |
| Retry failed analysis | Analyst | `POST /reports/{id}/analysis`; allowed only when `analysis_status` is `Failed`. |
| Parse email content | System | `.eml` is parsed as text; for JSON reports, URLs are extracted from the body. Nothing is executed or opened. |
| Assess risk | System | Offline rules give a score (0–100) and a category. The result is advisory only. |

The Docker deployment seeds one demo Employee and one demo Analyst account at startup (`python -m app.seed`). Other accounts, including `Administrator`, are created with the command line. There is no admin API or UI.

## 4. Sequence Diagram – Report Processing

This diagram shows the manual web submission and the background analysis.

```mermaid
sequenceDiagram
    actor Employee
    participant UI as Web UI
    participant API as REST API
    participant DB as PostgreSQL
    participant Runner as Analysis Runner
    participant Rules as email_analysis

    Employee->>UI: Fill report form or choose .eml file
    UI->>API: POST /api/v1/reports (Bearer JWT)

    alt Missing or invalid token
        API-->>UI: 401
    else Role is not Employee
        API-->>UI: 403
    else Wrong content type, extension or size
        API-->>UI: 415 or 413
    else Invalid data
        API-->>UI: 400
    else Valid request
        opt .eml upload
            API->>Rules: parse_eml(bytes)
            Rules-->>API: sender, subject, body, URLs, safe_metadata
        end
        API->>DB: Save Report, Case (New), RiskAssessment (Pending), history ReportCreated
        alt Database error
            API-->>UI: 500
        else Saved
            API-->>UI: 201 Report with case_id
            API->>Runner: enqueue_analysis(report_id) (background task)
            alt Queue full (2 running + 30 waiting)
                Runner-->>API: false
                API->>DB: RiskAssessment = Failed ("queue is temporarily full")
            else Accepted
                Runner->>DB: Load Report and RiskAssessment
                Runner->>Rules: score_email(...)
                Rules-->>Runner: score, category, evidence
                Note over Runner,Rules: Time is checked after scoring returns,<br/>a running job is not interrupted
                alt Finished within 30 seconds
                    Runner->>DB: RiskAssessment = Completed
                else Timeout or error
                    Runner->>DB: RiskAssessment = Failed (generic reason)
                end
            end
        end
    end

    opt Analyst retries a Failed analysis
        UI->>API: POST /api/v1/reports/{id}/analysis
        alt analysis_status is not Failed
            API-->>UI: 409
        else Failed
            API->>DB: RiskAssessment = Pending (result cleared)
            API-->>UI: 202
            API->>Runner: enqueue_analysis(report_id)
        end
    end
```

### 4.1 Processing invariants

1. Report, Case, and RiskAssessment are saved in one transaction.
2. The `201` response is sent before analysis starts; the UI re-reads the case while it is `Pending`.
3. A failed analysis never deletes the Report or changes the Case status.
4. Analysis does not set `final_classification`, and it does not write case history.
5. The time is checked after scoring returns; a running job is not interrupted, and the assessment becomes `Failed` if 30 seconds were exceeded.
6. The queue is in the process memory; queued jobs are lost on restart (see [C4.md, Section 13](C4.md#13-architectural-decisions--known-limitations)).

## 5. Sequence Diagram – Case Review and Status Update

```mermaid
sequenceDiagram
    actor Analyst
    participant UI as Web UI
    participant API as REST API
    participant DB as PostgreSQL

    Analyst->>UI: Open case queue
    UI->>API: GET /api/v1/cases?sort=priority
    alt Missing or invalid token
        API-->>UI: 401
    else Role is not Analyst
        API-->>UI: 403
    else Invalid filter or sort value
        API-->>UI: 400
    else OK
        API->>DB: Load cases with reports and assessments
        API-->>UI: 200 CaseList (Critical, Medium, Low, unscored)
    end

    Analyst->>UI: Open a case
    UI->>API: GET /api/v1/cases/{id}
    API-->>UI: 200 Case (or 404)
    UI->>API: GET /api/v1/cases/{id}/history
    API-->>UI: 200 history entries, oldest first

    Analyst->>UI: Start review
    UI->>API: PATCH /api/v1/cases/{id} {investigation_status: Under Review}
    API->>DB: Save status, add history StatusChanged
    API-->>UI: 200 Case

    opt Add note
        UI->>API: POST /api/v1/cases/{id}/notes {note_text}
        alt Blank or too long note
            API-->>UI: 400
        else OK
            API->>DB: Add history NoteAdded
            API-->>UI: 201 history entry
        end
    end

    Analyst->>UI: Save verdict and resolve
    UI->>API: PATCH /api/v1/cases/{id} {investigation_status: Resolved, final_classification}
    alt Transition not allowed (for example New to Resolved)
        API-->>UI: 409
    else Resolved without final_classification
        API-->>UI: 400
    else assignee_id is not an active Analyst
        API-->>UI: 400
    else Case is already Resolved and a value changes
        API-->>UI: 409
    else OK
        API->>DB: Save status and classification, add history StatusChanged and ClassificationSet
        API-->>UI: 200 Case (Resolved)
    end
```

### 5.1 PATCH rules

- At least one field is required and no field may be `null` (`400`).
- Only `New` → `Under Review` and `Under Review` → `Resolved` are allowed; the same status is accepted and changes nothing.
- `final_classification` can be set at any time before the case is `Resolved`.
- A `Resolved` case cannot be changed; sending the same values returns `200`.
- Every change adds a history entry: `StatusChanged`, `ClassificationSet`, or `AssigneeChanged`.

## 6. UML Class Diagram

The class diagram matches `backend/app/models/entities.py`. Types follow the SQLAlchemy columns. Nullable columns are listed in Section 7.

```mermaid
classDiagram
    class User {
        +String id
        +String email
        +String password_hash
        +Role role
        +Boolean active
        +DateTime created_at
    }

    class Report {
        +String id
        +String source_channel
        +String submitter_id
        +String submitter_attribution_status
        +String sender_address
        +String subject
        +Text body_text
        +JSON urls
        +JSON safe_metadata
        +DateTime created_at
    }

    class Case {
        +String id
        +String report_id
        +InvestigationStatus investigation_status
        +FinalClassification final_classification
        +String assignee_id
        +DateTime created_at
        +DateTime updated_at
    }

    class RiskAssessment {
        +String id
        +String case_id
        +AnalysisStatus analysis_status
        +String risk_category
        +Integer score
        +JSON evidence
        +String model_version
        +Text failure_reason
        +DateTime completed_at
    }

    class CaseHistory {
        +String id
        +String case_id
        +String actor_id
        +String action_type
        +Text note_text
        +Text old_value
        +Text new_value
        +DateTime timestamp
    }

    class Role {
        <<enumeration>>
        Employee
        Analyst
        Administrator
    }

    class InvestigationStatus {
        <<enumeration>>
        New
        Under Review
        Resolved
    }

    class AnalysisStatus {
        <<enumeration>>
        Pending
        Completed
        Failed
    }

    class FinalClassification {
        <<enumeration>>
        Phishing
        Legitimate
        Inconclusive
    }

    class routes {
        <<module app.api.routes>>
        login()
        create_report()
        retry_report_analysis()
        list_reports()
        get_report()
        list_cases()
        get_case()
        update_case()
        add_case_note()
        list_case_history()
    }

    class email_analysis {
        <<module app.services>>
        parse_eml()
        extract_urls()
        score_email()
        classify_score()
    }

    class analysis_runner {
        <<module app.services>>
        enqueue_analysis()
    }

    User "0..1" --> "0..*" Report : submits
    Report "1" *-- "1" Case : has
    Case "1" *-- "1" RiskAssessment : has
    Case "1" *-- "0..*" CaseHistory : records
    User "0..1" --> "0..*" Case : assignee
    User "0..1" --> "0..*" CaseHistory : actor
    User --> Role
    Case --> InvestigationStatus
    Case --> FinalClassification
    RiskAssessment --> AnalysisStatus
    routes ..> email_analysis : uses
    routes ..> analysis_runner : uses
    analysis_runner ..> email_analysis : score_email
```

`risk_category` is a plain string (`Low`, `Medium`, `Critical`) and has no enum class in the code. `action_type` is a plain string.

The business logic is in modules and functions, not service classes: request handling and workflow rules are in `routes`, parsing and risk rules in `email_analysis` (`score_email`), and the queue in `analysis_runner` (`enqueue_analysis`). There is no `ParsedEvidence` class; parsed content is stored in `Report.urls` and `Report.safe_metadata`.

## 7. Class Responsibilities and Invariants

| Class | Responsibility | Key invariant |
| --- | --- | --- |
| `User` | Identity, role, and `active` flag. | Email is unique. Only active users can use the API. |
| `Report` | One submitted email with parsed content (`urls`, `safe_metadata`). | One Report has exactly one Case. `source_channel` is `Manual` and `submitter_attribution_status` is `Verified` in the MVP. |
| `Case` | Investigation state, assignee, and final decision. | `Resolved` requires `final_classification`. A `Resolved` case cannot change. |
| `RiskAssessment` | Advisory automated result. | The category is not the analyst's classification. `score` is 0–100. |
| `CaseHistory` | Append-only record of actions and notes. | Written only by the API, with `actor_id` and `timestamp`. |

Nullable columns: `Report.submitter_id`, `Report.body_text`; `Case.final_classification`, `Case.assignee_id`; `RiskAssessment.risk_category`, `score`, `model_version`, `failure_reason`, `completed_at`; `CaseHistory.actor_id`, `note_text`, `old_value`, `new_value`.

## 8. State Models

### 8.1 Case state (`investigation_status`)

```mermaid
stateDiagram-v2
    state "Under Review" as UnderReview
    [*] --> New : report accepted
    New --> UnderReview : PATCH status
    UnderReview --> Resolved : PATCH status with final_classification
    Resolved --> [*]
```

- Other transitions (for example `New` → `Resolved`) return `409`.
- Resolving without a `final_classification` returns `400`.
- `Resolved` is final: status, assignee, and classification cannot change.

### 8.2 Risk assessment state (`analysis_status`)

```mermaid
stateDiagram-v2
    [*] --> Pending : report accepted
    Pending --> Completed : rules finished within 30 seconds
    Pending --> Failed : error, timeout or queue full
    Failed --> Pending : Analyst retry
    Completed --> [*]
```

- Retry (`POST /reports/{id}/analysis`) works only from `Failed`; otherwise `409`.
- The time is checked after scoring returns; a running job is not interrupted, and the assessment becomes `Failed` if 30 seconds were exceeded.
- The two states are independent: a `Failed` assessment does not change, hide, or close the Case.

## 9. Consistency with C4 and OpenAPI

| UML model | C4.md | OPENAPI.yaml |
| --- | --- | --- |
| Use case diagram | Section 3 (Employee, Analyst; admin by CLI) and Section 9 (not implemented) | Operations `login`, `createReport`, `listReports`, `getReport`, `listCases`, `getCase`, `updateCase`, `addCaseNote`, `listCaseHistory`, `retryReportAnalysis` |
| Report processing sequence | Section 8.1 and Analysis Runner (6.4) | `POST /reports` (201, 400, 401, 403, 413, 415, 500) and `POST /reports/{id}/analysis` (202, 409) |
| Case review sequence | Section 8.2 | `GET /cases`, `GET /cases/{id}`, `PATCH /cases/{id}` (200, 400, 409), `POST /cases/{id}/notes`, `GET /cases/{id}/history` |
| Class diagram | Section 7 (ER model) | Schemas `Report`, `Case`, `RiskAssessment`, `CaseHistory`, enums |
| Case state | Section 8.2 | `InvestigationStatus`, `CasePatch` rules |
| Risk assessment state | Section 8.1 | `AnalysisStatus`, retry description |

The diagrams do not show automatic classification, automatic case resolution, mailbox ingestion, Model Provider, Threat Intelligence, or an Administrator API, because these are not implemented.
