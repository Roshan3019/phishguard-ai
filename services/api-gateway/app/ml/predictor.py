"""
Model registry + predictors. Models are loaded once at startup
and cached in memory. If the model file is missing or fails to load,
we fall back to the lexical rule-based scorer (circuit-breaker pattern).
"""
from __future__ import annotations
import hashlib
import logging
import os
import threading
from dataclasses import dataclass
from typing import Optional

import joblib
import numpy as np

from ..core.config import get_settings
from .extractors import extract_url_features, explain_url
from .email_features import (
    extract_email_features, extract_email_text, explain_email,
)

logger = logging.getLogger(__name__)
settings = get_settings()


# ---------------- Rule-based fallback ----------------
def _rule_score(features: dict) -> float:
    """Heuristic fallback used when ML model is unavailable."""
    score = 0.0
    if features.get("has_ip"): score += 0.6
    if features.get("has_punycode"): score += 0.5
    if features.get("homoglyph_count", 0) > 0: score += 0.4
    if features.get("suspicious_tld"): score += 0.3
    if features.get("brand_in_subdomain"): score += 0.35
    if features.get("brand_in_sld"): score += 0.20
    if features.get("num_suspicious_words", 0) >= 2: score += 0.15
    if features.get("has_at"): score += 0.4
    if features.get("has_https") == 0: score += 0.05
    if features.get("num_dashes", 0) >= 3: score += 0.10
    if features.get("entropy_host", 0) > 4.0: score += 0.10
    return float(min(score, 0.99))


@dataclass
class ModelBundle:
    name: str
    version: str
    model: object
    features: list[str]  # ordered feature names
    kind: str            # "url_xgb" | "email_lr"


class ModelRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.url_model: Optional[ModelBundle] = None
        self.email_model: Optional[ModelBundle] = None
        self.url_threshold: float = settings.model_threshold_url
        self.email_threshold: float = settings.model_threshold_email

    def load(self) -> None:
        with self._lock:
            self.url_model = self._try_load_url()
            self.email_model = self._try_load_email()

    def _try_load_url(self) -> Optional[ModelBundle]:
        path = settings.url_model_path
        vec_path = settings.url_vectorizer_path
        if not (os.path.exists(path) and os.path.exists(vec_path)):
            logger.warning("URL model not found at %s — using rule-based fallback", path)
            return None
        try:
            bundle = joblib.load(path)
            vec = joblib.load(vec_path)
            logger.info("URL model loaded: %s", path)
            # bundle layout: {model, vectorizer, features, version}
            return ModelBundle(
                name="url_xgb",
                version=bundle.get("version", "1.0.0"),
                model=bundle["model"],
                features=bundle["features"],
                kind="url_xgb",
            )
        except Exception as exc:  # pragma: no cover
            logger.exception("Failed to load URL model: %s", exc)
            return None

    def _try_load_email(self) -> Optional[ModelBundle]:
        path = settings.email_model_path
        if not os.path.exists(path):
            logger.warning("Email model not found at %s — using rule-based fallback", path)
            return None
        try:
            bundle = joblib.load(path)
            logger.info("Email model loaded: %s", path)
            # Bundle shape: {vectorizer, classifier, struct_features, version}
            return ModelBundle(
                name="email_lr",
                version=bundle.get("version", "1.0.0"),
                model={"vectorizer": bundle["vectorizer"], "classifier": bundle["classifier"]},
                features=bundle.get("struct_features", []),
                kind="email_lr",
            )
        except Exception as exc:  # pragma: no cover
            logger.exception("Failed to load email model: %s", exc)
            return None

    # ---------------- Prediction ----------------
    def predict_url(self, url: str) -> dict:
        features = extract_url_features(url)
        if self.url_model is not None:
            try:
                x = np.array([[float(features.get(f, 0)) for f in self.url_model.features]])
                proba = float(self.url_model.model.predict_proba(x)[0, 1])
                model_version = self.url_model.version
            except Exception as exc:  # pragma: no cover
                logger.exception("URL model inference failed, falling back: %s", exc)
                proba = _rule_score(features)
                model_version = "rule-fallback-1.0"
        else:
            proba = _rule_score(features)
            model_version = "rule-fallback-1.0"

        verdict = _verdict_from_proba(proba, self.url_threshold)
        reasons = explain_url(features, proba)
        return {
            "verdict": verdict,
            "confidence": proba,
            "model_version": model_version,
            "reason_codes": reasons,
            "features": features,
        }

    def predict_email(self, email: dict) -> dict:
        feats = extract_email_features(email)
        text = extract_email_text(email)
        # combine structural features + text length
        if self.email_model is not None:
            try:
                # The model bundle has both a vectorizer and a classifier.
                # For simplicity in this scaffold we use a dict-based
                # Logistic Regression and a TF-IDF vectorizer.
                vec = self.email_model.model["vectorizer"]
                clf = self.email_model.model["classifier"]
                X_text = vec.transform([text])
                X_struct = np.array([[float(feats.get(f, 0)) for f in [
                    "num_urgency_keywords", "reply_to_mismatch", "display_name_mismatch",
                    "spf_fail", "dkim_fail", "dmarc_fail", "num_urls_in_body",
                    "max_embedded_url_risk",
                ]]])
                from scipy.sparse import hstack, csr_matrix
                X = hstack([X_text, csr_matrix(X_struct)]).tocsr()
                proba = float(clf.predict_proba(X)[0, 1])
                model_version = self.email_model.version
            except Exception as exc:  # pragma: no cover
                logger.exception("Email model inference failed: %s", exc)
                proba = _email_rule_score(feats)
                model_version = "email-rule-1.0"
        else:
            proba = _email_rule_score(feats)
            model_version = "email-rule-1.0"

        verdict = _verdict_from_proba(proba, self.email_threshold)
        reasons = explain_email(feats, proba)
        return {
            "verdict": verdict,
            "confidence": proba,
            "model_version": model_version,
            "reason_codes": reasons,
            "header_score": float(feats.get("spf_fail", 0) or feats.get("dkim_fail", 0) or feats.get("dmarc_fail", 0)),
            "body_score": proba,
            "features": feats,
        }


def _email_rule_score(f: dict) -> float:
    s = 0.0
    if f.get("spf_fail") or f.get("dkim_fail") or f.get("dmarc_fail"): s += 0.35
    if f.get("reply_to_mismatch"): s += 0.20
    if f.get("display_name_mismatch"): s += 0.25
    if f.get("num_urgency_keywords", 0) >= 2: s += 0.15
    if f.get("max_embedded_url_risk", 0) > 0: s += 0.30
    if f.get("sender_free_email") and f.get("display_name_mismatch"): s += 0.20
    return float(min(s, 0.99))


def _verdict_from_proba(p: float, threshold: float) -> str:
    if p >= max(threshold + 0.15, 0.7):
        return "phishing"
    if p >= threshold:
        return "suspicious"
    return "legitimate"


def hash_target(t: str) -> str:
    return hashlib.sha256((t or "").encode()).hexdigest()


registry = ModelRegistry()
