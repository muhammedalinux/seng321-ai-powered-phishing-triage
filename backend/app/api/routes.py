"""Public MVP API endpoints implemented for issue #48."""

import json
import logging
from pathlib import PurePath
from typing import Any
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from pydantic import ValidationError
from sqlalchemy import func, select, update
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
    CaseHistoryRead,
    CasePatch,
    CaseRead,
    CaseSummary,
    LoginRequest,
    LoginResponse,
    NoteCreate,
    ReportCreate,
    ReportList,
    ReportRead,
    RiskAssessmentRead,
)
from app.services.analysis_runner import enqueue_analysis
from app.services.email_analysis import EmailParseError, extract_urls, parse_eml

logger = logging.getLogger(__name__)
api_router = APIRouter()
MAX_EML_BYTES = 5 * 1024 * 1024
MAX_JSON_BYTES = 2 * 1024 * 1024


@api_router.post("/auth/login", response_model=LoginResponse, tags=["Auth"])
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(func.lower(User.email) == str(payload.email).lower()))
    if user is None or not user.active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    token, expires_in = create_access_token(user.id, user.role.value)
    return LoginResponse(access_token=token, expires_in=expires_in, role=user.role)


def _parse_eml(raw: bytes) -> tuple[ReportCreate, dict[str, Any]]:
    parsed = parse_eml(raw)
    payload = ReportCreate(
        sender_address=parsed.sender_address,
        subject=parsed.subject,
        body_text=parsed.body_text,
        urls=parsed.urls,
    )
    return payload, parsed.safe_metadata


async def _report_payload(request: Request) -> tuple[ReportCreate, dict[str, Any]]:
    content_type = request.headers.get("content-type", "").lower()
    try:
        if content_type.startswith("application/json"):
            body = bytearray()
            async for chunk in request.stream():
                if len(body) + len(chunk) > MAX_JSON_BYTES:
                    raise HTTPException(status_code=413, detail="JSON report exceeds the 2 MB size limit.")
                body.extend(chunk)
            raw = json.loads(body.decode("utf-8"))
            payload = ReportCreate.model_validate(raw)
            body_urls = extract_urls(payload.body_text)
            urls = list(dict.fromkeys([*body_urls, *payload.urls]))[:100]
            url_sources = {url: "json.body_text" for url in body_urls}
            for url in payload.urls:
                url_sources.setdefault(url, "json.urls")
            metadata = {
                "source": "json",
                "sender_provenance": "json.sender_address",
                "subject_provenance": "json.subject",
                "body_provenance": "json.body_text",
                "url_provenance": [url_sources[url] for url in urls],
                "reply_to_addresses": [str(address) for address in payload.reply_to_addresses],
                "headers": payload.safe_headers,
                "attachments": [
                    {
                        **item.model_dump(exclude_none=True),
                        "source": "json.attachment_metadata",
                    }
                    for item in payload.attachment_metadata
                ],
                "reply_to_provenance": "json.reply_to_addresses",
            }
            return payload.model_copy(update={"urls": urls}), metadata
        if content_type.startswith("multipart/form-data"):
            content_length = request.headers.get("content-length")
            if content_length and content_length.isdigit() and int(content_length) > MAX_EML_BYTES + 256 * 1024:
                raise HTTPException(status_code=413, detail="Uploaded request exceeds the bounded .eml size limit.")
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
    except (json.JSONDecodeError, UnicodeDecodeError, ValueError, EmailParseError) as exc:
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
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.EMPLOYEE)),
):
    payload, safe_metadata = await _report_payload(request)
    report = Report(
        source_channel="Manual",
        submitter_id=user.id,
        submitter_attribution_status="Verified",
        sender_address=str(payload.sender_address),
        subject=payload.subject,
        body_text=payload.body_text,
        urls=payload.urls,
        safe_metadata=safe_metadata,
    )
    case = Case(report=report, investigation_status=InvestigationStatus.NEW)
    assessment = RiskAssessment(case=case, analysis_status=AnalysisStatus.PENDING, evidence=[])
    case.history.append(CaseHistory(actor_id=user.id, action_type="ReportCreated", new_value="New"))
    db.add_all([report, case, assessment])
    try:
        db.commit()
        db.refresh(report)
        db.refresh(case)
        background_tasks.add_task(_queue_report_analysis, report.id)
        return report
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Report transaction failed")
        raise HTTPException(status_code=500, detail="Report could not be saved.") from exc


def _queue_report_analysis(report_id: str) -> None:
    if enqueue_analysis(report_id):
        return
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        assessment = db.scalar(
            select(RiskAssessment)
            .join(Case, Case.id == RiskAssessment.case_id)
            .where(Case.report_id == report_id, RiskAssessment.analysis_status == AnalysisStatus.PENDING)
        )
        if assessment is not None:
            assessment.analysis_status = AnalysisStatus.FAILED
            assessment.failure_reason = "Analysis queue is temporarily full; retry is available."
            assessment.completed_at = datetime.now(timezone.utc)
            db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.warning("Could not mark saturated analysis request as failed for report id %s", report_id)
    finally:
        db.close()


@api_router.post(
    "/reports/{id}/analysis",
    response_model=RiskAssessmentRead,
    status_code=202,
    tags=["Reports"],
)
def retry_report_analysis(
    id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(Role.ANALYST)),
):
    report = db.scalar(select(Report).options(joinedload(Report.case)).where(Report.id == id))
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found.")
    assessment = report.case.risk_assessment
    if assessment is None:
        raise HTTPException(status_code=409, detail="Risk assessment is unavailable.")
    result = db.execute(
        update(RiskAssessment)
        .where(
            RiskAssessment.id == assessment.id,
            RiskAssessment.analysis_status == AnalysisStatus.FAILED,
        )
        .values(
            analysis_status=AnalysisStatus.PENDING,
            risk_category=None,
            score=None,
            evidence=[],
            model_version=None,
            failure_reason=None,
            completed_at=None,
        )
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="Only failed analyses can be retried.")
    db.commit()
    db.refresh(assessment)
    background_tasks.add_task(_queue_report_analysis, report.id)
    return assessment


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


@api_router.patch("/cases/{id}", response_model=CaseRead, tags=["Cases"])
def update_case(
    id: str,
    payload: CasePatch,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.ANALYST)),
):
    case = db.scalar(
        select(Case).options(joinedload(Case.report), joinedload(Case.risk_assessment)).where(Case.id == id)
    )
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")

    changes = payload.model_fields_set
    if "investigation_status" in changes:
        target = payload.investigation_status
        current = case.investigation_status
        allowed = (current == InvestigationStatus.NEW and target == InvestigationStatus.UNDER_REVIEW) or (
            current == InvestigationStatus.UNDER_REVIEW and target == InvestigationStatus.RESOLVED
        ) or target == current
        if not allowed:
            raise HTTPException(status_code=409, detail="Invalid case lifecycle transition.")
    resulting_status = payload.investigation_status if "investigation_status" in changes else case.investigation_status
    resulting_classification = (
        payload.final_classification if "final_classification" in changes else case.final_classification
    )
    if resulting_status == InvestigationStatus.RESOLVED and resulting_classification is None:
        raise HTTPException(status_code=400, detail="Final classification is required to resolve a case.")

    if "assignee_id" in changes and payload.assignee_id is not None:
        assignee = db.get(User, str(payload.assignee_id))
        if assignee is None or not assignee.active or assignee.role != Role.ANALYST:
            raise HTTPException(status_code=400, detail="assignee_id must identify an active analyst.")

    if case.investigation_status == InvestigationStatus.RESOLVED:
        status_changed = "investigation_status" in changes and payload.investigation_status != case.investigation_status
        classification_changed = "final_classification" in changes and payload.final_classification != case.final_classification
        assignee_changed = "assignee_id" in changes and (
            str(payload.assignee_id) if payload.assignee_id else None
        ) != case.assignee_id
        if status_changed or classification_changed or assignee_changed:
            raise HTTPException(status_code=409, detail="Resolved cases cannot be changed.")

    history = []
    if "investigation_status" in changes and payload.investigation_status != case.investigation_status:
        history.append(
            CaseHistory(
                case_id=case.id,
                actor_id=user.id,
                action_type="StatusChanged",
                old_value=case.investigation_status.value,
                new_value=payload.investigation_status.value,
            )
        )
        case.investigation_status = payload.investigation_status
    if "final_classification" in changes and payload.final_classification != case.final_classification:
        history.append(
            CaseHistory(
                case_id=case.id,
                actor_id=user.id,
                action_type="ClassificationSet",
                old_value=case.final_classification.value if case.final_classification else None,
                new_value=payload.final_classification.value if payload.final_classification else None,
            )
        )
        case.final_classification = payload.final_classification
    if "assignee_id" in changes:
        old_assignee = case.assignee_id
        new_assignee = str(payload.assignee_id) if payload.assignee_id else None
        if old_assignee != new_assignee:
            history.append(
                CaseHistory(
                    case_id=case.id,
                    actor_id=user.id,
                    action_type="AssigneeChanged",
                    old_value=old_assignee,
                    new_value=new_assignee,
                )
            )
            case.assignee_id = new_assignee
    db.add_all(history)
    db.commit()
    db.refresh(case)
    return case


@api_router.post("/cases/{id}/notes", response_model=CaseHistoryRead, status_code=201, tags=["Notes"])
def add_case_note(
    id: str,
    payload: NoteCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.ANALYST)),
):
    case = db.get(Case, id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    entry = CaseHistory(case_id=case.id, actor_id=user.id, action_type="NoteAdded", note_text=payload.note_text)
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


@api_router.get("/cases/{id}/history", response_model=list[CaseHistoryRead], tags=["Notes"])
def list_case_history(
    id: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(Role.ANALYST)),
):
    if db.get(Case, id) is None:
        raise HTTPException(status_code=404, detail="Case not found.")
    return db.scalars(select(CaseHistory).where(CaseHistory.case_id == id).order_by(CaseHistory.timestamp, CaseHistory.id)).all()
