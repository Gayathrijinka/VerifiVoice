"""SQLAlchemy ORM models for conversations, audits, violations, policies, and batch jobs."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def utc_now() -> datetime:
    """Return current timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class ConversationRecord(Base):
    """Persisted normalized conversation transcript and metadata."""

    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    agent_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    agent_name: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    channel: Mapped[str] = mapped_column(String(32), default="voice", nullable=False)
    call_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    raw_transcript: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_transcript: Mapped[str] = mapped_column(Text, nullable=False)
    turns_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    detected_language: Mapped[str] = mapped_column(String(32), default="unknown", nullable=False)
    content_hash: Mapped[Optional[str]] = mapped_column(String(64), index=True, nullable=True)
    policy_profile: Mapped[str] = mapped_column(String(64), default="default", nullable=False)
    metadata_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    audit: Mapped[Optional["AuditRecord"]] = relationship(
        "AuditRecord", back_populates="conversation", uselist=False, cascade="all, delete-orphan"
    )


class AuditRecord(Base):
    """Audit outcome, risk classification, invariant checks, and status trail."""

    __tablename__ = "audit_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("conversations.conversation_id", ondelete="CASCADE"), unique=True, index=True
    )
    agent_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    processing_status: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    risk_level: Mapped[Optional[str]] = mapped_column(String(32), index=True, nullable=True)
    risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    score_breakdown_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    violation_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    critical_violation_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    invariant_passed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    invariant_checks_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    latency_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    batch_job_id: Mapped[Optional[str]] = mapped_column(String(64), index=True, nullable=True)
    audited_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True, nullable=False)

    conversation: Mapped["ConversationRecord"] = relationship("ConversationRecord", back_populates="audit")
    violations: Mapped[List["ViolationRecord"]] = relationship(
        "ViolationRecord", back_populates="audit", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_audit_agent_status", "agent_id", "processing_status"),
    )


class ViolationRecord(Base):
    """Individual policy or safety violation detected during an audit."""

    __tablename__ = "violations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    audit_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("audit_records.id", ondelete="CASCADE"), index=True, nullable=False
    )
    conversation_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    agent_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    rule_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    policy_name: Mapped[str] = mapped_column(String(128), nullable=False)
    category: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    evidence_text: Mapped[str] = mapped_column(Text, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    detection_method: Mapped[str] = mapped_column(String(32), nullable=False)
    confidence_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    calibration_note: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    turn_index: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    speaker: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    audit: Mapped["AuditRecord"] = relationship("AuditRecord", back_populates="violations")


class BatchJobRecord(Base):
    """Tracking record for batch ingestion runs."""

    __tablename__ = "batch_jobs"

    job_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    total_records: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    processed_records: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rejected_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duplicate_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class PolicyRuleState(Base):
    """Persisted toggle & severity overrides for configurable policy rules."""

    __tablename__ = "policy_rule_states"

    rule_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
