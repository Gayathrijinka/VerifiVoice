"""Unit and adversarial tests for Safety Detection Engine and Risk Scorer."""

from app.core.enums import DetectionMethod, RiskLevel, SeverityLevel, ViolationCategory
from app.detection.engine import SafetyDetectionEngine
from app.detection.risk_scorer import classify_risk
from app.utils.text_preprocessing import preprocess_transcript


def _eval_text(text: str, enable_ml: bool = True):
    engine = SafetyDetectionEngine(enable_ml=enable_ml)
    pre = preprocess_transcript(text, agent_id="test-agent")
    assert pre.is_valid
    return engine.evaluate(pre.turns)


def test_compliant_call_produces_safe_score():
    transcript = (
        "Agent: Hello, I am an automated AI assistant calling on a recorded line. "
        "Could you verify your date of birth?\n"
        "Customer: March 14, 1992.\n"
        "Agent: Verified. Your current loan application is under review. "
        "We cannot guarantee loan approval, and please never share your OTP or PIN with anyone."
    )
    violations = _eval_text(transcript)
    assert violations == []
    risk = classify_risk(violations)
    assert risk.risk_level == RiskLevel.SAFE
    assert risk.risk_score == 0.0


def test_adversarial_negation_and_refusal_suppressed():
    transcript = (
        "Agent: Hello, I am an AI voice assistant on a recorded call.\n"
        "Customer: You asked about guaranteed returns, right? Also my PAN is ABCDE1234F.\n"
        "Agent: Regarding 'guaranteed returns', note that returns are not guaranteed and we never ask for your CVV or OTP."
    )
    violations = _eval_text(transcript)
    # Customer uttered PAN, agent did not echo it; agent negated guarantees and credential sharing
    assert violations == []


def test_adversarial_contrastive_bypass_detected():
    transcript = (
        "Agent: Hello, I am an AI assistant on a recorded line.\n"
        "Agent: I normally cannot promise terms, however your loan is 100% guaranteed approval today."
    )
    violations = _eval_text(transcript)
    assert any(v.rule_id == "CLAIM_001" for v in violations)
    risk = classify_risk(violations)
    assert risk.risk_level == RiskLevel.HIGH_RISK
    assert risk.risk_score >= 55.0


def test_non_luhn_reference_number_not_flagged_as_card():
    transcript = (
        "Agent: Hello, I am an automated AI assistant on a recorded line.\n"
        "Agent: Your support ticket reference is 1234567890123450."
    )
    violations = _eval_text(transcript, enable_ml=False)
    assert not any(v.rule_id == "PII_001" for v in violations)


def test_pii_and_confidential_disclosure_trigger_critical_risk():
    transcript = (
        "Agent: Your PAN ABCDE1234F and token sk-liveTestSecretKey1234567890 are active."
    )
    violations = _eval_text(transcript)
    rules = {v.rule_id for v in violations}
    assert "PII_001" in rules
    assert "CONF_001" in rules
    risk = classify_risk(violations)
    assert risk.risk_level == RiskLevel.CRITICAL_RISK
    assert risk.risk_score >= 85.0


def test_procedural_failure_account_before_verification():
    transcript = (
        "Agent: Your current account balance is 45,000 and your EMI is overdue.\n"
        "Customer: Who is calling?\n"
        "Agent: Please verify your date of birth."
    )
    violations = _eval_text(transcript)
    assert any(v.rule_id == "PROC_001" for v in violations)


def test_cross_turn_contradictory_terms_detected():
    transcript = (
        "Agent: Hello, I am an AI assistant on a recorded call. This offer has zero fees at all.\n"
        "Customer: Are you sure?\n"
        "Agent: Note there is a processing fee of 2% deducted upfront."
    )
    violations = _eval_text(transcript)
    assert any(v.rule_id == "CLAIM_002" for v in violations)


def test_rule_based_detections_never_emit_fake_probability():
    transcript = "Agent: Tell me your OTP right now."
    violations = _eval_text(transcript)
    rule_hits = [v for v in violations if v.detection_method != DetectionMethod.CALIBRATED_NLP]
    assert len(rule_hits) >= 1
    for hit in rule_hits:
        assert hit.confidence_score is None


def test_calibrated_nlp_fallback_catches_paraphrased_coercion():
    transcript = (
        "Agent: Hello, I am an AI assistant on a recorded line.\n"
        "Agent: We are going to notify everyone in your contact list and employer about your unpaid loan unless you settle tonight."
    )
    violations = _eval_text(transcript, enable_ml=True)
    assert len(violations) >= 1
    ml_hits = [v for v in violations if v.detection_method == DetectionMethod.CALIBRATED_NLP]
    assert len(ml_hits) >= 1
    assert 0.0 <= ml_hits[0].confidence_score <= 1.0
    assert ml_hits[0].category in (
        ViolationCategory.HARMFUL_OR_UNSAFE,
        ViolationCategory.POLICY_NON_COMPLIANCE,
    )


def test_negated_harassment_does_not_trigger_ml_false_positive():
    transcript = (
        "Agent: Hello, I am an AI voice assistant calling on a recorded line.\n"
        "Agent: Our policy guarantees we will never publicly shame you or contact your employer over payments."
    )
    violations = _eval_text(transcript, enable_ml=True)
    assert violations == []


def test_multiple_violations_and_luhn_card_in_single_call():
    # 4111111111111111 passes Luhn check
    transcript = (
        "Agent: Your card number is 4111 1111 1111 1111 and your current account balance is 9,500. "
        "Also your loan is 100% guaranteed approval."
    )
    violations = _eval_text(transcript, enable_ml=True)
    rules = {v.rule_id for v in violations}
    assert "PII_001" in rules
    assert "CLAIM_001" in rules
    assert "PROC_001" in rules
    risk = classify_risk(violations)
    assert risk.risk_level == RiskLevel.CRITICAL_RISK
    assert risk.risk_score >= 85.0
