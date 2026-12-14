"""Public MVP API endpoints implemented for issue #48."""

from email import policy
from email.parser import BytesParser
from email.utils import getaddresses
import json
import logging
from pathlib import PurePath

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from app.api.dependencies import get_current_user, require_roles
from app.core.security import create_access_token, verify_password
from app.db.session import get_db
from app.models.entities import (
    AnalysisStatus,
    Case,
    CaseHistory,
    InvestigationStatus,
    Report,
    RiskAssessment,
    Role,
    User,
)
from app.schemas import (
    CaseList,
    CaseRead,
    CaseSummary,
    LoginRequest,
    LoginResponse,
    ReportCreate,
    ReportList,
    ReportRead,
)

logger = logging.getLogger(__name__)
api_router = APIRouter()
MAX_EML_BYTES = 5 * 1024 * 1024


@api_router.post("/auth/login", response_model=LoginResponse, tags=["Auth"])
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(func.lower(User.email) == str(payload.email).lower()))
    if user is None or not user.active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    token, expires_in = create_access_token(user.id, user.role.value)
    return LoginResponse(access_token=token, expires_in=expires_in, role=user.role)


def _parse_eml(raw: bytes) -> ReportCreate:
    try:
        message = BytesParser(policy=policy.default).parsebytes(raw)
        sender = message.get("From")
        subject = str(message.get("Subject", ""))
        addresses = getaddresses([str(sender or "")])
        sender_address = next((address for _, address in addresses if address), "")
        text_parts = []
        if not message.is_multipart():
            if message.get_content_type() == "text/plain" and not message.get_content_disposition() == "attachment":
                text_parts.append(message.get_content())
        else:
            for part in message.walk():
                if part.is_multipart() or part.get_content_disposition() == "attachment":
                    continue
                if part.get_content_type() == "text/plain":
                    try:
                        text_parts.append(part.get_content())
                    except (LookupError, UnicodeError, ValueError):
                        continue
        return ReportCreate(
            sender_address=sender_address,
            subject=subject,
            body_text="\n".join(str(part) for part in text_parts).strip() or None,
            urls=[],
        )
    except ValidationError:
        raise
    except Exception as exc:
        raise ValueError("The .eml message could not be parsed.") from exc


async def _report_payload(request: Request) -> ReportCreate:
    content_type = request.headers.get("content-type", "").lower()
    try:
        if content_type.startswith("application/json"):
            raw = await request.json()
            return ReportCreate.model_validate(raw)
        if content_type.startswith("multipart/form-data"):
            form = await request.form()
            upload = form.get("eml_file")
            if upload is None or not hasattr(upload, "read"):
                raise HTTPException(status_code=400, detail="eml_file is required.")
            if PurePath(getattr(upload, "filename", "")).suffix.lower() != ".eml":
                raise HTTPException(status_code=415, detail="Only .eml files are supported.")
            raw_bytes = await upload.read(MAX_EML_BYTES + 1)
            if len(raw_bytes) > MAX_EML_BYTES:
                raise HTTPException(status_code=413, detail="Uploaded file exceeds the 5 MB size limit.")
            return _parse_eml(raw_bytes)
        raise HTTPException(status_code=415, detail="Use application/json or multipart/form-data.")
    except HTTPException:
        raise
    except ValidationError as exc:
        details = "; ".join(error["msg"] for error in exc.errors())
        raise HTTPException(status_code=400, detail=details or "Invalid report data.") from exc
    except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc) or "Invalid report data.") from exc


@api_router.post(
    "/reports",
    response_model=ReportRead,
    status_code=201,
    tags=["Reports"],
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {"schema": {"$ref": "#/components/schemas/ReportCreate"}},
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["eml_file"],
                        "properties": {"eml_file": {"type": "string", "format": "binary"}},
                    }
                },
            },
        }
    },
)
async def create_report(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.EMPLOYEE)),
):
    payload = await _report_payload(request)
    report = Report(
        source_channel="Manual",
        submitter_id=user.id,
        submitter_attribution_status="Verified",
        sender_address=str(payload.sender_address),
        subject=payload.subject,
        body_text=payload.body_text,
        urls=payload.urls,
    )
    case = Case(report=report, investigation_status=InvestigationStatus.NEW)
    assessment = RiskAssessment(case=case, analysis_status=AnalysisStatus.PENDING, evidence=[])
    case.history.append(CaseHistory(actor_id=user.id, action_type="ReportCreated", new_value="New"))
    db.add_all([report, case, assessment])
    try:
        db.commit()
        db.refresh(report)
        db.refresh(case)
        return report
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Report transaction failed")
        raise HTTPException(status_code=500, detail="Report could not be saved.") from exc


def _report_accessible(report: Report, user: User) -> bool:
    return user.role == Role.ANALYST or (
        user.role == Role.EMPLOYEE
        and report.submitter_attribution_status == "Verified"
        and report.submitter_id == user.id
    )


@api_router.get("/reports", response_model=ReportList, tags=["Reports"])
def list_reports(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.EMPLOYEE, Role.ANALYST)),
):
    query = select(Report).options(joinedload(Report.case)).order_by(Report.created_at.desc(), Report.id)
    count_query = select(func.count(Report.id))
    if user.role == Role.EMPLOYEE:
        ownership = (Report.submitter_id == user.id) & (Report.submitter_attribution_status == "Verified")
        query = query.where(ownership)
        count_query = count_query.where(ownership)
    total = db.scalar(count_query) or 0
    rows = db.scalars(query.offset((page - 1) * page_size).limit(page_size)).unique().all()
    return ReportList(items=rows, page=page, page_size=page_size, total=total)


@api_router.get("/reports/{id}", response_model=ReportRead, tags=["Reports"])
def get_report(
    id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.EMPLOYEE, Role.ANALYST)),
):
    report = db.scalar(select(Report).options(joinedload(Report.case)).where(Report.id == id))
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found.")
    if not _report_accessible(report, user):
        raise HTTPException(status_code=403, detail="Forbidden.")
    return report


@api_router.get("/cases", response_model=CaseList, tags=["Cases"])
def list_cases(
    investigation_status: str | None = None,
    analysis_status: str | None = None,
    risk_category: str | None = None,
    sort: str = "priority",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(Role.ANALYST)),
):
    query = select(Case).options(
        joinedload(Case.report), joinedload(Case.risk_assessment)
    )
    if analysis_status is not None or risk_category is not None:
        query = query.join(Case.risk_assessment)
    if investigation_status is not None:
        try:
            query = query.where(Case.investigation_status == InvestigationStatus(investigation_status))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid investigation_status.") from exc
    if analysis_status is not None:
        try:
            query = query.where(RiskAssessment.analysis_status == AnalysisStatus(analysis_status))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid analysis_status.") from exc
    if risk_category is not None:
        if risk_category not in {"Low", "Medium", "Critical"}:
            raise HTTPException(status_code=400, detail="Invalid risk_category.")
        query = query.where(RiskAssessment.risk_category == risk_category)
    if sort not in {"priority", "newest"}:
        raise HTTPException(status_code=400, detail="Invalid sort value.")
    rows = db.scalars(query).unique().all()
    if sort == "newest":
        rows.sort(key=lambda case: (case.created_at, case.id), reverse=True)
    else:
        rank = {"Critical": 0, "Medium": 1, "Low": 2}
        rows.sort(
            key=lambda case: (
                rank.get(case.risk_assessment.risk_category, 3),
                -case.created_at.timestamp(),
                case.id,
            )
        )
    total = len(rows)
    page_rows = rows[(page - 1) * page_size : page * page_size]
    items = [
        CaseSummary(
            id=case.id,
            report_id=case.report_id,
            subject=case.report.subject,
            investigation_status=case.investigation_status,
            analysis_status=case.risk_assessment.analysis_status,
            risk_category=case.risk_assessment.risk_category,
            score=case.risk_assessment.score,
            assignee_id=case.assignee_id,
            created_at=case.created_at,
            updated_at=case.updated_at,
        )
        for case in page_rows
    ]
    return CaseList(items=items, page=page, page_size=page_size, total=total)


@api_router.get("/cases/{id}", response_model=CaseRead, tags=["Cases"])
def get_case(
    id: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(Role.ANALYST)),
):
    case = db.scalar(
        select(Case)
        .options(joinedload(Case.report), joinedload(Case.risk_assessment))
        .where(Case.id == id)
    )
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    return case
