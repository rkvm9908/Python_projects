"""Loads the trained text model. If it is missing or unreadable the app keeps
working in rules-only mode instead of crashing."""
import logging
import os
from typing import Optional

import joblib

from .text import normalize_text, TOKEN_PATTERN  # noqa: F401  (needed so the pickle can resolve them)

log = logging.getLogger(__name__)


class ModelBundle:
    def __init__(self, vectorizer=None, classifier=None, meta: Optional[dict] = None, error: Optional[str] = None):
        self.vectorizer = vectorizer
        self.classifier = classifier
        self.meta = meta or {}
        self.error = error

    @property
    def available(self) -> bool:
        return self.vectorizer is not None and self.classifier is not None

    @classmethod
    def load(cls, path: str) -> "ModelBundle":
        if not os.path.exists(path):
            msg = f"Model file not found at {path}. Run: python -m app.ml.train"
            log.warning(msg)
            return cls(error=msg)
        try:
            data = joblib.load(path)
            return cls(data["vectorizer"], data["classifier"], data.get("meta", {}))
        except Exception as exc:  # version mismatch, corrupt file ...
            msg = f"Could not load model ({type(exc).__name__}). Re-train with: python -m app.ml.train"
            log.warning("%s: %s", msg, exc)
            return cls(error=msg)

    def predict_proba(self, text: str) -> Optional[float]:
        """Probability (0-1) that the text is a scam, or None if no model."""
        if not self.available:
            return None
        X = self.vectorizer.transform([text])
        return float(self.classifier.predict_proba(X)[0][1])
