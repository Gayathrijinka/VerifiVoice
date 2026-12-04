"""Pydantic schemas for dashboard analytics, policies, and paginated reports."""

from datetime import datetime
from typing import Dict, List, Optional

from pydantic import BaseModel, Field

from app.core.enums import SeverityLevel, ViolationCategory
from app.schemas.conversation import AuditResponse, ViolationResponse


class AgentComplianceStat(BaseModel):
    """Per-agent compliance and violation metrics."""

    agent_id: str
    agent_name: Optional[str] = None
    total_audited: int
    safe_count: int
    flagged_count: int
    critical_count: int
    avg_risk_score: float
    compliance_percentage: float


class TrendPoint(BaseModel):
    """Time-bucketed trend entry."""

    date: str
    total: int
    safe: int
    flagged: int
    critical_violations: int


class CategoryStat(BaseModel):
    """Violation count by policy category."""

    category: str
    count: int


class DashboardSummaryResponse(BaseModel):
    """Aggregated monitoring metrics for dashboard overview and analytics."""

    total_conversations: int
    completed_audits: int
    safe_conversations: int
    flagged_conversations: int
    critical_violations: int
    failed_or_rejected_count: int
    compliance_percentage: float
    avg_risk_score: float
    avg_latency_ms: float
    severity_distribution: Dict[str, int]
    risk_distribution: Dict[str, int]
    processing_status_distribution: Dict[str, int]
    category_distribution: List[CategoryStat]
    trend_series: List[TrendPoint]
    agent_performance: List[AgentComplianceStat]
    recent_audits: List[AuditResponse]


class PaginatedAuditsResponse(BaseModel):
    """Paginated conversation audit listing."""

    total: int
    page: int
    page_size: int
    items: List[AuditResponse]


class PaginatedViolationsResponse(BaseModel):
    """Paginated violation listing with conversation metadata."""

    total: int
    page: int
    page_size: int
    items: List[ViolationResponse]


class PolicyResponse(BaseModel):
    """Configured policy rule exposed via API."""

    rule_id: str
    name: str
    category: ViolationCategory
    severity: SeverityLevel
    enabled: bool
    description: str
    updated_at: Optional[datetime] = None


class PolicyUpdateRequest(BaseModel):
    """Partial update payload for toggling or adjusting a policy rule."""

    enabled: Optional[bool] = None
    severity: Optional[SeverityLevel] = None
    description: Optional[str] = Field(default=None, max_length=1000)
