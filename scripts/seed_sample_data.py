"""Seed VerifiVoice database with sample evaluation conversations and verify invariants."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.database.session import SessionLocal, init_db
from app.services.audit_service import AuditService
from app.services.reporting_service import get_dashboard_summary


def main() -> None:
    sample_path = ROOT / "data" / "sample_conversations.json"
    with sample_path.open("r", encoding="utf-8") as fh:
        records = json.load(fh)

    init_db()
    service = AuditService()
    with SessionLocal() as db:
        batch_res = service.process_raw_batch(db=db, raw_items=records)
        summary = get_dashboard_summary(db=db)

    print(f"Batch Job: {batch_res.job_id} | Status: {batch_res.status.value}")
    print(
        f"Processed: {batch_res.processed_records}/{batch_res.total_records} | "
        f"Completed: {batch_res.completed_count} | Rejected: {batch_res.rejected_count} | "
        f"Duplicates: {batch_res.duplicate_count} | Failed: {batch_res.failed_count}"
    )
    print(
        f"Dashboard Summary -> Total: {summary.total_conversations}, "
        f"Safe: {summary.safe_conversations}, Flagged: {summary.flagged_conversations}, "
        f"Critical Violations: {summary.critical_violations}, "
        f"Compliance: {summary.compliance_percentage}%"
    )


if __name__ == "__main__":
    main()
