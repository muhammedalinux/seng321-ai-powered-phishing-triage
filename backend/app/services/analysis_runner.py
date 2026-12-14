"""Bounded process-local queue for post-acceptance report analysis."""

from concurrent.futures import ThreadPoolExecutor
import logging
from threading import BoundedSemaphore
from time import monotonic

from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.entities import AnalysisStatus, Case, Report, RiskAssessment, utcnow
from app.services.email_analysis import score_email

logger = logging.getLogger(__name__)
MAX_ANALYSIS_WORKERS = 2
MAX_QUEUED_ANALYSES = 30
ANALYSIS_TIMEOUT_SECONDS = 30
_executor = ThreadPoolExecutor(max_workers=MAX_ANALYSIS_WORKERS, thread_name_prefix="email-analysis")
_slots = BoundedSemaphore(MAX_ANALYSIS_WORKERS + MAX_QUEUED_ANALYSES)


def _run_analysis(report_id: str) -> None:
    db = SessionLocal()
    try:
        row = db.execute(
            select(Report, Case, RiskAssessment)
            .join(Case, Case.report_id == Report.id)
            .join(RiskAssessment, RiskAssessment.case_id == Case.id)
            .where(Report.id == report_id)
        ).first()
        if row is None:
            return
        report, case, assessment = row
        if assessment.analysis_status != AnalysisStatus.PENDING:
            return
        try:
            settings = get_settings()
            started = monotonic()
            result = score_email(
                sender_address=report.sender_address,
                subject=report.subject,
                body_text=report.body_text,
                urls=report.urls or [],
                safe_metadata=report.safe_metadata or {},
                medium_threshold=settings.risk_medium_threshold,
                critical_threshold=settings.risk_critical_threshold,
            )
            if monotonic() - started > ANALYSIS_TIMEOUT_SECONDS:
                raise TimeoutError
            assessment.score = result.score
            assessment.risk_category = result.category
            assessment.evidence = result.evidence
            assessment.model_version = result.ruleset_version
            assessment.failure_reason = None
            assessment.analysis_status = AnalysisStatus.COMPLETED
        except TimeoutError:
            assessment.score = None
            assessment.risk_category = None
            assessment.evidence = []
            assessment.model_version = None
            assessment.failure_reason = "Analysis exceeded the 30-second processing limit."
            assessment.analysis_status = AnalysisStatus.FAILED
        except Exception:
            # Keep diagnostics generic; never include untrusted email content in logs or API failures.
            assessment.score = None
            assessment.risk_category = None
            assessment.evidence = []
            assessment.model_version = None
            assessment.failure_reason = "Analysis could not be completed safely."
            assessment.analysis_status = AnalysisStatus.FAILED
            logger.warning("Risk analysis failed for report id %s", report_id)
        assessment.completed_at = utcnow()
        db.commit()
    except Exception:
        db.rollback()
        logger.warning("Risk analysis persistence failed for report id %s", report_id)
    finally:
        db.close()


def _run_and_release(report_id: str) -> None:
    try:
        _run_analysis(report_id)
    finally:
        _slots.release()


def enqueue_analysis(report_id: str) -> bool:
    """Queue work if capacity is available; return False on saturation/shutdown."""
    if not _slots.acquire(blocking=False):
        return False
    try:
        _executor.submit(_run_and_release, report_id)
        return True
    except RuntimeError:
        _slots.release()
        return False
