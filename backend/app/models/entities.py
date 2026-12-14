"""Persistence models for authentication and report-to-case records."""

from datetime import datetime, timezone
from enum import Enum
from uuid import uuid4

from sqlalchemy import DateTime, Enum as SqlEnum, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Role(str, Enum):
    EMPLOYEE = "Employee"
    ANALYST = "Analyst"
    ADMINISTRATOR = "Administrator"


class InvestigationStatus(str, Enum):
    NEW = "New"
    UNDER_REVIEW = "Under Review"
    RESOLVED = "Resolved"


class AnalysisStatus(str, Enum):
    PENDING = "Pending"
    COMPLETED = "Completed"
    FAILED = "Failed"


class FinalClassification(str, Enum):
    PHISHING = "Phishing"
    LEGITIMATE = "Legitimate"
    INCONCLUSIVE = "Inconclusive"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def uuid_string() -> str:
    return str(uuid4())


class User(Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("email", name="uq_users_email"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_string)
    email: Mapped[str] = mapped_column(String(320), index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    role: Mapped[Role] = mapped_column(
        SqlEnum(Role, native_enum=False, values_callable=lambda values: [item.value for item in values]),
        nullable=False,
    )
    active: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_string)
    source_channel: Mapped[str] = mapped_column(String(16), default="Manual", nullable=False)
    submitter_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=True, index=True)
    submitter_attribution_status: Mapped[str] = mapped_column(String(16), default="Verified", nullable=False)
    sender_address: Mapped[str] = mapped_column(String(320), nullable=False)
    subject: Mapped[str] = mapped_column(String(998), nullable=False)
    body_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    urls: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    safe_metadata: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    case: Mapped["Case"] = relationship(back_populates="report", uselist=False, cascade="all, delete-orphan")


class Case(Base):
    __tablename__ = "cases"
    __table_args__ = (UniqueConstraint("report_id", name="uq_cases_report_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_string)
    report_id: Mapped[str] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), nullable=False)
    investigation_status: Mapped[InvestigationStatus] = mapped_column(
        SqlEnum(
            InvestigationStatus,
            native_enum=False,
            values_callable=lambda values: [item.value for item in values],
        ),
        default=InvestigationStatus.NEW,
        nullable=False,
    )
    final_classification: Mapped[FinalClassification | None] = mapped_column(
        SqlEnum(
            FinalClassification,
            native_enum=False,
            values_callable=lambda values: [item.value for item in values],
        ),
        nullable=True,
    )
    assignee_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    report: Mapped[Report] = relationship(back_populates="case")
    risk_assessment: Mapped["RiskAssessment"] = relationship(
        back_populates="case", uselist=False, cascade="all, delete-orphan"
    )
    history: Mapped[list["CaseHistory"]] = relationship(back_populates="case", cascade="all, delete-orphan")


class RiskAssessment(Base):
    __tablename__ = "risk_assessments"
    __table_args__ = (UniqueConstraint("case_id", name="uq_risk_assessments_case_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_string)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), nullable=False)
    analysis_status: Mapped[AnalysisStatus] = mapped_column(
        SqlEnum(
            AnalysisStatus,
            native_enum=False,
            values_callable=lambda values: [item.value for item in values],
        ),
        default=AnalysisStatus.PENDING,
        nullable=False,
    )
    risk_category: Mapped[str | None] = mapped_column(String(16), nullable=True)
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    evidence: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    model_version: Mapped[str | None] = mapped_column(String(128), nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    case: Mapped[Case] = relationship(back_populates="risk_assessment")


class CaseHistory(Base):
    __tablename__ = "case_history"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_string)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action_type: Mapped[str] = mapped_column(String(32), nullable=False)
    note_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    old_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    case: Mapped[Case] = relationship(back_populates="history")
