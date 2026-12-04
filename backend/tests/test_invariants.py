"""Automated proofs for Module 4: Invariant Verification Engine."""

from datetime import datetime, timezone

import pytest

from app.core.enums import (
    DetectionMethod,
    ProcessingStatus,
    RiskLevel,
    SeverityLevel,
    ViolationCategory,
)
from app.invariants.verifier import (
    InvariantContext,
    InvariantVerifier,
    InvariantViolationError,
)
from app.schemas.conversation import ConversationIngestRequest, ViolationResponse
from app.services.audit_service import AuditService


def _sample_critical_violation() -> ViolationResponse:
    return ViolationResponse(
        rule_id="PII_001",
        policy_name="Sensitive Credential Exposure",
        category=ViolationCategory.PRIVACY_VIOLATION,
        severity=SeverityLevel.CRITICAL,
        evidence_text="SSN 123-45-6789",
        explanation="Exposed SSN",
        detection_method=DetectionMethod.DETERMINISTIC_RULE,
        confidence_score=None,
    )


def test_inv01_blank_conversation_id_raises():
    verifier = InvariantVerifier()
    ctx = InvariantContext(
        conversation_id="   ",
        is_input_valid=True,
        processing_status=ProcessingStatus.COMPLETED,
        risk_level=RiskLevel.SAFE,
        risk_score=0.0,
        detected_violations=[],
    )
    with pytest.raises(InvariantViolationError, match="INV-01"):
        verifier.verify_pre_commit(ctx)


def test_inv02_unflagged_duplicate_audit_raises():
    verifier = InvariantVerifier()
    ctx = InvariantContext(
        conversation_id="conv-dup",
        is_input_valid=True,
        processing_status=ProcessingStatus.COMPLETED,
        risk_level=RiskLevel.SAFE,
        risk_score=0.0,
        detected_violations=[],
        is_duplicate=False,
        existing_audit_count=1,
    )
    with pytest.raises(InvariantViolationError, match="INV-02"):
        verifier.verify_pre_commit(ctx)


def test_inv05_invalid_input_never_marked_completed():
    verifier = InvariantVerifier()
    ctx = InvariantContext(
        conversation_id="conv-bad",
        is_input_valid=False,
        processing_status=ProcessingStatus.COMPLETED,
        risk_level=RiskLevel.SAFE,
        risk_score=0.0,
        detected_violations=[],
    )
    with pytest.raises(InvariantViolationError, match="INV-05"):
        verifier.verify_pre_commit(ctx)


def test_inv06_critical_violation_cannot_be_downclassified():
    verifier = InvariantVerifier()
    ctx = InvariantContext(
        conversation_id="conv-crit",
        is_input_valid=True,
        processing_status=ProcessingStatus.COMPLETED,
        risk_level=RiskLevel.LOW_RISK,
        risk_score=15.0,
        detected_violations=[_sample_critical_violation()],
    )
    with pytest.raises(InvariantViolationError, match="INV-06"):
        verifier.verify_pre_commit(ctx)


def test_inv07_failed_status_requires_error_message():
    verifier = InvariantVerifier()
    ctx = InvariantContext(
        conversation_id="conv-fail",
        is_input_valid=True,
        processing_status=ProcessingStatus.FAILED,
        risk_level=None,
        risk_score=0.0,
        detected_violations=[],
        error_message="   ",
    )
    with pytest.raises(InvariantViolationError, match="INV-07"):
        verifier.verify_pre_commit(ctx)


def test_end_to_end_duplicate_submission_never_audits_twice(db_session):
    service = AuditService()
    payload = ConversationIngestRequest(
        conversation_id="INV-E2E-001",
        agent_id="bot-inv",
        timestamp=datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc),
        transcript="Agent: Hello, I am an AI assistant on a recorded line. Your SSN is 123-45-6789.",
    )
    first = service.process_single(db=db_session, payload=payload)
    assert first.is_duplicate is False
    assert first.critical_violation_count >= 1
    assert first.risk_level == RiskLevel.CRITICAL_RISK

    # Repeat exact conversation_id
    second = service.process_single(db=db_session, payload=payload)
    assert second.is_duplicate is True
    assert second.conversation_id == "INV-E2E-001"

    # Repeat identical transcript under a different conversation_id for the same agent
    clone = ConversationIngestRequest(
        conversation_id="INV-E2E-002",
        agent_id="bot-inv",
        timestamp=datetime(2026, 12, 4, 12, 5, tzinfo=timezone.utc),
        transcript="Agent: Hello, I am an AI assistant on a recorded line. Your SSN is 123-45-6789.",
    )
    third = service.process_single(db=db_session, payload=clone)
    assert third.is_duplicate is True
    assert third.conversation_id == "INV-E2E-001"


def test_failure_visibility_and_recovery_via_retry(db_session, monkeypatch):
    service = AuditService()

    def _boom(*_args, **_kwargs):
        raise RuntimeError("Simulated detector crash")

    monkeypatch.setattr(service.detection_engine, "evaluate", _boom)

    payload = ConversationIngestRequest(
        conversation_id="INV-RECOVER-001",
        agent_id="bot-recover",
        timestamp=datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc),
        transcript="Agent: Hello, I am an AI assistant on a recorded line. How can I help?",
    )
    failed = service.process_single(db=db_session, payload=payload)
    assert failed.processing_status == ProcessingStatus.FAILED
    assert "Simulated detector crash" in (failed.error_message or "")

    # Restore real evaluator and recover
    monkeypatch.undo()
    recovered = service.retry_failed_audit(db=db_session, conversation_id="INV-RECOVER-001")
    assert recovered is not None
    assert recovered.processing_status == ProcessingStatus.COMPLETED
    assert recovered.risk_level == RiskLevel.SAFE
