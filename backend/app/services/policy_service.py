"""Policy configuration synchronization and management service."""

from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import SeverityLevel, ViolationCategory
from app.detection.engine import load_policies_from_yaml
from app.models.entities import PolicyRuleState
from app.schemas.analytics import PolicyResponse, PolicyUpdateRequest


def sync_default_policies(db: Session) -> None:
    """Ensure all YAML-defined policy rules exist in the policy_rule_states table."""
    yaml_policies = load_policies_from_yaml()
    existing_ids = set(db.scalars(select(PolicyRuleState.rule_id)).all())

    created = False
    for rule_id, policy in yaml_policies.items():
        if rule_id not in existing_ids:
            db.add(
                PolicyRuleState(
                    rule_id=policy.rule_id,
                    name=policy.name,
                    category=policy.category.value,
                    severity=policy.severity.value,
                    enabled=policy.enabled,
                    description=policy.description,
                    updated_at=datetime.now(timezone.utc),
                )
            )
            created = True
    if created:
        db.commit()


def get_policy_overrides(db: Session) -> Dict[str, Tuple[bool, Optional[SeverityLevel]]]:
    """Return active enablement and severity overrides keyed by rule_id."""
    rows = db.scalars(select(PolicyRuleState)).all()
    return {
        row.rule_id: (row.enabled, SeverityLevel(row.severity))
        for row in rows
    }


def list_policies(db: Session) -> List[PolicyResponse]:
    """List all configured policies sorted by rule_id."""
    sync_default_policies(db)
    rows = db.scalars(select(PolicyRuleState).order_by(PolicyRuleState.rule_id)).all()
    return [
        PolicyResponse(
            rule_id=r.rule_id,
            name=r.name,
            category=ViolationCategory(r.category),
            severity=SeverityLevel(r.severity),
            enabled=r.enabled,
            description=r.description,
            updated_at=r.updated_at,
        )
        for r in rows
    ]


def update_policy(db: Session, rule_id: str, payload: PolicyUpdateRequest) -> Optional[PolicyResponse]:
    """Update a policy rule's active state, severity, or description."""
    sync_default_policies(db)
    row = db.get(PolicyRuleState, rule_id)
    if not row:
        return None
    if payload.enabled is not None:
        row.enabled = payload.enabled
    if payload.severity is not None:
        row.severity = payload.severity.value
    if payload.description is not None:
        row.description = payload.description
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return PolicyResponse(
        rule_id=row.rule_id,
        name=row.name,
        category=ViolationCategory(row.category),
        severity=SeverityLevel(row.severity),
        enabled=row.enabled,
        description=row.description,
        updated_at=row.updated_at,
    )
