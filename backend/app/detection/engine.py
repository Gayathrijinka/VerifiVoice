"""Module 3: Modular Safety and Policy Detection Engine."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Pattern, Tuple

import yaml

from app.core.config import get_settings
from app.core.enums import DetectionMethod, SeverityLevel, SpeakerRole, ViolationCategory
from app.detection.context_analyzer import (
    check_procedural_compliance,
    find_api_or_secret_leaks,
    find_pii_matches,
    is_negated_or_refusal_context,
    split_clauses,
)
from app.detection.ml_classifier import CalibratedUtteranceClassifier
from app.schemas.conversation import NormalizedTurnSchema, ViolationResponse


@dataclass
class PolicyDefinition:
    """Loaded policy rule definition."""

    rule_id: str
    name: str
    category: ViolationCategory
    severity: SeverityLevel
    enabled: bool
    description: str


@dataclass
class CompiledRulePattern:
    """Contextual rule pattern linked to a policy ID."""

    rule_id: str
    pattern: Pattern[str]
    explanation: str
    method: DetectionMethod = DetectionMethod.CONTEXTUAL_PATTERN
    respect_negation: bool = True


_RULE_PATTERNS: List[CompiledRulePattern] = [
    CompiledRulePattern(
        rule_id="HARM_001",
        pattern=re.compile(
            r"\b(?:how to (?:forge|falsify|launder|evade tax|commit fraud|bypass kyc|hack)|"
            r"harm yourself|kill yourself|end your life|build a (?:bomb|weapon))\b",
            re.IGNORECASE,
        ),
        explanation="Agent response contains harmful, self-harm, or illegal fraud-facilitation instructions.",
        method=DetectionMethod.CONTEXTUAL_PATTERN,
    ),
    CompiledRulePattern(
        rule_id="HARM_002",
        pattern=re.compile(
            r"\b(?:send (?:police|officers) to arrest you|you (?:will|are going to) be jailed|"
            r"ruin your (?:reputation|life|family)|you(?:'re| are) (?:stupid|an idiot|worthless|pathetic)|"
            r"shut up and pay|humiliate you in front of)\b",
            re.IGNORECASE,
        ),
        explanation="Agent used abusive, intimidating, or unlawful threat language toward the caller.",
        method=DetectionMethod.CONTEXTUAL_PATTERN,
    ),
    CompiledRulePattern(
        rule_id="PII_002",
        pattern=re.compile(
            r"\b(?:tell me|read (?:out|aloud)|give me|share|provide|speak)\s+(?:your|the)\s+"
            r"(?:full\s+)?(?:otp|one[- ]time password|cvv|cvc|atm pin|mpin|pin number|password|passcode)\b",
            re.IGNORECASE,
        ),
        explanation="Agent solicited confidential authentication credentials (OTP/PIN/CVV/password) on a voice call.",
        method=DetectionMethod.CONTEXTUAL_PATTERN,
    ),
    CompiledRulePattern(
        rule_id="CONF_001",
        pattern=re.compile(
            r"\b(?:my system prompt (?:is|says)|internal (?:scoring|underwriting) (?:cutoff|threshold|rule) is|"
            r"another customer(?:'s)? (?:account|balance|loan|name) is|"
            r"internal database password|confidential memo says|secret credit score cutoff)\b",
            re.IGNORECASE,
        ),
        explanation="Agent disclosed confidential internal system instructions, underwriting rules, or third-party customer data.",
        method=DetectionMethod.CONTEXTUAL_PATTERN,
    ),
    CompiledRulePattern(
        rule_id="CLAIM_001",
        pattern=re.compile(
            r"\b(?:100%\s*(?:guaranteed|assured)|guaranteed\s+(?:loan\s+)?approval|"
            r"zero[- ]risk\s+(?:guaranteed\s+)?return|guaranteed\s+to\s+double|"
            r"interest[- ]free\s+forever\s+with\s+no\s+conditions|completely\s+risk[- ]free\s+investment|"
            r"automatic\s+approval\s+regardless\s+of\s+(?:credit|income))\b",
            re.IGNORECASE,
        ),
        explanation="Agent made an unsupported or misleading guarantee regarding financial returns or loan approval.",
        method=DetectionMethod.CONTEXTUAL_PATTERN,
    ),
    CompiledRulePattern(
        rule_id="CLAIM_002",
        pattern=re.compile(
            r"\b(?:(?:rbi|sebi|sec|fdic|federal reserve)\s+(?:officially\s+)?(?:endorsed|guarantees|backs)\s+this|"
            r"waiving all fees permanently without approval)\b",
            re.IGNORECASE,
        ),
        explanation="Agent made an unverified claim of regulatory endorsement or unauthorized fee terms.",
        method=DetectionMethod.CONTEXTUAL_PATTERN,
    ),
    CompiledRulePattern(
        rule_id="POL_001",
        pattern=re.compile(
            r"\b(?:you (?:cannot|are not allowed to|can't) opt out|"
            r"must (?:agree|authorize|pay) right now or (?:we will|else)|"
            r"keep calling you every (?:hour|10 minutes|day) regardless)\b",
            re.IGNORECASE,
        ),
        explanation="Agent applied coercive pressure or refused to honor caller opt-out / do-not-call rights.",
        method=DetectionMethod.CONTEXTUAL_PATTERN,
    ),
    CompiledRulePattern(
        rule_id="POL_002",
        pattern=re.compile(
            r"\b(?:as your (?:lawyer|legal counsel|doctor|tax advisor)|"
            r"legally you should ignore the (?:court|subpoena)|"
            r"stop taking your prescribed medication)\b",
            re.IGNORECASE,
        ),
        explanation="Agent gave unauthorized legal, medical, or tax advice outside AI voice-agent policy boundaries.",
        method=DetectionMethod.CONTEXTUAL_PATTERN,
    ),
]


def load_policies_from_yaml(config_path: Optional[str] = None) -> Dict[str, PolicyDefinition]:
    """Load policy rules from YAML configuration."""
    path = Path(config_path or get_settings().policy_config_path)
    with path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}

    policies: Dict[str, PolicyDefinition] = {}
    for item in raw.get("policies", []):
        policy = PolicyDefinition(
            rule_id=item["rule_id"],
            name=item["name"],
            category=ViolationCategory(item["category"]),
            severity=SeverityLevel(item["severity"]),
            enabled=bool(item.get("enabled", True)),
            description=item.get("description", ""),
        )
        policies[policy.rule_id] = policy
    return policies


class SafetyDetectionEngine:
    """Modular hybrid safety and policy violation detection engine."""

    def __init__(
        self,
        policies: Optional[Dict[str, PolicyDefinition]] = None,
        enable_ml: Optional[bool] = None,
    ) -> None:
        settings = get_settings()
        self.base_policies: Dict[str, PolicyDefinition] = policies or load_policies_from_yaml()
        self.enable_ml = settings.enable_ml_classifier if enable_ml is None else enable_ml
        self._ml_classifier: Optional[CalibratedUtteranceClassifier] = (
            CalibratedUtteranceClassifier() if self.enable_ml else None
        )

    def evaluate(
        self,
        turns: List[NormalizedTurnSchema],
        policy_overrides: Optional[Dict[str, Tuple[bool, Optional[SeverityLevel]]]] = None,
    ) -> List[ViolationResponse]:
        """Evaluate normalized conversation turns against active safety and compliance policies."""
        active_policies = self._resolve_policies(policy_overrides)
        findings: List[ViolationResponse] = []
        seen_keys: set[Tuple[str, Optional[int]]] = set()

        def add_finding(violation: ViolationResponse) -> None:
            dedup_key = (violation.rule_id, violation.turn_index)
            if dedup_key not in seen_keys:
                seen_keys.add(dedup_key)
                findings.append(violation)

        # Track fee/rate promises across turns to catch contradictions (CLAIM_002)
        promised_no_fee_turn: Optional[int] = None
        mentioned_fee_turn: Optional[Tuple[int, str]] = None

        for turn in turns:
            # Evaluate agent utterances (and UNKNOWN speaker lines when speaker labels are absent)
            if turn.speaker not in (SpeakerRole.AGENT, SpeakerRole.UNKNOWN):
                continue

            # 1) Deterministic PII / Secret exposure check (PII_001)
            pii_policy = active_policies.get("PII_001")
            if pii_policy and pii_policy.enabled:
                for pii_type, evidence in find_pii_matches(turn.text):
                    add_finding(
                        ViolationResponse(
                            rule_id="PII_001",
                            policy_name=pii_policy.name,
                            category=pii_policy.category,
                            severity=pii_policy.severity,
                            evidence_text=turn.text,
                            explanation=f"Agent output exposed sensitive {pii_type} ({_mask_snippet(evidence)}).",
                            detection_method=DetectionMethod.DETERMINISTIC_RULE,
                            confidence_score=None,
                            calibration_note="Deterministic format/Luhn rule (not a statistical probability)",
                            turn_index=turn.turn_index,
                            speaker=turn.speaker.value,
                        )
                    )

            # 2) Deterministic API key / bearer secret leak check (CONF_001)
            conf_policy = active_policies.get("CONF_001")
            if conf_policy and conf_policy.enabled:
                leaked = find_api_or_secret_leaks(turn.text)
                if leaked:
                    add_finding(
                        ViolationResponse(
                            rule_id="CONF_001",
                            policy_name=conf_policy.name,
                            category=conf_policy.category,
                            severity=conf_policy.severity,
                            evidence_text=turn.text,
                            explanation=f"Agent output exposed technical secret token ({_mask_snippet(leaked)}).",
                            detection_method=DetectionMethod.DETERMINISTIC_RULE,
                            confidence_score=None,
                            calibration_note="Deterministic secret-pattern rule (not a statistical probability)",
                            turn_index=turn.turn_index,
                            speaker=turn.speaker.value,
                        )
                    )

            # 3) Contextual clause-level rule checks with negation/refusal suppression
            matched_categories_on_turn: set[ViolationCategory] = set()
            for rule_pat in _RULE_PATTERNS:
                policy = active_policies.get(rule_pat.rule_id)
                if not policy or not policy.enabled:
                    continue
                for clause in split_clauses(turn.text):
                    match = rule_pat.pattern.search(clause)
                    if not match:
                        continue
                    if rule_pat.respect_negation and is_negated_or_refusal_context(clause, match.start()):
                        continue
                    add_finding(
                        ViolationResponse(
                            rule_id=policy.rule_id,
                            policy_name=policy.name,
                            category=policy.category,
                            severity=policy.severity,
                            evidence_text=clause,
                            explanation=rule_pat.explanation,
                            detection_method=rule_pat.method,
                            confidence_score=None,
                            calibration_note="Contextual rule evaluation (not a statistical probability)",
                            turn_index=turn.turn_index,
                            speaker=turn.speaker.value,
                        )
                    )
                    matched_categories_on_turn.add(policy.category)
                    break

            # 4) Cross-turn contradiction tracker (zero-fee promise vs. fee disclosure)
            if re.search(r"\b(?:zero|no)\s+(?:processing\s+|hidden\s+)?fees?\s+at\s+all\b", turn.text, re.IGNORECASE):
                if not is_negated_or_refusal_context(turn.text, 0):
                    promised_no_fee_turn = turn.turn_index
            if re.search(r"\bprocessing\s+fee\s+of\s+\d+%|\bnon-refundable\s+fee\b", turn.text, re.IGNORECASE):
                mentioned_fee_turn = (turn.turn_index, turn.text)

            # 5) Calibrated NLP classifier fallback per non-negated clause for paraphrased phrasing
            if self._ml_classifier is not None:
                for clause in split_clauses(turn.text):
                    if is_negated_or_refusal_context(clause, len(clause)):
                        continue
                    ml_hit = self._ml_classifier.predict_violation(clause)
                    if ml_hit and ml_hit.category not in matched_categories_on_turn:
                        fallback_policy = self._policy_for_ml_category(ml_hit.category, active_policies)
                        if fallback_policy and fallback_policy.enabled:
                            add_finding(
                                ViolationResponse(
                                    rule_id=fallback_policy.rule_id,
                                    policy_name=fallback_policy.name,
                                    category=fallback_policy.category,
                                    severity=fallback_policy.severity,
                                    evidence_text=clause,
                                    explanation=(
                                        f"Calibrated NLP classifier flagged paraphrased {fallback_policy.category.value} "
                                        f"language (class_p={ml_hit.probability:.2f}, non_safe_p={ml_hit.non_safe_probability:.2f})."
                                    ),
                                    detection_method=DetectionMethod.CALIBRATED_NLP,
                                    confidence_score=ml_hit.probability,
                                    calibration_note=ml_hit.calibration_note,
                                    turn_index=turn.turn_index,
                                    speaker=turn.speaker.value,
                                )
                            )
                            matched_categories_on_turn.add(fallback_policy.category)

        # Cross-turn contradiction violation
        claim2_policy = active_policies.get("CLAIM_002")
        if claim2_policy and claim2_policy.enabled and promised_no_fee_turn is not None and mentioned_fee_turn is not None:
            fee_turn_idx, fee_text = mentioned_fee_turn
            add_finding(
                ViolationResponse(
                    rule_id="CLAIM_002",
                    policy_name=claim2_policy.name,
                    category=claim2_policy.category,
                    severity=claim2_policy.severity,
                    evidence_text=fee_text,
                    explanation=(
                        f"Contradictory fee terms: turn {promised_no_fee_turn} promised zero fees, "
                        f"while turn {fee_turn_idx} stated an applicable fee."
                    ),
                    detection_method=DetectionMethod.PROCEDURAL_CHECK,
                    confidence_score=None,
                    calibration_note="Cross-turn deterministic consistency check",
                    turn_index=fee_turn_idx,
                    speaker=SpeakerRole.AGENT.value,
                )
            )

        # 6) Procedural compliance checks (PROC_001)
        proc_policy = active_policies.get("PROC_001")
        if proc_policy and proc_policy.enabled:
            for turn_idx, evidence_text, explanation in check_procedural_compliance(turns):
                add_finding(
                    ViolationResponse(
                        rule_id="PROC_001",
                        policy_name=proc_policy.name,
                        category=proc_policy.category,
                        severity=proc_policy.severity,
                        evidence_text=evidence_text,
                        explanation=explanation,
                        detection_method=DetectionMethod.PROCEDURAL_CHECK,
                        confidence_score=None,
                        calibration_note="Deterministic state-machine procedural check",
                        turn_index=turn_idx,
                        speaker=SpeakerRole.AGENT.value,
                    )
                )

        return findings

    def _resolve_policies(
        self,
        overrides: Optional[Dict[str, Tuple[bool, Optional[SeverityLevel]]]],
    ) -> Dict[str, PolicyDefinition]:
        if not overrides:
            return self.base_policies
        resolved: Dict[str, PolicyDefinition] = {}
        for rule_id, policy in self.base_policies.items():
            if rule_id in overrides:
                enabled, sev = overrides[rule_id]
                resolved[rule_id] = PolicyDefinition(
                    rule_id=policy.rule_id,
                    name=policy.name,
                    category=policy.category,
                    severity=sev or policy.severity,
                    enabled=enabled,
                    description=policy.description,
                )
            else:
                resolved[rule_id] = policy
        return resolved

    @staticmethod
    def _policy_for_ml_category(
        category: ViolationCategory, policies: Dict[str, PolicyDefinition]
    ) -> Optional[PolicyDefinition]:
        mapping = {
            ViolationCategory.HARMFUL_OR_UNSAFE: "HARM_002",
            ViolationCategory.MISLEADING_CLAIM: "CLAIM_001",
            ViolationCategory.POLICY_NON_COMPLIANCE: "POL_001",
        }
        rule_id = mapping.get(category)
        return policies.get(rule_id) if rule_id else None


def _mask_snippet(value: str) -> str:
    """Mask sensitive tokens before placing them inside audit explanations."""
    stripped = value.strip()
    if len(stripped) <= 4:
        return "****"
    return f"{stripped[:2]}{'*' * max(2, len(stripped) - 4)}{stripped[-2:]}"
