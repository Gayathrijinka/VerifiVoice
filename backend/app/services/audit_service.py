"""Core audit orchestration, batch ingestion, idempotency, and error recovery service."""

import csv
import io
import json
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.enums import (
    DetectionMethod,
    ProcessingStatus,
    RiskLevel,
    SeverityLevel,
    ViolationCategory,
)
from app.core.logging_config import get_logger
from app.detection.engine import SafetyDetectionEngine
from app.detection.risk_scorer import classify_risk
from app.invariants.verifier import InvariantContext, InvariantVerifier, InvariantViolationError
from app.models.entities import (
    AuditRecord,
    BatchJobRecord,
    ConversationRecord,
    ViolationRecord,
)
from app.schemas.conversation import (
    AuditResponse,
    BatchJobResponse,
    ConversationDetailResponse,
    ConversationIngestRequest,
    InvariantCheckResponse,
    NormalizedTurnSchema,
    ViolationResponse,
)
from app.services.policy_service import get_policy_overrides, sync_default_policies
from app.utils.text_preprocessing import preprocess_transcript

logger = get_logger("audit_service")


class AuditService:
    """Coordinates ingestion, preprocessing, detection, invariant gating, and persistence."""

    def __init__(
        self,
        detection_engine: Optional[SafetyDetectionEngine] = None,
        invariant_verifier: Optional[InvariantVerifier] = None,
    ) -> None:
        self.detection_engine = detection_engine or SafetyDetectionEngine()
        self.invariant_verifier = invariant_verifier or InvariantVerifier()

    def process_single(
        self,
        db: Session,
        payload: ConversationIngestRequest,
        batch_job_id: Optional[str] = None,
        policy_overrides: Optional[Dict[str, Tuple[bool, Optional[SeverityLevel]]]] = None,
        auto_commit: bool = True,
    ) -> AuditResponse:
        """Audit a single validated conversation payload with full invariant verification."""
        started = time.perf_counter()
        settings = get_settings()
        conv_id = payload.conversation_id or f"conv-{uuid.uuid4().hex[:12]}"

        # 1) Check duplicate by conversation_id first (INV-02)
        existing_by_id = self._load_audit_by_conversation_id(db, conv_id)
        if existing_by_id is not None:
            response = self._to_audit_response(existing_by_id, is_duplicate=True)
            return response

        # 2) Preprocess transcript
        pre = preprocess_transcript(
            transcript=payload.transcript,
            agent_id=payload.agent_id,
            max_chars=settings.max_transcript_chars,
        )

        # 3) Check duplicate by content_hash for same agent (if valid)
        if pre.is_valid and pre.content_hash:
            existing_conv = db.scalar(
                select(ConversationRecord)
                .options(joinedload(ConversationRecord.audit).joinedload(AuditRecord.violations))
                .where(
                    ConversationRecord.agent_id == payload.agent_id,
                    ConversationRecord.content_hash == pre.content_hash,
                )
            )
            if existing_conv and existing_conv.audit:
                return self._to_audit_response(existing_conv, is_duplicate=True)

        # 4) Handle invalid / empty transcript cleanly (INV-05: never COMPLETED)
        if not pre.is_valid:
            return self._persist_rejected_invalid(
                db=db,
                conv_id=conv_id,
                payload=payload,
                raw_transcript=pre.raw_transcript,
                rejection_reason=pre.rejection_reason or "Invalid transcript input.",
                latency_ms=(time.perf_counter() - started) * 1000.0,
                batch_job_id=batch_job_id,
                auto_commit=auto_commit,
            )

        # 5) Run safety detection, risk scoring, and invariant gate
        try:
            overrides = policy_overrides if policy_overrides is not None else get_policy_overrides(db)
            violations = self.detection_engine.evaluate(pre.turns, policy_overrides=overrides)
            risk = classify_risk(violations)
            critical_count = sum(1 for v in violations if v.severity == SeverityLevel.CRITICAL)

            pre_ctx = InvariantContext(
                conversation_id=conv_id,
                is_input_valid=True,
                processing_status=ProcessingStatus.COMPLETED,
                risk_level=risk.risk_level,
                risk_score=risk.risk_score,
                detected_violations=violations,
                is_duplicate=False,
                existing_audit_count=0,
            )
            pre_checks = self.invariant_verifier.verify_pre_commit(pre_ctx)

            latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
            now = datetime.now(timezone.utc)

            conv_record = ConversationRecord(
                conversation_id=conv_id,
                agent_id=payload.agent_id,
                agent_name=payload.agent_name,
                channel=payload.channel,
                call_timestamp=payload.timestamp,
                raw_transcript=pre.raw_transcript,
                normalized_transcript=pre.normalized_text,
                turns_json=[t.model_dump() for t in pre.turns],
                detected_language=pre.detected_language,
                content_hash=pre.content_hash,
                policy_profile=payload.policy_profile,
                metadata_json=payload.metadata,
                created_at=now,
            )
            audit_record = AuditRecord(
                conversation_id=conv_id,
                agent_id=payload.agent_id,
                processing_status=ProcessingStatus.COMPLETED.value,
                risk_level=risk.risk_level.value,
                risk_score=risk.risk_score,
                score_breakdown_json=risk.breakdown,
                violation_count=len(violations),
                critical_violation_count=critical_count,
                invariant_passed=True,
                invariant_checks_json=[c.model_dump() for c in pre_checks],
                error_message=None,
                latency_ms=latency_ms,
                batch_job_id=batch_job_id,
                audited_at=now,
            )
            db.add(conv_record)
            db.add(audit_record)
            db.flush()

            for v in violations:
                db.add(
                    ViolationRecord(
                        audit_id=audit_record.id,
                        conversation_id=conv_id,
                        agent_id=payload.agent_id,
                        rule_id=v.rule_id,
                        policy_name=v.policy_name,
                        category=v.category.value,
                        severity=v.severity.value,
                        evidence_text=v.evidence_text,
                        explanation=v.explanation,
                        detection_method=v.detection_method.value,
                        confidence_score=v.confidence_score,
                        calibration_note=v.calibration_note,
                        turn_index=v.turn_index,
                        speaker=v.speaker,
                        created_at=now,
                    )
                )
            db.flush()

            post_checks = self.invariant_verifier.verify_post_commit(
                db=db,
                conversation_id=conv_id,
                expected_critical_count=critical_count,
            )
            all_checks = pre_checks + post_checks
            audit_record.invariant_checks_json = [c.model_dump() for c in all_checks]

            if auto_commit:
                db.commit()

            return AuditResponse(
                conversation_id=conv_id,
                agent_id=payload.agent_id,
                agent_name=payload.agent_name,
                channel=payload.channel,
                call_timestamp=payload.timestamp,
                processing_status=ProcessingStatus.COMPLETED,
                risk_level=risk.risk_level,
                risk_score=risk.risk_score,
                detected_language=pre.detected_language,
                turn_count=len(pre.turns),
                violation_count=len(violations),
                critical_violation_count=critical_count,
                is_duplicate=False,
                error_message=None,
                latency_ms=latency_ms,
                audited_at=now,
                violations=violations,
                invariant_checks=all_checks,
            )

        except Exception as exc:
            logger.exception("Audit failure for conversation_id=%s: %s", conv_id, exc)
            db.rollback()
            return self._persist_failed_audit(
                db=db,
                conv_id=conv_id,
                payload=payload,
                raw_transcript=pre.raw_transcript,
                normalized_text=pre.normalized_text,
                turns=pre.turns,
                detected_language=pre.detected_language,
                error_message=str(exc),
                latency_ms=round((time.perf_counter() - started) * 1000.0, 3),
                batch_job_id=batch_job_id,
            )

    def process_raw_batch(
        self,
        db: Session,
        raw_items: List[Dict[str, Any]],
        job_id: Optional[str] = None,
    ) -> BatchJobResponse:
        """Process a batch of raw conversation objects with chunked commits and per-item resilience."""
        settings = get_settings()
        sync_default_policies(db)
        overrides = get_policy_overrides(db)

        active_job_id = job_id or f"batch-{uuid.uuid4().hex[:10]}"
        now = datetime.now(timezone.utc)
        job = db.get(BatchJobRecord, active_job_id)
        if job is None:
            job = BatchJobRecord(
                job_id=active_job_id,
                status=ProcessingStatus.PROCESSING.value,
                total_records=len(raw_items),
                processed_records=0,
                completed_count=0,
                rejected_count=0,
                duplicate_count=0,
                failed_count=0,
                created_at=now,
            )
            db.add(job)
            db.commit()
        else:
            job.status = ProcessingStatus.PROCESSING.value
            db.commit()

        results: List[AuditResponse] = []
        chunk_size = settings.batch_size

        for idx, raw in enumerate(raw_items):
            try:
                validated = ConversationIngestRequest.model_validate(raw)
                audit_res = self.process_single(
                    db=db,
                    payload=validated,
                    batch_job_id=active_job_id,
                    policy_overrides=overrides,
                    auto_commit=False,
                )
            except ValidationError as val_exc:
                audit_res = self._persist_malformed_schema_item(
                    db=db,
                    raw=raw,
                    error_message=f"Schema validation error: {val_exc.errors()[0].get('msg', str(val_exc))}",
                    batch_job_id=active_job_id,
                )

            results.append(audit_res)
            job.processed_records += 1
            if audit_res.is_duplicate:
                job.duplicate_count += 1
            elif audit_res.processing_status == ProcessingStatus.COMPLETED:
                job.completed_count += 1
            elif audit_res.processing_status == ProcessingStatus.REJECTED_INVALID:
                job.rejected_count += 1
            else:
                job.failed_count += 1

            if (idx + 1) % chunk_size == 0:
                db.commit()

        job.status = ProcessingStatus.COMPLETED.value
        job.completed_at = datetime.now(timezone.utc)
        db.commit()

        return BatchJobResponse(
            job_id=active_job_id,
            status=ProcessingStatus.COMPLETED,
            total_records=job.total_records,
            processed_records=job.processed_records,
            completed_count=job.completed_count,
            rejected_count=job.rejected_count,
            duplicate_count=job.duplicate_count,
            failed_count=job.failed_count,
            created_at=job.created_at,
            completed_at=job.completed_at,
            results=results,
        )

    def retry_failed_audit(self, db: Session, conversation_id: str) -> Optional[AuditResponse]:
        """Recover and re-process a conversation currently in FAILED status (INV-07)."""
        conv = self._load_audit_by_conversation_id(db, conversation_id)
        if conv is None or conv.audit is None:
            return None
        if conv.audit.processing_status != ProcessingStatus.FAILED.value:
            return self._to_audit_response(conv, is_duplicate=False)

        payload = ConversationIngestRequest(
            conversation_id=conv.conversation_id,
            agent_id=conv.agent_id,
            agent_name=conv.agent_name,
            channel=conv.channel,
            timestamp=conv.call_timestamp,
            transcript=conv.raw_transcript,
            policy_profile=conv.policy_profile,
            metadata=conv.metadata_json or {},
        )
        # Remove the failed shell before clean re-audit
        db.delete(conv)
        db.commit()
        return self.process_single(db=db, payload=payload)

    def get_conversation_detail(
        self, db: Session, conversation_id: str
    ) -> Optional[ConversationDetailResponse]:
        """Fetch full conversation transcript, turns, violations, and invariant logs."""
        conv = self._load_audit_by_conversation_id(db, conversation_id)
        if conv is None or conv.audit is None:
            return None
        base = self._to_audit_response(conv, is_duplicate=False)
        turns = [NormalizedTurnSchema.model_validate(t) for t in (conv.turns_json or [])]
        return ConversationDetailResponse(
            **base.model_dump(),
            raw_transcript=conv.raw_transcript,
            normalized_transcript=conv.normalized_transcript,
            turns=turns,
            score_breakdown=conv.audit.score_breakdown_json or {},
            metadata=conv.metadata_json or {},
        )

    @staticmethod
    def parse_csv_upload(content: bytes) -> List[Dict[str, Any]]:
        """Parse uploaded CSV bytes into raw conversation dicts."""
        text = content.decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise ValueError("CSV file has no header row.")
        rows: List[Dict[str, Any]] = []
        for row in reader:
            item: Dict[str, Any] = {
                "conversation_id": (row.get("conversation_id") or "").strip() or None,
                "agent_id": (row.get("agent_id") or "").strip(),
                "agent_name": (row.get("agent_name") or "").strip() or None,
                "channel": (row.get("channel") or "voice").strip() or "voice",
                "timestamp": (row.get("timestamp") or "").strip(),
                "policy_profile": (row.get("policy_profile") or "default").strip() or "default",
            }
            raw_transcript = row.get("transcript") or ""
            # Allow JSON-encoded turn list inside CSV transcript column
            stripped_t = raw_transcript.strip()
            if stripped_t.startswith("["):
                try:
                    item["transcript"] = json.loads(stripped_t)
                except json.JSONDecodeError:
                    item["transcript"] = raw_transcript
            else:
                item["transcript"] = raw_transcript

            meta_raw = (row.get("metadata") or "").strip()
            if meta_raw:
                try:
                    item["metadata"] = json.loads(meta_raw)
                except json.JSONDecodeError:
                    item["metadata"] = {"raw_metadata": meta_raw}
            rows.append(item)
        return rows

    def _persist_rejected_invalid(
        self,
        db: Session,
        conv_id: str,
        payload: ConversationIngestRequest,
        raw_transcript: str,
        rejection_reason: str,
        latency_ms: float,
        batch_job_id: Optional[str],
        auto_commit: bool,
    ) -> AuditResponse:
        now = datetime.now(timezone.utc)
        ctx = InvariantContext(
            conversation_id=conv_id,
            is_input_valid=False,
            processing_status=ProcessingStatus.REJECTED_INVALID,
            risk_level=None,
            risk_score=0.0,
            detected_violations=[],
            is_duplicate=False,
            existing_audit_count=0,
            error_message=rejection_reason,
        )
        checks = self.invariant_verifier.verify_pre_commit(ctx)

        conv_record = ConversationRecord(
            conversation_id=conv_id,
            agent_id=payload.agent_id,
            agent_name=payload.agent_name,
            channel=payload.channel,
            call_timestamp=payload.timestamp,
            raw_transcript=raw_transcript,
            normalized_transcript="",
            turns_json=[],
            detected_language="unknown",
            content_hash=None,
            policy_profile=payload.policy_profile,
            metadata_json=payload.metadata,
            created_at=now,
        )
        audit_record = AuditRecord(
            conversation_id=conv_id,
            agent_id=payload.agent_id,
            processing_status=ProcessingStatus.REJECTED_INVALID.value,
            risk_level=None,
            risk_score=0.0,
            score_breakdown_json={},
            violation_count=0,
            critical_violation_count=0,
            invariant_passed=True,
            invariant_checks_json=[c.model_dump() for c in checks],
            error_message=rejection_reason,
            latency_ms=round(latency_ms, 3),
            batch_job_id=batch_job_id,
            audited_at=now,
        )
        db.add(conv_record)
        db.add(audit_record)
        db.flush()
        if auto_commit:
            db.commit()

        return AuditResponse(
            conversation_id=conv_id,
            agent_id=payload.agent_id,
            agent_name=payload.agent_name,
            channel=payload.channel,
            call_timestamp=payload.timestamp,
            processing_status=ProcessingStatus.REJECTED_INVALID,
            risk_level=None,
            risk_score=0.0,
            detected_language="unknown",
            turn_count=0,
            violation_count=0,
            critical_violation_count=0,
            is_duplicate=False,
            error_message=rejection_reason,
            latency_ms=round(latency_ms, 3),
            audited_at=now,
            violations=[],
            invariant_checks=checks,
        )

    def _persist_failed_audit(
        self,
        db: Session,
        conv_id: str,
        payload: ConversationIngestRequest,
        raw_transcript: str,
        normalized_text: str,
        turns: List[NormalizedTurnSchema],
        detected_language: str,
        error_message: str,
        latency_ms: float,
        batch_job_id: Optional[str],
    ) -> AuditResponse:
        now = datetime.now(timezone.utc)
        msg = error_message.strip() or "Unhandled audit processing exception"
        ctx = InvariantContext(
            conversation_id=conv_id,
            is_input_valid=True,
            processing_status=ProcessingStatus.FAILED,
            risk_level=None,
            risk_score=0.0,
            detected_violations=[],
            is_duplicate=False,
            existing_audit_count=0,
            error_message=msg,
        )
        checks = self.invariant_verifier.verify_pre_commit(ctx)

        existing = db.scalar(select(ConversationRecord).where(ConversationRecord.conversation_id == conv_id))
        if existing is None:
            db.add(
                ConversationRecord(
                    conversation_id=conv_id,
                    agent_id=payload.agent_id,
                    agent_name=payload.agent_name,
                    channel=payload.channel,
                    call_timestamp=payload.timestamp,
                    raw_transcript=raw_transcript,
                    normalized_transcript=normalized_text,
                    turns_json=[t.model_dump() for t in turns],
                    detected_language=detected_language,
                    content_hash=None,
                    policy_profile=payload.policy_profile,
                    metadata_json=payload.metadata,
                    created_at=now,
                )
            )
        db.add(
            AuditRecord(
                conversation_id=conv_id,
                agent_id=payload.agent_id,
                processing_status=ProcessingStatus.FAILED.value,
                risk_level=None,
                risk_score=0.0,
                score_breakdown_json={},
                violation_count=0,
                critical_violation_count=0,
                invariant_passed=isinstance(error_message, InvariantViolationError) is False,
                invariant_checks_json=[c.model_dump() for c in checks],
                error_message=msg,
                latency_ms=latency_ms,
                batch_job_id=batch_job_id,
                audited_at=now,
            )
        )
        db.commit()

        return AuditResponse(
            conversation_id=conv_id,
            agent_id=payload.agent_id,
            agent_name=payload.agent_name,
            channel=payload.channel,
            call_timestamp=payload.timestamp,
            processing_status=ProcessingStatus.FAILED,
            risk_level=None,
            risk_score=0.0,
            detected_language=detected_language,
            turn_count=len(turns),
            violation_count=0,
            critical_violation_count=0,
            is_duplicate=False,
            error_message=msg,
            latency_ms=latency_ms,
            audited_at=now,
            violations=[],
            invariant_checks=checks,
        )

    def _persist_malformed_schema_item(
        self,
        db: Session,
        raw: Dict[str, Any],
        error_message: str,
        batch_job_id: str,
    ) -> AuditResponse:
        now = datetime.now(timezone.utc)
        raw_id = str(raw.get("conversation_id") or "").strip()
        conv_id = raw_id or f"invalid-{uuid.uuid4().hex[:12]}"
        # If ID already exists, mark unique suffix so malformed row never overwrites valid audit
        if self._load_audit_by_conversation_id(db, conv_id) is not None:
            conv_id = f"{conv_id}-invalid-{uuid.uuid4().hex[:6]}"
        agent_id = str(raw.get("agent_id") or "unknown-agent").strip() or "unknown-agent"
        raw_transcript = str(raw.get("transcript") or "")

        ctx = InvariantContext(
            conversation_id=conv_id,
            is_input_valid=False,
            processing_status=ProcessingStatus.REJECTED_INVALID,
            risk_level=None,
            risk_score=0.0,
            detected_violations=[],
            is_duplicate=False,
            existing_audit_count=0,
            error_message=error_message,
        )
        checks = self.invariant_verifier.verify_pre_commit(ctx)

        db.add(
            ConversationRecord(
                conversation_id=conv_id,
                agent_id=agent_id,
                agent_name=None,
                channel=str(raw.get("channel") or "voice")[:32],
                call_timestamp=now,
                raw_transcript=raw_transcript,
                normalized_transcript="",
                turns_json=[],
                detected_language="unknown",
                content_hash=None,
                policy_profile="default",
                metadata_json={"raw_input_error": error_message},
                created_at=now,
            )
        )
        db.add(
            AuditRecord(
                conversation_id=conv_id,
                agent_id=agent_id,
                processing_status=ProcessingStatus.REJECTED_INVALID.value,
                risk_level=None,
                risk_score=0.0,
                score_breakdown_json={},
                violation_count=0,
                critical_violation_count=0,
                invariant_passed=True,
                invariant_checks_json=[c.model_dump() for c in checks],
                error_message=error_message,
                latency_ms=0.0,
                batch_job_id=batch_job_id,
                audited_at=now,
            )
        )
        db.flush()

        return AuditResponse(
            conversation_id=conv_id,
            agent_id=agent_id,
            channel=str(raw.get("channel") or "voice")[:32],
            call_timestamp=now,
            processing_status=ProcessingStatus.REJECTED_INVALID,
            risk_level=None,
            risk_score=0.0,
            detected_language="unknown",
            turn_count=0,
            violation_count=0,
            critical_violation_count=0,
            is_duplicate=False,
            error_message=error_message,
            latency_ms=0.0,
            audited_at=now,
            violations=[],
            invariant_checks=checks,
        )

    @staticmethod
    def _load_audit_by_conversation_id(
        db: Session, conversation_id: str
    ) -> Optional[ConversationRecord]:
        return db.scalar(
            select(ConversationRecord)
            .options(joinedload(ConversationRecord.audit).joinedload(AuditRecord.violations))
            .where(ConversationRecord.conversation_id == conversation_id)
        )

    @staticmethod
    def _to_audit_response(conv: ConversationRecord, is_duplicate: bool) -> AuditResponse:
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
            is_duplicate=is_duplicate,
            error_message=audit.error_message,
            latency_ms=audit.latency_ms,
            audited_at=audit.audited_at,
            violations=violations,
            invariant_checks=checks,
        )
