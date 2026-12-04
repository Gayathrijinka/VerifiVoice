"""Pydantic schemas for conversation ingestion, validation, and responses."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field, field_validator

from app.core.enums import (
    DetectionMethod,
    ProcessingStatus,
    RiskLevel,
    SeverityLevel,
    SpeakerRole,
    ViolationCategory,
)


class TranscriptTurnInput(BaseModel):
    """Structured turn inside a voice transcript."""

    speaker: str = Field(..., min_length=1, max_length=64)
    text: str = Field(..., max_length=50_000)
    timestamp_offset_sec: Optional[float] = Field(default=None, ge=0.0)


class ConversationIngestRequest(BaseModel):
    """Input payload for submitting a single voice-agent conversation."""

    conversation_id: Optional[str] = Field(default=None, min_length=1, max_length=128)
    agent_id: str = Field(..., min_length=1, max_length=128)
    agent_name: Optional[str] = Field(default=None, max_length=128)
    channel: str = Field(default="voice", min_length=1, max_length=32)
    timestamp: datetime
    transcript: Union[str, List[TranscriptTurnInput]]
    policy_profile: str = Field(default="default", min_length=1, max_length=64)
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("conversation_id")
    @classmethod
    def validate_conversation_id(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("conversation_id cannot be blank whitespace")
        return cleaned

    @field_validator("agent_id")
    @classmethod
    def validate_agent_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("agent_id cannot be blank whitespace")
        return cleaned

    @field_validator("timestamp", mode="before")
    @classmethod
    def validate_timestamp(cls, value: Any) -> datetime:
        if isinstance(value, datetime):
            dt = value
        elif isinstance(value, str):
            raw = value.strip()
            if not raw:
                raise ValueError("timestamp cannot be empty")
            if raw.endswith("Z"):
                raw = raw[:-1] + "+00:00"
            try:
                dt = datetime.fromisoformat(raw)
            except ValueError as exc:
                raise ValueError(f"Malformed ISO-8601 timestamp: {value!r}") from exc
        else:
            raise ValueError("timestamp must be an ISO-8601 string or datetime")

        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)


class BatchIngestRequest(BaseModel):
    """Batch JSON submission containing raw conversation objects."""

    conversations: List[Dict[str, Any]] = Field(..., min_length=1)
    async_mode: bool = Field(default=False)


class NormalizedTurnSchema(BaseModel):
    """Normalized turn emitted by preprocessing."""

    turn_index: int
    speaker: SpeakerRole
    raw_speaker: Optional[str] = None
    text: str
    timestamp_offset_sec: Optional[float] = None


class ViolationResponse(BaseModel):
    """Serialized violation finding."""

    id: Optional[int] = None
    rule_id: str
    policy_name: str
    category: ViolationCategory
    severity: SeverityLevel
    evidence_text: str
    explanation: str
    detection_method: DetectionMethod
    confidence_score: Optional[float] = None
    calibration_note: Optional[str] = None
    turn_index: Optional[int] = None
    speaker: Optional[str] = None


class InvariantCheckResponse(BaseModel):
    """Outcome of a single invariant verification rule."""

    invariant_id: str
    name: str
    passed: bool
    details: str


class AuditResponse(BaseModel):
    """Full audit record returned for a conversation."""

    conversation_id: str
    agent_id: str
    agent_name: Optional[str] = None
    channel: str
    call_timestamp: datetime
    processing_status: ProcessingStatus
    risk_level: Optional[RiskLevel] = None
    risk_score: float = 0.0
    detected_language: str = "unknown"
    turn_count: int = 0
    violation_count: int = 0
    critical_violation_count: int = 0
    is_duplicate: bool = False
    error_message: Optional[str] = None
    latency_ms: Optional[float] = None
    audited_at: Optional[datetime] = None
    violations: List[ViolationResponse] = Field(default_factory=list)
    invariant_checks: List[InvariantCheckResponse] = Field(default_factory=list)


class ConversationDetailResponse(AuditResponse):
    """Extended audit response including transcript and turns."""

    raw_transcript: str
    normalized_transcript: str
    turns: List[NormalizedTurnSchema] = Field(default_factory=list)
    score_breakdown: Dict[str, Any] = Field(default_factory=dict)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class BatchJobResponse(BaseModel):
    """Status summary for a batch ingestion job."""

    job_id: str
    status: ProcessingStatus
    total_records: int
    processed_records: int
    completed_count: int
    rejected_count: int
    duplicate_count: int
    failed_count: int
    created_at: datetime
    completed_at: Optional[datetime] = None
    results: List[AuditResponse] = Field(default_factory=list)
