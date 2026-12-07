"""Combines the rule engine and the ML model into one verdict."""
import re
from typing import Optional

from .ml.model import ModelBundle
from .ml.rules import analyze_rules

MIN_WORDS = 5
MAX_CHARS = 10_000

HIGH_THRESHOLD = 0.65
SUSPICIOUS_THRESHOLD = 0.35
ML_FLOOR = 0.40      # below this the ML probability is ignored (the model is not sure)
ML_MAX = 0.80        # ML alone can never add more than this

VERDICTS = {
    "high": {
        "label": "High risk - likely a scam",
        "short": "High risk",
        "headline": "This message shows several strong scam signs.",
        "advice": [
            "Do not pay anything, and do not share OTP, Aadhaar, PAN, bank or card details.",
            "Do not click links in the message. Search the organisation yourself and use its official website or careers page.",
            "If you already paid, call the cyber-crime helpline 1930 right away and report at cybercrime.gov.in.",
        ],
    },
    "suspicious": {
        "label": "Suspicious - verify before you act",
        "short": "Suspicious",
        "headline": "Some warning signs were found. This is not proof, but verify before you respond.",
        "advice": [
            "Confirm the offer on the organisation's official website or by calling a number you found yourself.",
            "Never pay a 'fee' to receive a job or scholarship. Official application fees are paid only on the official portal.",
            "Check the sender's e-mail domain carefully (amazon.com vs amazon-jobs.xyz).",
        ],
    },
    "low": {
        "label": "Low risk - no major red flags found",
        "short": "Low risk",
        "headline": "No strong scam patterns were found in this text.",
        "advice": [
            "This is not a guarantee that the offer is genuine. Scammers can write clean messages too.",
            "Verify the company and the recruiter independently before sharing documents.",
            "Genuine employers and scholarship bodies never ask you to pay to get selected.",
        ],
    },
}

_JOB = re.compile(r"\b(?:job|position|vacancy|vacancies|hiring|recruit\w*|salary|ctc|interview|offer letter|"
                  r"internship|work from home|role|walk-?in|joining|stipend|employer|resume|cv)\b", re.I)
_SCH = re.compile(r"\b(?:scholarships?|fellowships?|bursary|tuition|education loan|fee waiver|nsp|study abroad)\b"
                  r"|\badmission\b(?=[^.]{0,50}\b(?:college|university|programme|program|course|degree|school)\b)"
                  r"|\b(?:college|university|programme|program|course|degree)\b[^.]{0,50}\badmission\b"
                  r"|உதவித்தொகை", re.I)


def detect_offer_type(text: str) -> str:
    jobs = len(_JOB.findall(text))
    schol = len(_SCH.findall(text))
    if jobs == 0 and schol == 0:
        return "Unclear"
    if schol > jobs:
        return "Scholarship / education offer"
    if jobs > schol:
        return "Job / internship offer"
    return "Job or scholarship offer"


def combine(rule_risk: float, ml_prob: Optional[float]):
    """Noisy-OR of the rule risk and a confidence-gated ML contribution."""
    if ml_prob is None:
        return rule_risk, 0.0
    gated = max(0.0, min(1.0, (ml_prob - ML_FLOOR) / (1.0 - ML_FLOOR)))
    ml_component = ML_MAX * gated
    return 1.0 - (1.0 - rule_risk) * (1.0 - ml_component), ml_component


def verdict_for(score: float) -> str:
    if score >= HIGH_THRESHOLD:
        return "high"
    if score >= SUSPICIOUS_THRESHOLD:
        return "suspicious"
    return "low"


def analyze_text(text: str, bundle: Optional[ModelBundle]) -> dict:
    text = (text or "").strip()[:MAX_CHARS]
    words = len(text.split())
    if words < MIN_WORDS:
        return {"too_short": True, "words": words}

    rules = analyze_rules(text)
    ml_prob = bundle.predict_proba(text) if bundle is not None else None
    score, ml_component = combine(rules["rule_risk"], ml_prob)
    key = verdict_for(score)
    return {
        "too_short": False,
        "words": words,
        "verdict": key,
        "verdict_label": VERDICTS[key]["label"],
        "headline": VERDICTS[key]["headline"],
        "advice": VERDICTS[key]["advice"],
        "risk": round(score, 4),
        "risk_percent": int(round(score * 100)),
        "offer_type": detect_offer_type(text),
        "flags": rules["findings"],
        "spans": rules["spans"],
        "notes": rules["notes"],
        "rule_risk": rules["rule_risk"],
        "ml": {
            "available": ml_prob is not None,
            "probability": None if ml_prob is None else round(ml_prob, 4),
            "component": round(ml_component, 4),
        },
    }
