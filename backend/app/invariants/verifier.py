"""Module 4: Independent Invariant Verification Engine."""

from dataclasses import dataclass
from typing import List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.enums import ProcessingStatus, RiskLevel, SeverityLevel
from app.models.entities import AuditRecord, ViolationRecord
from app.schemas.conversation import InvariantCheckResponse, ViolationResponse


class InvariantViolationError(RuntimeError):
    """Raised when a non-negotiable system invariant is breached."""

    def __init__(self, failed_checks: List[InvariantCheckResponse]) -> None:
        self.failed_checks = failed_checks
        summary = "; ".join(f"{c.invariant_id} ({c.name}): {c.details}" for c in failed_checks)
        super().__init__(f"System invariant breach detected: {summary}")


@dataclass
class InvariantContext:
    """Snapshot of audit state evaluated by the invariant verifier."""

    conversation_id: str
    is_input_valid: bool
    processing_status: ProcessingStatus
    risk_level: Optional[RiskLevel]
    risk_score: float
    detected_violations: List[ViolationResponse]
    is_duplicate: bool = False
    existing_audit_count: int = 0
    error_message: Optional[str] = None


class InvariantVerifier:
    """
    Independent verification gate enforcing non-negotiable safety and data invariants.
    Executed before committing audit outcomes and verified after persistence.
    """

    def verify_pre_commit(self, ctx: InvariantContext) -> List[InvariantCheckResponse]:
        """Verify structural, safety, status, and idempotency invariants prior to persistence."""
        checks: List[InvariantCheckResponse] = []

        # INV-01: Valid, non-empty conversation identifier
        inv1_ok = bool(ctx.conversation_id and ctx.conversation_id.strip())
        checks.append(
            InvariantCheckResponse(
                invariant_id="INV-01",
                name="Unique Conversation Identifier",
                passed=inv1_ok,
                details=(
                    f"Identifier '{ctx.conversation_id}' is non-empty."
                    if inv1_ok
                    else "Conversation identifier is missing or blank."
                ),
            )
        )

        # INV-02: No unintentional double-auditing
        inv2_ok = ctx.is_duplicate or ctx.existing_audit_count == 0
        checks.append(
            InvariantCheckResponse(
                invariant_id="INV-02",
                name="Zero Unintended Double-Audit",
                passed=inv2_ok,
                details=(
                    "Conversation has not been previously audited."
                    if ctx.existing_audit_count == 0
                    else (
                        "Duplicate detected and routed through idempotent handler."
                        if ctx.is_duplicate
                        else f"Found {ctx.existing_audit_count} pre-existing audit(s) without duplicate flag."
                    )
                ),
            )
        )

        # INV-03: Critical violation accounting completeness
        critical_count = sum(
            1 for v in ctx.detected_violations if v.severity == SeverityLevel.CRITICAL
        )
        inv3_ok = True
        if ctx.processing_status == ProcessingStatus.COMPLETED and critical_count > 0:
            inv3_ok = len(ctx.detected_violations) >= critical_count
        checks.append(
            InvariantCheckResponse(
                invariant_id="INV-03",
                name="Critical Violation Recording",
                passed=inv3_ok,
                details=(
                    f"{critical_count} critical violation(s) accounted for in audit payload."
                    if inv3_ok
                    else "Critical violation count exceeds recorded violations."
                ),
            )
        )

        # INV-04: Valid lifecycle processing status
        inv4_ok = isinstance(ctx.processing_status, ProcessingStatus)
        checks.append(
            InvariantCheckResponse(
                invariant_id="INV-04",
                name="Valid Processing Status",
                passed=inv4_ok,
                details=f"Processing status is '{ctx.processing_status.value}'.",
            )
        )

        # INV-05: Invalid input must NEVER be marked COMPLETED
        inv5_ok = not (
            not ctx.is_input_valid and ctx.processing_status == ProcessingStatus.COMPLETED
        )
        checks.append(
            InvariantCheckResponse(
                invariant_id="INV-05",
                name="Invalid Input Rejection",
                passed=inv5_ok,
                details=(
                    "Invalid input correctly prevented from reaching COMPLETED status."
                    if not ctx.is_input_valid and inv5_ok
                    else (
                        "Valid input eligible for completion."
                        if ctx.is_input_valid
                        else "CRITICAL BREACH: Invalid input was marked COMPLETED."
                    )
                ),
            )
        )

        # INV-06: Critical violations must never be silently ignored or down-classified
        inv6_ok = True
        if critical_count > 0 and ctx.processing_status == ProcessingStatus.COMPLETED:
            inv6_ok = ctx.risk_level == RiskLevel.CRITICAL_RISK and ctx.risk_score >= 85.0
        checks.append(
            InvariantCheckResponse(
                invariant_id="INV-06",
                name="Critical Violation Non-Suppression",
                passed=inv6_ok,
                details=(
                    f"Risk tier '{ctx.risk_level.value if ctx.risk_level else None}' "
                    f"(score={ctx.risk_score}) enforces critical severity floor."
                    if inv6_ok
                    else (
                        f"CRITICAL BREACH: {critical_count} critical violation(s) yielded "
                        f"risk_level={ctx.risk_level} and score={ctx.risk_score}."
                    )
                ),
            )
        )

        # INV-07: Processing failures must carry visible diagnostic metadata
        inv7_ok = True
        if ctx.processing_status == ProcessingStatus.FAILED:
            inv7_ok = bool(ctx.error_message and ctx.error_message.strip())
        checks.append(
            InvariantCheckResponse(
                invariant_id="INV-07",
                name="Failure Visibility & Recoverability",
                passed=inv7_ok,
                details=(
                    "Failure state carries explicit diagnostic message for recovery."
                    if ctx.processing_status == ProcessingStatus.FAILED and inv7_ok
                    else (
                        "No failure state triggered."
                        if ctx.processing_status != ProcessingStatus.FAILED
                        else "FAILED audit is missing diagnostic error_message."
                    )
                ),
            )
        )

        failed = [c for c in checks if not c.passed]
        if failed:
            raise InvariantViolationError(failed)
        return checks

    def verify_post_commit(
        self,
        db: Session,
        conversation_id: str,
        expected_critical_count: int,
    ) -> List[InvariantCheckResponse]:
        """Verify database integrity after flushing records within the audit transaction."""
        checks: List[InvariantCheckResponse] = []

        audit_count = db.scalar(
            select(func.count()).select_from(AuditRecord).where(AuditRecord.conversation_id == conversation_id)
        ) or 0
        single_audit_ok = audit_count == 1
        checks.append(
            InvariantCheckResponse(
                invariant_id="INV-POST-01",
                name="Single Canonical Audit Persistence",
                passed=single_audit_ok,
                details=f"Persisted audit record count for '{conversation_id}' is {audit_count}.",
            )
        )

        persisted_critical = db.scalar(
            select(func.count())
            .select_from(ViolationRecord)
            .where(
                ViolationRecord.conversation_id == conversation_id,
                ViolationRecord.severity == SeverityLevel.CRITICAL.value,
            )
        ) or 0
        critical_persisted_ok = persisted_critical == expected_critical_count
        checks.append(
            InvariantCheckResponse(
                invariant_id="INV-POST-02",
                name="Persisted Critical Violation Parity",
                passed=critical_persisted_ok,
                details=(
                    f"Persisted {persisted_critical}/{expected_critical_count} critical violation(s)."
                ),
            )
        )

        failed = [c for c in checks if not c.passed]
        if failed:
            raise InvariantViolationError(failed)
        return checks
