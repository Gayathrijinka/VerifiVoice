"""Shared FastAPI dependencies for service singletons."""

from functools import lru_cache

from app.services.audit_service import AuditService


@lru_cache(maxsize=1)
def get_audit_service() -> AuditService:
    """Return cached AuditService singleton so ML classifier is initialized once."""
    return AuditService()
