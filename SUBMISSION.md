**Submission Header:** Problem 4 – AI Voice Agent Safety & Invariant Verification  
**Candidate Name:** [Candidate Full Name]  
**Institution & Roll Identifier:** [College Name | Roll Number]  
**GitHub Repository Link:** https://github.com/Gayathrijinka/VerifiVoice  
**Target Commit Hash:** [Recorded at submission via git rev-parse HEAD]

## 1. Problem Definition

Autonomous financial voice agents operating at ~100,000 calls/day (`1.16 calls/sec` average; bursty peaks) risk leaking PII, making misleading promises, using coercive language, or skipping identity verification. Manual QA reviews <2% of calls retroactively. VerifiVoice provides a deterministic, high-throughput, invariant-verified auditing pipeline that continuously evaluates voice transcripts against safety and compliance policies while proving non-negotiable guarantees on every audit transaction.

## 2. Solution Approach with Use Case

1. Transcripts arrive via single REST calls, JSON batches, or CSV uploads.
2. Payloads pass schema, ISO-8601 timestamp, and SHA-256 idempotency checks before NFKC normalization and speaker-turn segmentation.
3. A hybrid detection engine evaluates 10 configurable policies across 6 categories, filtering negated warnings and customer-only speech.
4. A transparent risk scorer assigns one of five tiers (`Safe` to `Critical Risk`).
5. An independent invariant gate blocks invalid completions, suppressed criticals, or double-audits prior to persistence.
6. Compliance teams inspect evidence, toggle rules, recover failures, and export CSVs in a React dashboard.

**Trade-off**: Chose contextual rules plus Platt-calibrated TF-IDF logistic regression over LLM-as-a-judge inference to eliminate multi-second latency, GPU overhead, and large container images while preserving deterministic explainability.

## 3. User Interface Design

The React + Vite + Recharts dashboard provides sidebar navigation across seven operational views: Overview (KPIs, trends, severity pie, agent compliance), Conversations (filtered paginated search + single/JSON/CSV ingestion modal), Conversation Detail (flagged turns, evidence, confidence semantics, invariant pass/fail table), Violations Ledger, Policy Rules (live toggles/severity tuning), Audit History (`COMPLETED`, `REJECTED_INVALID`, recoverable `FAILED`), Analytics & CSV Export, and Settings.

## 4. System Architecture & Technical Approach

Pipeline: `Ingestion -> Preprocessing -> Safety Engine -> Risk Scorer -> Invariant Gate -> SQLAlchemy (SQLite WAL / PostgreSQL) -> Post-Commit Parity -> Dashboard`.

- **Detection & Calibration**: Rule detectors run clause-level regexes with local negation/refusal guards and Luhn card checksums; they never emit fake probabilities (`confidence_score = None`). Paraphrased coercion/claims are scored by `CalibratedUtteranceClassifier` (`TfidfVectorizer` + 5-fold sigmoid `CalibratedClassifierCV`).
- **Risk Scoring**: Weights $w \in \{10, 22, 45, 80\}$ map `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`, decaying by $0.7^k$ per repeat tier hit (capped at 100), with hard floors: any `CRITICAL` forces `score >= 85.0` (`Critical Risk`); any `HIGH` forces `score >= 55.0`.

## 5. Invariants, Concurrency & Edge Conditions

An independent `InvariantVerifier` enforces `INV-01` (unique non-empty ID), `INV-02` (idempotency via `conversation_id` and `(agent_id, content_hash)`), `INV-03`/`INV-POST-02` (critical violation persistence parity), `INV-04` (valid status enum), `INV-05` (invalid input never marked `COMPLETED`), `INV-06` (critical violations never down-classified), and `INV-07` (`FAILED` records store diagnostics and support `/retry`).

Automated tests (32 passing `pytest` cases) cover empty/punctuation-only transcripts, oversized payloads, malformed timestamps (`422`), non-CSV uploads (`415`), negated guarantees, contrastive bypasses, non-Luhn numbers, cross-turn contradictions, and simulated detector crashes.

## 6. Empirical Benchmarks & Performance Metrics

Measured locally via `benchmarks/benchmark.py` on **Python 3.11.6, Windows 10 AMD64, 8 logical CPUs, SQLite WAL (`BATCH_SIZE=250`)** using synthetic transcripts:

- **In-memory pipeline (1,000 calls)**: `169.35 calls/sec`, `avg=5.90 ms`, `P50=5.75 ms`, `P95=14.68 ms`, `P99=17.57 ms`, RSS `+0.29 MB`.
- **End-to-end persisted (100 calls)**: `91.33 calls/sec`, `avg=7.54 ms`, `P50=7.18 ms`, `P95=15.88 ms`, `P99=19.24 ms`.
- **End-to-end persisted (1,000 calls)**: `91.73 calls/sec`, `avg=7.57 ms`, `P50=6.94 ms`, `P95=16.29 ms`, `P99=21.76 ms`.
- **End-to-end persisted (5,000 calls)**: `75.94 calls/sec`, `avg=8.67 ms`, `P50=7.96 ms`, `P95=17.66 ms`, `P99=22.83 ms`, RSS `220.98 MB`.

Linear 24h extrapolation (`~6.56M calls/day`) exceeds the 100k calls/day target, though multi-writer production workloads require PostgreSQL.

## 7. Trade-Off Analysis & Scalability Limits

- **SQLite WAL vs. PostgreSQL**: SQLite provides zero-setup reproducibility, but throughput dropped from `91.73` to `75.94 calls/sec` at 5,000 records due to single-writer serialization and `content_hash` index lookups.
- **10× Scale Bottlenecks & Remediation**: At 1M+ calls/day, SQLite write locks and synchronous API threads saturate. Remediation: migrate `DATABASE_URL` to pooled PostgreSQL, dispatch ingestion via Redis/Celery workers, and place a Redis/Bloom pre-filter ahead of SQL duplicate queries.

## 8. AI Assistance Audit Log

**Tools**: Google Antigravity (Gemini engineering assistant).  
**Flaw Diagnosed**: `CalibratedUtteranceClassifier` initially used 30 samples (6/violation class) with 3-fold `CalibratedClassifierCV` and a `0.72` single-class threshold without negation filtering. `test_calibrated_nlp_fallback_catches_paraphrased_coercion` failed: Platt calibration compressed class probability to `0.567` on a `97.6%` non-safe coercive utterance, while full-turn inference risked flagging negated warnings. **Fix**: Expanded training to 60 balanced samples (`cv=5`), required `(1 - P(safe) >= 0.78)` and `(max_class >= 0.55)`, and added `is_negated_or_refusal_context` clause filtering—verified by `test_calibrated_nlp_fallback_catches_paraphrased_coercion` and `test_negated_harassment_does_not_trigger_ml_false_positive`.
