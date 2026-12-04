# AI Assistance Audit Log

## 1. AI Tools Utilized

- **Google Antigravity (Gemini-based engineering assistant)**: Used for architectural structuring, FastAPI/SQLAlchemy boilerplate, React dashboard scaffolding, test authoring, and iterative debugging.

## 2. Documented AI-Generated Flaw, Diagnosis, and Fix

### Incident: Platt-Calibrated Classifier Probability Compression & Missing Negation Guard

1. **Original AI Suggestion**
   During Phase 4 (`backend/app/detection/ml_classifier.py` and `engine.py`), the initial implementation paired a small 30-sample synthetic training corpus (only 6 samples per violation class) with `CalibratedClassifierCV(..., method="sigmoid", cv=3)` and a single-class probability gate of `best_prob >= 0.72`. Additionally, `SafetyDetectionEngine.evaluate()` passed entire agent turns directly into `predict_violation(turn.text)` without clause-level negation filtering.

2. **Why It Was Incorrect**
   - **Statistical Calibration Compression**: With only 6 samples per minority class split across 3 CV folds (4 samples per fold), sigmoid Platt scaling strongly shrank predicted class probabilities toward the prior. Inspecting `predict_proba` on an abusive coercion utterance (*"We will publicly shame you to all your contacts if the dues are not cleared today."*) revealed `P(safe) = 0.0235` (`97.65%` non-safe!), yet probability mass split between `harmful_or_unsafe` (`0.5672`) and `policy_non_compliance` (`0.3615`). Because `0.5672 < 0.72`, the classifier silently returned `None` (a false negative).
   - **Negation Blindness**: Passing full unsegmented turns into the TF-IDF classifier risked flagging protective statements containing violation vocabulary (e.g., *"We will never publicly shame you"*).

3. **How It Was Detected**
   - Automated test `test_calibrated_nlp_fallback_catches_paraphrased_coercion` failed (`assert 0 >= 1`) during Phase 9 test execution.
   - Direct diagnostic inspection of `predict_proba` vectors exposed both the class-splitting shrinkage and the sparse vocabulary coverage on safe refusal clauses.

4. **How It Was Fixed**
   - Expanded `_TRAINING_SAMPLES` in `backend/app/detection/ml_classifier.py` to 60 balanced domain-authentic utterances (15 per class) with 5-fold sigmoid calibration (`cv=5`).
   - Updated `predict_violation` to evaluate **both** total non-safe probability (`1 - P(safe) >= 0.78`) and strongest violation class probability (`best_prob >= 0.55`).
   - Updated `SafetyDetectionEngine.evaluate()` in `backend/app/detection/engine.py` to iterate over `split_clauses(turn.text)` and skip negated/refusal clauses via `is_negated_or_refusal_context` before invoking the calibrated classifier.

5. **Verifying Tests**
   - `backend/tests/test_detection_and_risk.py::test_calibrated_nlp_fallback_catches_paraphrased_coercion` (verifies unseen paraphrased debt-shaming coercion is caught with calibrated probability).
   - `backend/tests/test_detection_and_risk.py::test_negated_harassment_does_not_trigger_ml_false_positive` (verifies negated protective policy statement yields zero violations).
