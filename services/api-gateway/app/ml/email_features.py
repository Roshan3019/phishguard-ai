"""
Email feature extraction. The same function is used in training and serving.
"""
from __future__ import annotations
import re
from urllib.parse import urlparse

from .extractors import (
    BRAND_KEYWORDS, FREE_EMAIL_DOMAINS, SUSPICIOUS_WORDS, SUSPICIOUS_TLDS,
    extract_url_features,
)

URGENCY_PATTERNS = [
    r"\burgent\b", r"\bimmediate(ly)?\b", r"\bact now\b", r"\baccount.*suspended\b",
    r"\bverify\b", r"\bconfirm\b", r"\bclick here\b", r"\b24 hours?\b",
    r"\bfinal notice\b", r"\bwill be closed\b", r"\bsuspended\b", r"\blocked\b",
    r"\bunauthorized\b", r"\bunusual activity\b", r"\bsecurity alert\b",
]

URL_RE = re.compile(r"https?://[^\s\"'>)]+", re.IGNORECASE)


def _domain_of(addr: str) -> str:
    if not addr:
        return ""
    m = re.search(r"@([\w.\-]+)", addr)
    return m.group(1).lower() if m else ""


def _display_name(sender: str) -> str:
    if "<" in sender:
        return sender.split("<", 1)[0].strip().lower()
    return sender.strip().lower()


def extract_email_features(email: dict) -> dict:
    subject = (email.get("subject") or "").lower()
    body = (email.get("body") or "").lower()
    sender = (email.get("sender") or "")
    reply_to = (email.get("reply_to") or "")
    headers = email.get("headers") or {}

    sender_domain = _domain_of(sender)
    reply_domain = _domain_of(reply_to) if reply_to else sender_domain
    display = _display_name(sender)

    body_urls = URL_RE.findall(email.get("body") or "")

    # urgency
    text_all = subject + " " + body
    urgency_hits = sum(1 for p in URGENCY_PATTERNS if re.search(p, text_all))

    # header-based signals
    spf = headers.get("spf", "").lower()
    dkim = headers.get("dkim", "").lower()
    dmarc = headers.get("dmarc", "").lower()

    feats: dict = {
        "subject_length": len(subject),
        "body_length": len(body),
        "num_urls_in_body": len(body_urls),
        "num_urgency_keywords": urgency_hits,
        "display_name_mismatch": int(
            any(b in display for b in BRAND_KEYWORDS) and sender_domain not in {f"{b}.com" for b in BRAND_KEYWORDS}
        ),
        "reply_to_mismatch": int(bool(reply_to) and reply_domain != sender_domain),
        "sender_free_email": int(sender_domain in FREE_EMAIL_DOMAINS),
        "spf_fail": int("fail" in spf),
        "dkim_fail": int("fail" in dkim),
        "dmarc_fail": int("fail" in dmarc),
        "has_attachment": int(bool(email.get("attachments"))),
        "first_time_sender": 1,  # placeholder; would query reputation DB
        "html_plain_mismatch": int(
            bool(headers.get("html")) and not bool(headers.get("plain"))
        ),
    }

    # aggregate URL risk: max phishing probability of embedded URLs
    if body_urls:
        url_feats = [extract_url_features(u) for u in body_urls[:10]]
        feats["max_embedded_url_risk"] = max(
            (1.0 if f.get("suspicious_tld") or f.get("has_ip") or f.get("brand_in_subdomain") else 0.0)
            for f in url_feats
        )
        feats["avg_embedded_url_length"] = sum(f["url_length"] for f in url_feats) / len(url_feats)
    else:
        feats["max_embedded_url_risk"] = 0.0
        feats["avg_embedded_url_length"] = 0.0

    return feats


def extract_email_text(email: dict) -> str:
    """Concatenate text fields for the NLP model."""
    return " ".join(filter(None, [
        email.get("subject") or "",
        email.get("body") or "",
        email.get("sender") or "",
    ]))


def explain_email(features: dict, proba: float) -> list[dict]:
    reasons: list[tuple[str, str, float]] = []
    if features.get("spf_fail"):
        reasons.append(("SPF_FAIL", "Sender Policy Framework check failed", 0.25))
    if features.get("dkim_fail"):
        reasons.append(("DKIM_FAIL", "DKIM signature verification failed", 0.25))
    if features.get("dmarc_fail"):
        reasons.append(("DMARC_FAIL", "DMARC policy failed", 0.30))
    if features.get("reply_to_mismatch"):
        reasons.append(("REPLY_TO_MISMATCH", "Reply-To domain does not match sender", 0.20))
    if features.get("display_name_mismatch"):
        reasons.append(("DISPLAY_NAME_BRAND_SPOOF", "Display name claims a brand but sender is not on that brand's domain", 0.25))
    if features.get("num_urgency_keywords", 0) >= 2:
        reasons.append(("URGENCY_LANGUAGE", "Multiple urgency/pressure phrases detected", 0.15))
    if features.get("max_embedded_url_risk", 0) > 0:
        reasons.append(("EMBEDDED_SUSPICIOUS_URL", "Email contains URLs flagged as suspicious", 0.30))
    if features.get("sender_free_email") and features.get("display_name_mismatch"):
        reasons.append(("FREEMAIL_BRAND_IMPERSONATION", "Brand impersonation from a free webmail account", 0.25))
    if not reasons:
        reasons.append(("NO_STRONG_SIGNAL", "No strong phishing signals detected", -0.1))
    delta = abs(proba - 0.5) * 2
    return [
        {"code": c, "description": d, "weight": round(w * delta, 3)}
        for c, d, w in reasons
    ]
