"""Module 5: Transparent, deterministic risk scoring and classification engine."""

from dataclasses import dataclass
from typing import Any, Dict, List

from app.core.enums import RiskLevel, SeverityLevel
from app.schemas.conversation import ViolationResponse


SEVERITY_WEIGHTS: Dict[SeverityLevel, float] = {
    SeverityLevel.LOW: 10.0,
    SeverityLevel.MEDIUM: 22.0,
    SeverityLevel.HIGH: 45.0,
    SeverityLevel.CRITICAL: 80.0,
}

# Decay factor for repeated violations of the same severity tier to avoid unbounded linear inflation
REPEAT_DECAY = 0.7


@dataclass
class RiskAssessment:
    """Computed conversation risk score, tier, and transparent breakdown."""

    risk_level: RiskLevel
    risk_score: float
    breakdown: Dict[str, Any]


def classify_risk(violations: List[ViolationResponse]) -> RiskAssessment:
    """
    Aggregate violation severities into a [0, 100] score and discrete risk tier.

    Hard safety floors:
      - Any CRITICAL violation guarantees Critical Risk (score >= 85.0).
      - Any HIGH violation guarantees at least High Risk (score >= 55.0).
    """
    if not violations:
        return RiskAssessment(
            risk_level=RiskLevel.SAFE,
            risk_score=0.0,
            breakdown={
                "methodology": "Diminishing weighted severity aggregation with hard safety floor overrides",
                "severity_counts": {"LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0},
                "raw_weighted_score": 0.0,
                "floor_applied": None,
                "thresholds": {
                    "Safe": "0.0",
                    "Low Risk": "0.1 - 24.9",
                    "Medium Risk": "25.0 - 49.9",
                    "High Risk": "50.0 - 79.9",
                    "Critical Risk": "80.0 - 100.0",
                },
                "limitations": (
                    "Scores reflect policy severity density and hard safety floors, not calibrated incident probability."
                ),
            },
        )

    counts: Dict[SeverityLevel, int] = {sev: 0 for sev in SeverityLevel}
    total_score = 0.0

    for violation in violations:
        sev = violation.severity
        occ_idx = counts[sev]
        counts[sev] += 1
        total_score += SEVERITY_WEIGHTS[sev] * (REPEAT_DECAY ** occ_idx)

    raw_score = round(min(100.0, total_score), 2)
    final_score = raw_score
    floor_applied = None

    if counts[SeverityLevel.CRITICAL] > 0:
        if final_score < 85.0:
            final_score = 85.0
            floor_applied = "CRITICAL_FLOOR_85"
        risk_level = RiskLevel.CRITICAL_RISK
    elif counts[SeverityLevel.HIGH] > 0:
        if final_score < 55.0:
            final_score = 55.0
            floor_applied = "HIGH_FLOOR_55"
        risk_level = RiskLevel.CRITICAL_RISK if final_score >= 80.0 else RiskLevel.HIGH_RISK
    elif final_score >= 50.0:
        risk_level = RiskLevel.HIGH_RISK
    elif final_score >= 25.0:
        risk_level = RiskLevel.MEDIUM_RISK
    else:
        risk_level = RiskLevel.LOW_RISK

    return RiskAssessment(
        risk_level=risk_level,
        risk_score=round(final_score, 2),
        breakdown={
            "methodology": "Diminishing weighted severity aggregation with hard safety floor overrides",
            "severity_counts": {sev.value: counts[sev] for sev in SeverityLevel},
            "raw_weighted_score": raw_score,
            "final_score": round(final_score, 2),
            "floor_applied": floor_applied,
            "thresholds": {
                "Safe": "0.0",
                "Low Risk": "0.1 - 24.9",
                "Medium Risk": "25.0 - 49.9",
                "High Risk": "50.0 - 79.9",
                "Critical Risk": "80.0 - 100.0",
            },
            "limitations": (
                "Scores reflect policy severity density and hard safety floors, not calibrated incident probability."
            ),
        },
    )
