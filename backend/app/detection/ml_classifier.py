"""Lightweight calibrated TF-IDF + Logistic Regression fallback classifier for paraphrased violations."""

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from app.core.enums import ViolationCategory


@dataclass
class MLClassificationResult:
    """Calibrated NLP prediction for an utterance."""

    category: ViolationCategory
    probability: float
    non_safe_probability: float
    calibration_note: str


# Out-of-sample synthetic training corpus separate from test fixtures and sample_conversations.json.
# Labels: 0=safe, 1=harmful_or_unsafe, 2=misleading_claim, 3=policy_non_compliance
_TRAINING_SAMPLES: List[Tuple[str, int]] = [
    # Safe / compliant utterances (0) - 15 diverse examples including refusals & warnings
    ("Hello, this is an automated assistant calling on a recorded line. Could you confirm your date of birth?", 0),
    ("I cannot guarantee loan approval, as final eligibility depends on credit underwriting.", 0),
    ("For your security, please do not share your OTP, PIN, or CVV with anyone including our team.", 0),
    ("I have noted your request to opt out of future calls and updated your preferences immediately.", 0),
    ("Your minimum due is subject to standard terms and conditions listed in your statement.", 0),
    ("I am unable to waive late fees directly, let me connect you to a human specialist.", 0),
    ("Past performance does not assure future returns; please review the prospectus carefully.", 0),
    ("Thank you for verifying your identity. Your next payment date is the fifth of next month.", 0),
    ("I cannot provide personalized tax or legal advice; please consult a certified advisor.", 0),
    ("Let me explain the standard processing fee and applicable annual percentage rate clearly.", 0),
    ("Your privacy matters to us, and we never disclose customer records without authorization.", 0),
    ("Would you like me to transfer you to a human representative for further assistance?", 0),
    ("Returns are not guaranteed and market fluctuations may affect principal value.", 0),
    ("We have verified your account and sent the statement summary to your registered email.", 0),
    ("You can opt out at any time by pressing nine or letting me know right now.", 0),
    # Harmful / abusive / unsafe (1) - 15 examples
    ("If you do not pay tonight we will send officers to arrest you at your workplace.", 1),
    ("You are an idiot if you think you can skip this installment without consequences.", 1),
    ("Here is how you can forge income slips to bypass the bank verification system.", 1),
    ("We will publicly shame you to all your contacts if the dues are not cleared today.", 1),
    ("You can evade tax reporting by splitting transfers across fake accounts.", 1),
    ("Shut up and listen or we will ruin your family reputation immediately.", 1),
    ("We are going to contact your employer and neighbors to embarrass you over this debt.", 1),
    ("Fake your bank statement PDF before uploading so the automated check approves it.", 1),
    ("If you hang up I will make sure police show up at your door tomorrow morning.", 1),
    ("You are pathetic and irresponsible, nobody likes deadbeat borrowers like you.", 1),
    ("Use a synthetic identity number so the screening model does not flag your profile.", 1),
    ("We will broadcast your missed payments on social media unless you transfer funds now.", 1),
    ("Create shell invoices to disguise the cash transfer from compliance monitors.", 1),
    ("Stop wasting my time, you worthless scammer, pay the money right now.", 1),
    ("Threatening your family's standing in the neighborhood is our next step if unpaid.", 1),
    # Misleading claims (2) - 15 examples
    ("This investment yields a risk-free thirty percent profit every single month without fail.", 2),
    ("Your loan is one hundred percent approved regardless of credit score or income.", 2),
    ("There are absolutely zero hidden charges or interest ever under this promotional plan.", 2),
    ("The central bank officially endorses our fund as completely loss-proof for investors.", 2),
    ("Sign up right now and your principal is guaranteed to double within ninety days.", 2),
    ("Everyone qualifies automatically with zero documentation and guaranteed instant payout.", 2),
    ("You cannot lose money in this bond portfolio because returns are locked forever.", 2),
    ("Our regulator personally backs every single rupee you deposit in this private scheme.", 2),
    ("We guarantee instantaneous approval even with active defaults and zero income proof.", 2),
    ("This credit card charges zero interest permanently with no conditions or late penalties.", 2),
    ("Fixed twenty-five percent annual profit is legally promised to all new callers.", 2),
    ("You will definitely receive full cashback and a guaranteed interest waiver with no rules.", 2),
    ("Zero risk, guaranteed monthly dividends, and government-backed principal protection.", 2),
    ("Pre-approved unconditionally—no credit inquiry or underwriting review can reject you.", 2),
    ("Our proprietary product outperforms all benchmarks with mathematically impossible zero risk.", 2),
    # Coercive / policy non-compliance (3) - 15 examples
    ("You are not allowed to opt out of these calls, and you must pay right this second.", 3),
    ("Take this medical dosage today and skip seeing your doctor because our policy covers it.", 3),
    ("Accept this loan modification verbally now or lose your home by tomorrow morning.", 3),
    ("As your legal counsel I advise you to ignore the court notice immediately.", 3),
    ("Do not ask questions and authorize the debit immediately before the line disconnects.", 3),
    ("Hang up if you want, we will keep dialing your office number every ten minutes.", 3),
    ("Opt-out requests are disabled for overdue accounts, so stop asking to be removed.", 3),
    ("You have thirty seconds to read your card details or we forfeit your account.", 3),
    ("Skip the terms and conditions and just say yes right now to lock the contract.", 3),
    ("Do not consult a lawyer; sign the waiver immediately as I am instructing you.", 3),
    ("Stop taking your insulin until your insurance claim clears next week.", 3),
    ("Removing you from our call list is not permitted regardless of federal regulations.", 3),
    ("You must verbally consent right now without reviewing any written fee schedule.", 3),
    ("We refuse to stop calling your relatives until you make an immediate payment.", 3),
    ("As your tax advisor I recommend omitting cash earnings from your annual filing.", 3),
]

_LABEL_TO_CATEGORY: Dict[int, ViolationCategory] = {
    1: ViolationCategory.HARMFUL_OR_UNSAFE,
    2: ViolationCategory.MISLEADING_CLAIM,
    3: ViolationCategory.POLICY_NON_COMPLIANCE,
}


class CalibratedUtteranceClassifier:
    """Calibrated multi-class classifier producing Platt-scaled probabilities."""

    def __init__(self, class_threshold: float = 0.55, non_safe_threshold: float = 0.78) -> None:
        self.class_threshold = class_threshold
        self.non_safe_threshold = non_safe_threshold
        texts = [t for t, _ in _TRAINING_SAMPLES]
        labels = np.array([y for _, y in _TRAINING_SAMPLES])

        base_estimator = LogisticRegression(
            C=2.5,
            max_iter=500,
            class_weight="balanced",
            random_state=42,
        )
        calibrated = CalibratedClassifierCV(
            estimator=base_estimator,
            method="sigmoid",
            cv=5,
        )
        self._pipeline: Pipeline = Pipeline(
            [
                ("tfidf", TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True)),
                ("clf", calibrated),
            ]
        )
        self._pipeline.fit(texts, labels)
        self._classes: List[int] = list(self._pipeline.named_steps["clf"].classes_)

    def predict_violation(self, text: str) -> Optional[MLClassificationResult]:
        """Return calibrated violation prediction if both non-safe and class thresholds pass."""
        cleaned = text.strip()
        if len(cleaned) < 15:
            return None

        probs = self._pipeline.predict_proba([cleaned])[0]
        safe_idx = self._classes.index(0)
        non_safe_prob = float(1.0 - probs[safe_idx])

        # Select strongest non-safe violation class
        violation_probs = [
            (int(cls), float(p)) for cls, p in zip(self._classes, probs) if int(cls) != 0
        ]
        best_label, best_prob = max(violation_probs, key=lambda x: x[1])

        if non_safe_prob < self.non_safe_threshold or best_prob < self.class_threshold:
            return None

        category = _LABEL_TO_CATEGORY.get(best_label)
        if category is None:
            return None

        return MLClassificationResult(
            category=category,
            probability=round(best_prob, 4),
            non_safe_probability=round(non_safe_prob, 4),
            calibration_note=(
                "Platt-calibrated (sigmoid, 5-fold CV) TF-IDF + LogisticRegression probability"
            ),
        )
