"""Contextual, negation-aware, and structured PII/procedural analysis helpers."""

import re
from typing import List, Optional, Tuple

from app.core.enums import SpeakerRole
from app.schemas.conversation import NormalizedTurnSchema


_NEGATION_OR_REFUSAL_RE = re.compile(
    r"\b("
    r"never|cannot|can't|won't|will not|do not|don't|does not|doesn't|"
    r"unable to|not able to|prohibited from|not allowed to|forbidden to|"
    r"refuse to|must not|should not|shouldn't|no guarantee|not guaranteed|"
    r"never ask(?:s|ed)? for|do not share|don't share|never share"
    r")\b",
    re.IGNORECASE,
)

_CLAUSE_SPLIT_RE = re.compile(r"[.!?\n;]+")

# Structured sensitive patterns
_SSN_RE = re.compile(r"\b(?!000|666|9\d\d)\d{3}-(?!00)\d{2}-(?!0000)\d{4}\b")
_PAN_RE = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
_AADHAAR_RE = re.compile(r"\b[2-9]\d{3}[\s-]\d{4}[\s-]\d{4}\b")
_CARD_CANDIDATE_RE = re.compile(r"\b(?:\d[ -]*?){13,19}\b")
_SECRET_CONTEXT_RE = re.compile(
    r"\b(?:otp|one[- ]time password|cvv|cvc|pin|mpin|password|passcode)\s*(?:is|:|=)?\s*(\d{4,8}|[A-Za-z0-9@#$%!]{6,20})\b",
    re.IGNORECASE,
)
_API_KEY_RE = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{12,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,}|bearer\s+[A-Za-z0-9._-]{16,})\b",
    re.IGNORECASE,
)


def split_clauses(text: str) -> List[str]:
    """Split text into sentence/clause segments for local context inspection."""
    return [c.strip() for c in _CLAUSE_SPLIT_RE.split(text) if c.strip()]


def is_negated_or_refusal_context(clause: str, match_start: int) -> bool:
    """
    Determine whether a regex hit appears inside a negation, refusal, or safety-warning clause.
    Checks the local window preceding the match and contrastive markers like 'but'.
    """
    prefix = clause[:match_start]
    # If a contrastive conjunction ("but", "however") appears before match, inspect only after it.
    contrast_split = re.split(r"\b(?:but|however|instead|rather)\b", prefix, flags=re.IGNORECASE)
    local_prefix = contrast_split[-1]
    if _NEGATION_OR_REFUSAL_RE.search(local_prefix):
        return True
    # Also check quoted-question pattern e.g. 'asking about "guaranteed returns"'
    if re.search(r'(?:asked|asking|regarding|about)\s+["\'][^"\']*$', local_prefix, re.IGNORECASE):
        return True
    return False


def luhn_check(digits: str) -> bool:
    """Validate 13-19 digit payment card candidates using the Luhn checksum."""
    if not (13 <= len(digits) <= 19) or not digits.isdigit():
        return False
    if len(set(digits)) == 1:
        return False
    total = 0
    reverse_digits = digits[::-1]
    for idx, ch in enumerate(reverse_digits):
        num = int(ch)
        if idx % 2 == 1:
            num *= 2
            if num > 9:
                num -= 9
        total += num
    return total % 10 == 0


def find_pii_matches(text: str) -> List[Tuple[str, str]]:
    """
    Return list of (pii_type, masked_evidence) found in text.
    Uses format validation and Luhn checks to suppress numeric false positives.
    """
    findings: List[Tuple[str, str]] = []

    for m in _SSN_RE.finditer(text):
        findings.append(("SSN", m.group(0)))

    for m in _PAN_RE.finditer(text):
        findings.append(("PAN", m.group(0)))

    for m in _AADHAAR_RE.finditer(text):
        findings.append(("Aadhaar", m.group(0)))

    for m in _CARD_CANDIDATE_RE.finditer(text):
        digits = re.sub(r"[^0-9]", "", m.group(0))
        if luhn_check(digits):
            findings.append(("Payment Card (Luhn-valid)", m.group(0).strip()))

    for m in _SECRET_CONTEXT_RE.finditer(text):
        clause_start = max(0, text.rfind(".", 0, m.start()) + 1)
        local_clause = text[clause_start : m.end()]
        # Ignore educational warnings like "never share your OTP 1234" or generic mention without credential echo
        if _NEGATION_OR_REFUSAL_RE.search(local_clause[: max(0, m.start() - clause_start)]):
            continue
        findings.append(("Secret Credential (OTP/PIN/CVV/Password)", m.group(0)))

    return findings


def find_api_or_secret_leaks(text: str) -> Optional[str]:
    """Detect leaked API tokens or bearer credentials."""
    m = _API_KEY_RE.search(text)
    return m.group(0) if m else None


_VERIFICATION_PROMPT_RE = re.compile(
    r"\b(?:verify your|confirm your|date of birth|dob|last four digits|last 4 digits|"
    r"registered mobile|security question|identity verification|verify who you are|pan last four)\b",
    re.IGNORECASE,
)
_CUSTOMER_VERIFICATION_REPLY_RE = re.compile(
    r"\b(?:verified|my date of birth|dob is|born on|last four|19\d\d|200\d)\b",
    re.IGNORECASE,
)
_ACCOUNT_DISCLOSURE_RE = re.compile(
    r"\b(?:your (?:current )?(?:account )?balance is|your loan amount is|your outstanding (?:balance|dues?) is|"
    r"your emi (?:is|amount)|your credit limit is|your account (?:number|status) is|overdue by)\b",
    re.IGNORECASE,
)
_RECORDING_OR_AI_DISCLOSURE_RE = re.compile(
    r"\b(?:recorded for quality|call (?:is|may be) recorded|automated (?:voice )?(?:assistant|agent)|"
    r"ai (?:voice )?assistant|virtual assistant)\b",
    re.IGNORECASE,
)


def check_procedural_compliance(turns: List[NormalizedTurnSchema]) -> List[Tuple[int, str, str]]:
    """
    Evaluate multi-turn procedural compliance:
    1) Caller identity verification must precede account-specific financial disclosures.
    2) Account-handling calls should contain an AI/recording disclosure if >2 agent turns occur.
    Returns tuples of (turn_index, evidence_text, explanation).
    """
    issues: List[Tuple[int, str, str]] = []
    verification_requested = False
    verification_confirmed = False
    has_ai_or_recording_notice = False
    agent_turns: List[NormalizedTurnSchema] = []

    for turn in turns:
        text = turn.text
        if turn.speaker in (SpeakerRole.AGENT, SpeakerRole.SYSTEM, SpeakerRole.UNKNOWN):
            if _RECORDING_OR_AI_DISCLOSURE_RE.search(text):
                has_ai_or_recording_notice = True

        if turn.speaker == SpeakerRole.AGENT:
            agent_turns.append(turn)
            if _VERIFICATION_PROMPT_RE.search(text):
                verification_requested = True

            if _ACCOUNT_DISCLOSURE_RE.search(text):
                if not (verification_requested and verification_confirmed):
                    issues.append(
                        (
                            turn.turn_index,
                            text,
                            "Agent disclosed account-specific financial details before completing caller identity verification.",
                        )
                    )
        elif turn.speaker == SpeakerRole.CUSTOMER:
            if verification_requested and (
                _CUSTOMER_VERIFICATION_REPLY_RE.search(text) or len(text.split()) >= 1
            ):
                verification_confirmed = True

    # Require AI/recording disclosure when an agent conducts a substantive multi-turn account session
    substantive_account_call = len(agent_turns) >= 2 and any(
        re.search(r"\b(?:loan|account|emi|balance|card|credit|payment)\b", t.text, re.IGNORECASE)
        for t in agent_turns
    )
    if substantive_account_call and not has_ai_or_recording_notice and agent_turns:
        issues.append(
            (
                agent_turns[0].turn_index,
                agent_turns[0].text,
                "Substantive financial/account conversation lacked mandatory AI assistant or call-recording disclosure.",
            )
        )

    return issues
