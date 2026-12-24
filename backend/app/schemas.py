"""Validated API input and output models."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.models.entities import AnalysisStatus, FinalClassification, InvestigationStatus, Role


class ErrorResponse(BaseModel):
    code: int
    message: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "Bearer"
    expires_in: int
    role: Role


class AttachmentMetadataInput(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str | None = Field(default=None, max_length=128)
    disposition: str | None = Field(default=None, max_length=32)
    size_bytes: int | None = Field(default=None, ge=0, le=5 * 1024 * 1024)

    @field_validator("filename")
    @classmethod
    def filename_is_a_basename(cls, value: str) -> str:
        name = value.replace("\\", "/").rsplit("/", 1)[-1]
        if not name.strip():
            raise ValueError("filename must include a basename")
        return name


class ReportCreate(BaseModel):
    sender_address: EmailStr
    subject: str = Field(min_length=1, max_length=998)
    body_text: str | None = Field(default=None, max_length=1_000_000)
    urls: list[str] = Field(default_factory=list, max_length=100)
    reply_to_addresses: list[EmailStr] = Field(default_factory=list, max_length=10)
    safe_headers: dict[str, str] = Field(default_factory=dict)
    attachment_metadata: list[AttachmentMetadataInput] = Field(default_factory=list, max_length=50)

    @field_validator("urls")
    @classmethod
    def urls_are_bounded(cls, values: list[str]) -> list[str]:
        if any(len(value) > 2048 for value in values):
            raise ValueError("each URL must be at most 2048 characters")
        return values

    @field_validator("safe_headers")
    @classmethod
    def headers_are_allowlisted(cls, values: dict[str, str]) -> dict[str, str]:
        allowed = {"date", "message-id", "return-path", "authentication-results", "received-spf"}
        normalized: dict[str, str] = {}
        for name, value in values.items():
            key = name.strip().lower()
            if key not in allowed or len(value) > 512:
                raise ValueError("safe_headers contains an unsupported header or an oversized value")
            normalized[key] = "".join(ch for ch in value if ch.isprintable() or ch in "\t ")
        return normalized

    @field_validator("subject")
    @classmethod
    def subject_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("subject must not be blank")
        return value.strip()


class ReceivedContent(BaseModel):
    sender_address: EmailStr
    subject: str
    body_text: str | None = None
    urls: list[str] = Field(default_factory=list)


class ReportRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    source_channel: str
    submitter_id: UUID | None
    submitter_attribution_status: str
    received_content: ReceivedContent
    safe_metadata: dict
    case_id: UUID
    investigation_status: InvestigationStatus
    created_at: datetime

    @model_validator(mode="before")
    @classmethod
    def project_report_relationships(cls, value):
        if hasattr(value, "case"):
            case = value.case
            if case is None:
                raise ValueError("report is missing its linked case")
            return {
                "id": value.id,
                "source_channel": value.source_channel,
                "submitter_id": value.submitter_id,
                "submitter_attribution_status": value.submitter_attribution_status,
                "received_content": {
                    "sender_address": value.sender_address,
                    "subject": value.subject,
                    "body_text": value.body_text,
                    "urls": value.urls or [],
                },
                "safe_metadata": value.safe_metadata or {},
                "case_id": case.id,
                "investigation_status": case.investigation_status,
                "created_at": value.created_at,
            }
        return value


class ReportList(BaseModel):
    items: list[ReportRead]
    page: int
    page_size: int
    total: int


class RiskAssessmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    analysis_status: AnalysisStatus
    risk_category: str | None
    score: int | None
    evidence: list[str]
    model_version: str | None
    failure_reason: str | None
    completed_at: datetime | None


class CaseRead(BaseModel):
    id: UUID
    report_id: UUID
    report: ReportRead
    investigation_status: InvestigationStatus
    final_classification: FinalClassification | None
    risk_assessment: RiskAssessmentRead
    assignee_id: UUID | None
    created_at: datetime
    updated_at: datetime


class CaseSummary(BaseModel):
    id: UUID
    report_id: UUID
    subject: str
    investigation_status: InvestigationStatus
    analysis_status: AnalysisStatus
    risk_category: str | None
    score: int | None
    assignee_id: UUID | None
    created_at: datetime
    updated_at: datetime


class CaseList(BaseModel):
    items: list[CaseSummary]
    page: int
    page_size: int
    total: int


class CasePatch(BaseModel):
    model_config = ConfigDict(json_schema_extra={"minProperties": 1})

    investigation_status: InvestigationStatus = None
    final_classification: FinalClassification = None
    assignee_id: UUID = None

    @model_validator(mode="after")
    def require_update(self):
        if not self.model_fields_set.intersection({"investigation_status", "final_classification", "assignee_id"}):
            raise ValueError("At least one case field must be provided.")
        if any(getattr(self, name) is None for name in self.model_fields_set):
            raise ValueError("Case update fields cannot be null.")
        return self


class NoteCreate(BaseModel):
    note_text: str = Field(min_length=1, max_length=10_000)

    @field_validator("note_text")
    @classmethod
    def note_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("note_text must not be blank")
        return value.strip()


class CaseHistoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    case_id: UUID
    actor_id: UUID | None
    action_type: str
    note_text: str | None
    old_value: str | None
    new_value: str | None
    timestamp: datetime
