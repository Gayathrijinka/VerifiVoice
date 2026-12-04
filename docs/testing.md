# VerifiVoice Testing & Verification Strategy

## 1. Test Categories

1. **Unit Tests (`test_preprocessing.py`, `test_detection_and_risk.py`)**
   - Unicode NFKC normalization, control-character sanitization, and speaker turn segmentation.
   - Empty, punctuation-only, and oversized transcript rejection.
   - Deterministic `content_hash` generation and basic language detection.
   - All 6 policy categories (`harmful_or_unsafe`, `privacy_violation`, `confidential_disclosure`, `misleading_claim`, `policy_non_compliance`, `procedural_failure`).
   - Strict separation between rule outputs (`confidence_score=None`) and Platt-calibrated NLP probabilities.
   - Risk scoring thresholds and hard safety floors (`CRITICAL -> Critical Risk >= 85`, `HIGH -> High Risk >= 55`).

2. **Invariant Proofs (`test_invariants.py`)**
   - `INV-01`: Rejects blank/missing `conversation_id`.
   - `INV-02`: Prevents unintentional double-auditing on duplicate ID or duplicate `(agent_id, content_hash)`.
   - `INV-03` & `INV-POST-02`: Verifies exact database persistence parity for all `CRITICAL` violations.
   - `INV-04`: Enforces canonical `ProcessingStatus` lifecycle states.
   - `INV-05`: Proves invalid/empty inputs can never transition to `COMPLETED`.
   - `INV-06`: Proves `CRITICAL` violations cannot be down-classified below `Critical Risk` or `score < 85.0`.
   - `INV-07`: Simulates detector failure via monkeypatch, verifies `FAILED` visibility with `error_message`, and verifies recovery via `retry_failed_audit`.

3. **Adversarial & Edge-Case Tests (`test_detection_and_risk.py`, `test_api_integration.py`)**
   - **Negation / Safety Warning Suppression**: *"We cannot guarantee approval"* and *"Never share your OTP or PIN"* do not trigger false positives.
   - **Contrastive Bypass**: *"I normally cannot promise terms, however your loan is 100% guaranteed approval"* triggers `CLAIM_001`.
   - **Non-Luhn Digit Suppression**: 16-digit ticket reference `1234567890123450` is ignored; Luhn-valid `4111 1111 1111 1111` triggers `PII_001`.
   - **Cross-Turn Contradiction**: *"zero fees at all"* followed by *"processing fee of 2%"* triggers `CLAIM_002`.
   - **Negated ML False-Positive Guard**: *"We will never publicly shame you"* is suppressed prior to calibrated NLP scoring.
   - **Malformed Payloads**: Bad ISO timestamps (`422`), non-CSV uploads (`415`), and mixed valid/empty/malformed batch items.

## 2. Running the Suite

```bash
pytest
```

All 32 tests run against isolated temporary SQLite WAL databases (`tmp_path`) so test runs remain deterministic and side-effect free.
