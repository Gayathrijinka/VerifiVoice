"""Versioned REST API routes for VerifiVoice."""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.dependencies import get_audit_service
from app.core.config import get_settings
from app.core.enums import ProcessingStatus
from app.database.session import SessionLocal, get_db, session_scope
from app.models.entities import BatchJobRecord, PolicyRuleState
from app.schemas.analytics import (
    DashboardSummaryResponse,
    PaginatedAuditsResponse,
    PaginatedViolationsResponse,
    PolicyResponse,
    PolicyUpdateRequest,
)
from app.schemas.conversation import (
    AuditResponse,
    BatchIngestRequest,
    BatchJobResponse,
    ConversationDetailResponse,
    ConversationIngestRequest,
)
from app.services.audit_service import AuditService
from app.services.policy_service import list_policies, sync_default_policies, update_policy
from app.services.reporting_service import (
    export_audits_csv,
    get_dashboard_summary,
    query_audits,
    query_violations,
)

router = APIRouter(prefix="/api/v1", tags=["VerifiVoice API"])


def _run_background_batch(
    raw_items: List[Dict[str, Any]],
    job_id: str,
    audit_service: AuditService,
    session_factory=SessionLocal,
) -> None:
    """Execute batch ingestion inside an isolated background DB session."""
    with session_scope(session_factory) as db:
        audit_service.process_raw_batch(db=db, raw_items=raw_items, job_id=job_id)


@router.get("/health")
def health_check(db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Liveness and database connectivity check."""
    settings = get_settings()
    db.execute(text("SELECT 1"))
    sync_default_policies(db)
    policy_count = len(db.scalars(select(PolicyRuleState.rule_id)).all())
    return {
        "status": "healthy",
        "service": settings.app_name,
        "version": settings.app_version,
        "database_dialect": db.bind.dialect.name if db.bind else "unknown",
        "active_policies": policy_count,
    }


@router.post("/conversations", response_model=AuditResponse, status_code=status.HTTP_201_CREATED)
def ingest_conversation(
    payload: ConversationIngestRequest,
    db: Session = Depends(get_db),
    audit_service: AuditService = Depends(get_audit_service),
) -> AuditResponse:
    """Ingest, validate, audit, and invariant-verify a single conversation."""
    sync_default_policies(db)
    return audit_service.process_single(db=db, payload=payload)


@router.post("/conversations/batch", response_model=BatchJobResponse)
def ingest_batch(
    payload: BatchIngestRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    audit_service: AuditService = Depends(get_audit_service),
) -> BatchJobResponse:
    """Ingest a batch of JSON conversations synchronously or asynchronously."""
    settings = get_settings()
    if len(payload.conversations) > settings.max_batch_records:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Batch exceeds maximum allowed size of {settings.max_batch_records} records.",
        )

    if payload.async_mode:
        job_id = f"batch-{uuid.uuid4().hex[:10]}"
        now = datetime.now(timezone.utc)
        job = BatchJobRecord(
            job_id=job_id,
            status=ProcessingStatus.PENDING.value,
            total_records=len(payload.conversations),
            processed_records=0,
            completed_count=0,
            rejected_count=0,
            duplicate_count=0,
            failed_count=0,
            created_at=now,
        )
        db.add(job)
        db.commit()
        session_factory = lambda: Session(bind=db.get_bind(), autoflush=False, autocommit=False, expire_on_commit=False)
        background_tasks.add_task(
            _run_background_batch,
            payload.conversations,
            job_id,
            audit_service,
            session_factory,
        )
        return BatchJobResponse(
            job_id=job_id,
            status=ProcessingStatus.PENDING,
            total_records=len(payload.conversations),
            processed_records=0,
            completed_count=0,
            rejected_count=0,
            duplicate_count=0,
            failed_count=0,
            created_at=now,
            completed_at=None,
            results=[],
        )

    return audit_service.process_raw_batch(db=db, raw_items=payload.conversations)


@router.post("/conversations/upload-csv", response_model=BatchJobResponse)
async def upload_csv_batch(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    audit_service: AuditService = Depends(get_audit_service),
) -> BatchJobResponse:
    """Upload a CSV file of conversation transcripts for batch auditing."""
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only .csv files are supported for CSV upload.",
        )

    raw_bytes = await file.read()
    if not raw_bytes.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded CSV file is empty.",
        )

    try:
        rows = audit_service.parse_csv_upload(raw_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if not rows:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV contains header only and zero conversation rows.",
        )

    settings = get_settings()
    if len(rows) > settings.max_batch_records:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"CSV exceeds maximum allowed size of {settings.max_batch_records} records.",
        )

    return audit_service.process_raw_batch(db=db, raw_items=rows)


@router.get("/batches/{job_id}", response_model=BatchJobResponse)
def get_batch_status(job_id: str, db: Session = Depends(get_db)) -> BatchJobResponse:
    """Retrieve processing progress for a batch ingestion job."""
    job = db.get(BatchJobRecord, job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch job not found.")
    return BatchJobResponse(
        job_id=job.job_id,
        status=ProcessingStatus(job.status),
        total_records=job.total_records,
        processed_records=job.processed_records,
        completed_count=job.completed_count,
        rejected_count=job.rejected_count,
        duplicate_count=job.duplicate_count,
        failed_count=job.failed_count,
        created_at=job.created_at,
        completed_at=job.completed_at,
        results=[],
    )


@router.get("/conversations", response_model=PaginatedAuditsResponse)
def list_conversations(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    agent_id: Optional[str] = Query(default=None),
    processing_status: Optional[str] = Query(default=None),
    risk_level: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
    start_date: Optional[datetime] = Query(default=None),
    end_date: Optional[datetime] = Query(default=None),
    search: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> PaginatedAuditsResponse:
    """List paginated conversation audits with multi-dimensional filtering."""
    return query_audits(
        db=db,
        page=page,
        page_size=page_size,
        agent_id=agent_id,
        processing_status=processing_status,
        risk_level=risk_level,
        category=category,
        severity=severity,
        start_date=start_date,
        end_date=end_date,
        search=search,
    )


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailResponse)
def get_conversation_detail(
    conversation_id: str,
    db: Session = Depends(get_db),
    audit_service: AuditService = Depends(get_audit_service),
) -> ConversationDetailResponse:
    """Retrieve complete conversation transcript, turns, violations, and invariant results."""
    detail = audit_service.get_conversation_detail(db=db, conversation_id=conversation_id)
    if detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    return detail


@router.post("/conversations/{conversation_id}/retry", response_model=AuditResponse)
def retry_failed_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    audit_service: AuditService = Depends(get_audit_service),
) -> AuditResponse:
    """Retry a FAILED conversation audit for recovery."""
    res = audit_service.retry_failed_audit(db=db, conversation_id=conversation_id)
    if res is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    return res


@router.get("/violations", response_model=PaginatedViolationsResponse)
def list_violations(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    agent_id: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
    start_date: Optional[datetime] = Query(default=None),
    end_date: Optional[datetime] = Query(default=None),
    db: Session = Depends(get_db),
) -> PaginatedViolationsResponse:
    """List paginated detected violations."""
    return query_violations(
        db=db,
        page=page,
        page_size=page_size,
        agent_id=agent_id,
        category=category,
        severity=severity,
        start_date=start_date,
        end_date=end_date,
    )


@router.get("/analytics/summary", response_model=DashboardSummaryResponse)
def analytics_summary(
    agent_id: Optional[str] = Query(default=None),
    processing_status: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
    start_date: Optional[datetime] = Query(default=None),
    end_date: Optional[datetime] = Query(default=None),
    db: Session = Depends(get_db),
) -> DashboardSummaryResponse:
    """Return aggregated dashboard KPIs, trends, distributions, and agent stats."""
    return get_dashboard_summary(
        db=db,
        agent_id=agent_id,
        processing_status=processing_status,
        category=category,
        severity=severity,
        start_date=start_date,
        end_date=end_date,
    )


@router.get("/reports/audits.csv")
def download_audits_csv(
    agent_id: Optional[str] = Query(default=None),
    processing_status: Optional[str] = Query(default=None),
    risk_level: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> Response:
    """Download filtered audit trail as a CSV report."""
    csv_body = export_audits_csv(
        db=db,
        agent_id=agent_id,
        processing_status=processing_status,
        risk_level=risk_level,
    )
    return Response(
        content=csv_body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=verifivoice_audits.csv"},
    )


@router.get("/policies", response_model=List[PolicyResponse])
def get_policies(db: Session = Depends(get_db)) -> List[PolicyResponse]:
    """List configurable safety and compliance policies."""
    return list_policies(db)


@router.patch("/policies/{rule_id}", response_model=PolicyResponse)
def patch_policy(
    rule_id: str,
    payload: PolicyUpdateRequest,
    db: Session = Depends(get_db),
) -> PolicyResponse:
    """Enable/disable or tune severity of a policy rule."""
    updated = update_policy(db=db, rule_id=rule_id, payload=payload)
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy rule not found.")
    return updated


@router.get("/settings")
def get_runtime_settings(db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Expose non-sensitive runtime settings for the dashboard Settings view."""
    settings = get_settings()
    return {
        "app_name": settings.app_name,
        "app_env": settings.app_env,
        "app_version": settings.app_version,
        "database_dialect": db.bind.dialect.name if db.bind else "unknown",
        "batch_size": settings.batch_size,
        "max_batch_records": settings.max_batch_records,
        "max_transcript_chars": settings.max_transcript_chars,
        "enable_ml_classifier": settings.enable_ml_classifier,
    }
