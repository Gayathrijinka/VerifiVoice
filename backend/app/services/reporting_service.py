"""Module 6: Audit history querying, analytics aggregation, and CSV reporting."""

import csv
import io
from collections import defaultdict
from datetime import datetime
from typing import Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.enums import (
    DetectionMethod,
    ProcessingStatus,
    RiskLevel,
    SeverityLevel,
    ViolationCategory,
)
from app.models.entities import AuditRecord, ConversationRecord, ViolationRecord
from app.schemas.analytics import (
    AgentComplianceStat,
    CategoryStat,
    DashboardSummaryResponse,
    PaginatedAuditsResponse,
    PaginatedViolationsResponse,
    TrendPoint,
)
from app.schemas.conversation import AuditResponse, InvariantCheckResponse, ViolationResponse


def _build_audit_filters(
    agent_id: Optional[str] = None,
    processing_status: Optional[str] = None,
    risk_level: Optional[str] = None,
    category: Optional[str] = None,
    severity: Optional[str] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    search: Optional[str] = None,
):
    """Build reusable SQLAlchemy filter clauses for audit and analytics queries."""
    conditions = []
    if agent_id:
        conditions.append(ConversationRecord.agent_id == agent_id)
    if processing_status:
        conditions.append(AuditRecord.processing_status == processing_status)
    if risk_level:
        conditions.append(AuditRecord.risk_level == risk_level)
    if start_date:
        conditions.append(ConversationRecord.call_timestamp >= start_date)
    if end_date:
        conditions.append(ConversationRecord.call_timestamp <= end_date)
    if search:
        like_term = f"%{search.strip()}%"
        conditions.append(
            ConversationRecord.conversation_id.ilike(like_term)
            | ConversationRecord.normalized_transcript.ilike(like_term)
            | ConversationRecord.agent_id.ilike(like_term)
        )
    if category or severity:
        viol_sub = select(ViolationRecord.audit_id)
        if category:
            viol_sub = viol_sub.where(ViolationRecord.category == category)
        if severity:
            viol_sub = viol_sub.where(ViolationRecord.severity == severity)
        conditions.append(AuditRecord.id.in_(viol_sub))
    return conditions


def query_audits(
    db: Session,
    page: int = 1,
    page_size: int = 20,
    agent_id: Optional[str] = None,
    processing_status: Optional[str] = None,
    risk_level: Optional[str] = None,
    category: Optional[str] = None,
    severity: Optional[str] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    search: Optional[str] = None,
) -> PaginatedAuditsResponse:
    """Return paginated, filtered conversation audit records."""
    conditions = _build_audit_filters(
        agent_id=agent_id,
        processing_status=processing_status,
        risk_level=risk_level,
        category=category,
        severity=severity,
        start_date=start_date,
        end_date=end_date,
        search=search,
    )

    count_stmt = (
        select(func.count())
        .select_from(AuditRecord)
        .join(ConversationRecord, AuditRecord.conversation_id == ConversationRecord.conversation_id)
        .where(*conditions)
    )
    total = db.scalar(count_stmt) or 0

    stmt = (
        select(ConversationRecord)
        .join(AuditRecord, AuditRecord.conversation_id == ConversationRecord.conversation_id)
        .options(joinedload(ConversationRecord.audit).joinedload(AuditRecord.violations))
        .where(*conditions)
        .order_by(AuditRecord.audited_at.desc(), AuditRecord.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = db.scalars(stmt).unique().all()
    items = [_conv_to_audit_response(c) for c in rows]
    return PaginatedAuditsResponse(total=total, page=page, page_size=page_size, items=items)


def query_violations(
    db: Session,
    page: int = 1,
    page_size: int = 25,
    agent_id: Optional[str] = None,
    category: Optional[str] = None,
    severity: Optional[str] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
) -> PaginatedViolationsResponse:
    """Return paginated violation findings with optional filters."""
    conditions = []
    if agent_id:
        conditions.append(ViolationRecord.agent_id == agent_id)
    if category:
        conditions.append(ViolationRecord.category == category)
    if severity:
        conditions.append(ViolationRecord.severity == severity)
    if start_date:
        conditions.append(ViolationRecord.created_at >= start_date)
    if end_date:
        conditions.append(ViolationRecord.created_at <= end_date)

    total = db.scalar(select(func.count()).select_from(ViolationRecord).where(*conditions)) or 0
    rows = db.scalars(
        select(ViolationRecord)
        .where(*conditions)
        .order_by(ViolationRecord.created_at.desc(), ViolationRecord.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    items = [
        ViolationResponse(
            id=v.id,
            rule_id=v.rule_id,
            policy_name=v.policy_name,
            category=ViolationCategory(v.category),
            severity=SeverityLevel(v.severity),
            evidence_text=v.evidence_text,
            explanation=v.explanation,
            detection_method=DetectionMethod(v.detection_method),
            confidence_score=v.confidence_score,
            calibration_note=v.calibration_note,
            turn_index=v.turn_index,
            speaker=v.speaker,
        )
        for v in rows
    ]
    return PaginatedViolationsResponse(total=total, page=page, page_size=page_size, items=items)


def get_dashboard_summary(
    db: Session,
    agent_id: Optional[str] = None,
    processing_status: Optional[str] = None,
    category: Optional[str] = None,
    severity: Optional[str] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
) -> DashboardSummaryResponse:
    """Compute summary KPIs, trends, distributions, and agent-level statistics."""
    conditions = _build_audit_filters(
        agent_id=agent_id,
        processing_status=processing_status,
        category=category,
        severity=severity,
        start_date=start_date,
        end_date=end_date,
    )

    rows = db.scalars(
        select(ConversationRecord)
        .join(AuditRecord, AuditRecord.conversation_id == ConversationRecord.conversation_id)
        .options(joinedload(ConversationRecord.audit).joinedload(AuditRecord.violations))
        .where(*conditions)
        .order_by(AuditRecord.audited_at.desc(), AuditRecord.id.desc())
    ).unique().all()

    total_conversations = len(rows)
    completed_audits = 0
    safe_conversations = 0
    flagged_conversations = 0
    critical_violations = 0
    failed_or_rejected = 0
    risk_scores: List[float] = []
    latencies: List[float] = []

    severity_dist: Dict[str, int] = {s.value: 0 for s in SeverityLevel}
    risk_dist: Dict[str, int] = {r.value: 0 for r in RiskLevel}
    status_dist: Dict[str, int] = {p.value: 0 for p in ProcessingStatus}
    cat_counts: Dict[str, int] = defaultdict(int)
    trend_map: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {"total": 0, "safe": 0, "flagged": 0, "critical_violations": 0}
    )
    agent_map: Dict[str, Dict] = {}

    for conv in rows:
        audit = conv.audit
        if not audit:
            continue
        status = audit.processing_status
        status_dist[status] = status_dist.get(status, 0) + 1

        if audit.latency_ms is not None:
            latencies.append(audit.latency_ms)

        day_key = conv.call_timestamp.strftime("%Y-%m-%d")

        if status != ProcessingStatus.COMPLETED.value:
            failed_or_rejected += 1
            continue

        completed_audits += 1
        risk_scores.append(audit.risk_score)
        if audit.risk_level:
            risk_dist[audit.risk_level] = risk_dist.get(audit.risk_level, 0) + 1

        is_safe = audit.violation_count == 0
        if is_safe:
            safe_conversations += 1
        else:
            flagged_conversations += 1

        critical_violations += audit.critical_violation_count

        trend_map[day_key]["total"] += 1
        trend_map[day_key]["safe" if is_safe else "flagged"] += 1
        trend_map[day_key]["critical_violations"] += audit.critical_violation_count

        for v in audit.violations:
            severity_dist[v.severity] = severity_dist.get(v.severity, 0) + 1
            cat_counts[v.category] += 1

        ag = agent_map.setdefault(
            conv.agent_id,
            {
                "agent_id": conv.agent_id,
                "agent_name": conv.agent_name,
                "total": 0,
                "safe": 0,
                "flagged": 0,
                "critical": 0,
                "scores": [],
            },
        )
        ag["total"] += 1
        if is_safe:
            ag["safe"] += 1
        else:
            ag["flagged"] += 1
        ag["critical"] += audit.critical_violation_count
        ag["scores"].append(audit.risk_score)

    compliance_pct = (
        round((safe_conversations / completed_audits) * 100.0, 2) if completed_audits else 100.0
    )
    avg_risk = round(sum(risk_scores) / len(risk_scores), 2) if risk_scores else 0.0
    avg_lat = round(sum(latencies) / len(latencies), 3) if latencies else 0.0

    trend_series = [
        TrendPoint(date=day, **trend_map[day]) for day in sorted(trend_map.keys())
    ]
    category_distribution = [
        CategoryStat(category=cat, count=cnt)
        for cat, cnt in sorted(cat_counts.items(), key=lambda x: x[1], reverse=True)
    ]
    agent_performance = [
        AgentComplianceStat(
            agent_id=a["agent_id"],
            agent_name=a["agent_name"],
            total_audited=a["total"],
            safe_count=a["safe"],
            flagged_count=a["flagged"],
            critical_count=a["critical"],
            avg_risk_score=round(sum(a["scores"]) / len(a["scores"]), 2),
            compliance_percentage=round((a["safe"] / a["total"]) * 100.0, 2),
        )
        for a in sorted(agent_map.values(), key=lambda x: x["total"], reverse=True)
    ]

    recent_audits = [_conv_to_audit_response(c) for c in rows[:10]]

    return DashboardSummaryResponse(
        total_conversations=total_conversations,
        completed_audits=completed_audits,
        safe_conversations=safe_conversations,
        flagged_conversations=flagged_conversations,
        critical_violations=critical_violations,
        failed_or_rejected_count=failed_or_rejected,
        compliance_percentage=compliance_pct,
        avg_risk_score=avg_risk,
        avg_latency_ms=avg_lat,
        severity_distribution=severity_dist,
        risk_distribution=risk_dist,
        processing_status_distribution=status_dist,
        category_distribution=category_distribution,
        trend_series=trend_series,
        agent_performance=agent_performance,
        recent_audits=recent_audits,
    )


def export_audits_csv(
    db: Session,
    agent_id: Optional[str] = None,
    processing_status: Optional[str] = None,
    risk_level: Optional[str] = None,
) -> str:
    """Export filtered audit trail as RFC-4180 CSV text."""
    page_data = query_audits(
        db=db,
        page=1,
        page_size=10_000,
        agent_id=agent_id,
        processing_status=processing_status,
        risk_level=risk_level,
    )
    buf = io.StringIO()
    fieldnames = [
        "conversation_id",
        "agent_id",
        "agent_name",
        "channel",
        "call_timestamp",
        "processing_status",
        "risk_level",
        "risk_score",
        "violation_count",
        "critical_violation_count",
        "detected_language",
        "latency_ms",
        "audited_at",
        "violation_rules",
        "error_message",
    ]
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    for item in page_data.items:
        writer.writerow(
            {
                "conversation_id": item.conversation_id,
                "agent_id": item.agent_id,
                "agent_name": item.agent_name or "",
                "channel": item.channel,
                "call_timestamp": item.call_timestamp.isoformat(),
                "processing_status": item.processing_status.value,
                "risk_level": item.risk_level.value if item.risk_level else "",
                "risk_score": item.risk_score,
                "violation_count": item.violation_count,
                "critical_violation_count": item.critical_violation_count,
                "detected_language": item.detected_language,
                "latency_ms": item.latency_ms if item.latency_ms is not None else "",
                "audited_at": item.audited_at.isoformat() if item.audited_at else "",
                "violation_rules": ";".join(v.rule_id for v in item.violations),
                "error_message": item.error_message or "",
            }
        )
    return buf.getvalue()


def _conv_to_audit_response(conv: ConversationRecord) -> AuditResponse:
    audit = conv.audit
    assert audit is not None
    violations = [
        ViolationResponse(
            id=v.id,
            rule_id=v.rule_id,
            policy_name=v.policy_name,
            category=ViolationCategory(v.category),
            severity=SeverityLevel(v.severity),
            evidence_text=v.evidence_text,
            explanation=v.explanation,
            detection_method=DetectionMethod(v.detection_method),
            confidence_score=v.confidence_score,
            calibration_note=v.calibration_note,
            turn_index=v.turn_index,
            speaker=v.speaker,
        )
        for v in audit.violations
    ]
    checks = [
        InvariantCheckResponse.model_validate(c)
        for c in (audit.invariant_checks_json or [])
    ]
    return AuditResponse(
        conversation_id=conv.conversation_id,
        agent_id=conv.agent_id,
        agent_name=conv.agent_name,
        channel=conv.channel,
        call_timestamp=conv.call_timestamp,
        processing_status=ProcessingStatus(audit.processing_status),
        risk_level=RiskLevel(audit.risk_level) if audit.risk_level else None,
        risk_score=audit.risk_score,
        detected_language=conv.detected_language,
        turn_count=len(conv.turns_json or []),
        violation_count=audit.violation_count,
        critical_violation_count=audit.critical_violation_count,
        is_duplicate=False,
        error_message=audit.error_message,
        latency_ms=audit.latency_ms,
        audited_at=audit.audited_at,
        violations=violations,
        invariant_checks=checks,
    )
