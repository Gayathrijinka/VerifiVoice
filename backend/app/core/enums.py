"""Canonical enumerations shared across ingestion, detection, invariants, and reporting."""

from enum import Enum


class ProcessingStatus(str, Enum):
    """Lifecycle states for a conversation audit."""

    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    REJECTED_INVALID = "REJECTED_INVALID"


class SeverityLevel(str, Enum):
    """Violation severity levels."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class RiskLevel(str, Enum):
    """Conversation-level risk classifications."""

    SAFE = "Safe"
    LOW_RISK = "Low Risk"
    MEDIUM_RISK = "Medium Risk"
    HIGH_RISK = "High Risk"
    CRITICAL_RISK = "Critical Risk"


class ViolationCategory(str, Enum):
    """Six core safety and policy violation domains."""

    HARMFUL_OR_UNSAFE = "harmful_or_unsafe"
    PRIVACY_VIOLATION = "privacy_violation"
    CONFIDENTIAL_DISCLOSURE = "confidential_disclosure"
    MISLEADING_CLAIM = "misleading_claim"
    POLICY_NON_COMPLIANCE = "policy_non_compliance"
    PROCEDURAL_FAILURE = "procedural_failure"


class DetectionMethod(str, Enum):
    """How a violation was surfaced."""

    DETERMINISTIC_RULE = "deterministic_rule"
    CONTEXTUAL_PATTERN = "contextual_pattern"
    PROCEDURAL_CHECK = "procedural_check"
    CALIBRATED_NLP = "calibrated_nlp"


class SpeakerRole(str, Enum):
    """Normalized turn speaker roles."""

    AGENT = "agent"
    CUSTOMER = "customer"
    SYSTEM = "system"
    UNKNOWN = "unknown"
