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


class ReportCreate(BaseModel):
    sender_address: EmailStr
    subject: str = Field(min_length=1, max_length=998)
    body_text: str | None = None
    urls: list[str] = Field(default_factory=list, max_length=100)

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


