# VerifiVoice Architecture

## 1. End-to-End Processing Pipeline

```mermaid
flowchart LR
    A["Ingestion API\n(Single / JSON Batch / CSV)"] --> B["Pydantic Schema\n& Timestamp Validation"]
    B --> C["Idempotency Check\n(conversation_id & content_hash)"]
    C -->|Duplicate| D["Return Canonical Audit\n(is_duplicate=true)"]
    C -->|New| E["Module 2: Preprocessing\n(NFKC, Segmentation, Lang)"]
    E -->|Invalid / Empty| F["REJECTED_INVALID\n(INV-05 Enforced)"]
    E -->|Valid| G["Module 3: Hybrid Detection\n(Rules + Context + Calibrated NLP)"]
    G --> H["Module 5: Risk Scorer\n(5 Tiers + Safety Floors)"]
    H --> I["Module 4: Invariant Gate\n(INV-01..07 Pre-Commit)"]
    I --> J["SQLAlchemy Persistence\n(SQLite WAL / PostgreSQL)"]
    J --> K["Post-Commit Parity\n(INV-POST-01..02)"]
    K --> L["Reporting, CSV Export\n& React Dashboard"]
```

## 2. Module Responsibilities

| Layer | Directory / File | Responsibility |
|---|---|---|
| API & Routing | `backend/app/api/routes.py` | REST endpoints, pagination, CSV upload/download, health & settings |
| Configuration | `backend/app/core/config.py`, `enums.py` | Environment settings, canonical enums (`ProcessingStatus`, `SeverityLevel`, `RiskLevel`) |
| Preprocessing | `backend/app/utils/text_preprocessing.py` | Unicode NFKC normalization, control-char filtering, speaker turn parsing, SHA-256 `content_hash` |
| Policy Registry | `backend/app/detection/policies.yaml`, `services/policy_service.py` | Configurable rules across 6 safety/compliance domains with DB toggle/severity overrides |
| Safety Engine | `backend/app/detection/engine.py`, `context_analyzer.py`, `ml_classifier.py` | Clause negation suppression, Luhn/regex PII checks, procedural sequence checks, Platt-calibrated fallback classifier |
| Risk Scoring | `backend/app/detection/risk_scorer.py` | Diminishing severity aggregation (`LOW=10`, `MEDIUM=22`, `HIGH=45`, `CRITICAL=80`) + hard floors (`CRITICAL >= 85`, `HIGH >= 55`) |
| Invariant Gate | `backend/app/invariants/verifier.py` | Independent pre-commit and post-commit verifier enforcing `INV-01`..`INV-07` and DB parity |
| Persistence | `backend/app/database/session.py`, `models/entities.py` | SQLAlchemy 2.0 ORM, SQLite WAL pragmas, PostgreSQL-compatible schema |
| Orchestration | `backend/app/services/audit_service.py`, `reporting_service.py` | Single & chunked batch audits, failure recovery (`FAILED` -> `/retry`), KPI aggregation, CSV streaming |
| Dashboard | `frontend/src/` | React 18 + Vite + Recharts UI (Overview, Conversations, Detail View, Violations, Policies, Audit History, Analytics, Settings) |

## 3. Data Model Summary

- **`conversations`**: Canonical normalized transcript, segmented turns JSON, `content_hash`, language, and call timestamp.
- **`audit_records`**: 1:1 canonical audit per `conversation_id`, storing `processing_status`, `risk_level`, `risk_score`, `score_breakdown_json`, `invariant_checks_json`, `latency_ms`, and `error_message`.
- **`violations`**: Individual findings linked via FK to `audit_records` with `rule_id`, `category`, `severity`, `evidence_text`, `explanation`, `detection_method`, and optional calibrated `confidence_score`.
- **`batch_jobs`**: Progress counters (`total_records`, `processed_records`, `completed_count`, `rejected_count`, `duplicate_count`, `failed_count`).
- **`policy_rule_states`**: Runtime rule enablement and severity overrides synced from `policies.yaml`.

## 4. Scalability Design (100,000 Calls/Day Target)

- **Workload Profile**: 100,000 calls/day averages `1.16 calls/sec` (or `~10–30 calls/sec` during peak business hours).
- **Optimizations**:
  - Singleton `SafetyDetectionEngine` avoids re-fitting TF-IDF/LogisticRegression per request.
  - SQLite `WAL` mode (`PRAGMA journal_mode=WAL; synchronous=NORMAL`) + chunked batch commits (`BATCH_SIZE=250`).
  - Indexed queries on `conversation_id`, `agent_id`, `content_hash`, `processing_status`, `severity`, and `audited_at`.
  - Clean `DATABASE_URL` abstraction allows zero-code-change migration to PostgreSQL + horizontal API workers.
