"""
Lexical URL feature extractor.

Pure function over a URL string → dict of named features. These are
the *same* features the model was trained on, ensuring train/serve
parity (Phase 2 of the blueprint).
"""
from __future__ import annotations
import math
import re
import string
from collections import Counter
from urllib.parse import urlparse, unquote

try:
    import tldextract
    _ext = tldextract.TLDExtract(suffix_list_urls=())
except Exception:  # pragma: no cover
    tldextract = None  # type: ignore
    _ext = None


SUSPICIOUS_TLDS = {
    "zip", "top", "xyz", "click", "country", "kim", "work", "loan", "review",
    "gq", "cf", "ml", "tk", "ga", "pw", "cc", "ws",
}

BRAND_KEYWORDS = {
    "paypal", "apple", "google", "microsoft", "amazon", "facebook", "instagram",
    "netflix", "linkedin", "dropbox", "docusign", "wellsfargo", "chase",
    "bankofamerica", "citibank", "hsbc", "barclays", "office365", "outlook",
    "icloud", "gmail", "yahoo", "fedex", "ups", "usps", "dhl", "stripe",
    "coinbase", "binance",
}

SUSPICIOUS_WORDS = {
    "login", "verify", "secure", "update", "account", "confirm", "password",
    "banking", "invoice", "support", "service", "alert", "billing", "webscr",
    "signin", "validation", "authenticate", "unlock", "restore", "reactivate",
    "limited", "suspended", "click", "urgent", "immediately",
}

FREE_EMAIL_DOMAINS = {
    "gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "aol.com",
    "protonmail.com", "icloud.com", "mail.com", "gmx.com", "yandex.com",
}


def _entropy(s: str) -> float:
    if not s:
        return 0.0
    counts = Counter(s)
    total = len(s)
    return -sum((c / total) * math.log2(c / total) for c in counts.values())


def _has_ip(host: str) -> bool:
    return bool(re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", host))


def _count_digits(s: str) -> int:
    return sum(c.isdigit() for c in s)


def _has_punycode(s: str) -> bool:
    return "xn--" in s.lower()


def _homoglyph_count(s: str) -> int:
    """Very rough: count non-ASCII chars in the host (potential IDN homoglyphs)."""
    return sum(1 for c in s if ord(c) > 127)


def _safe_extract(url: str) -> dict:
    if _ext is not None:
        try:
            return _ext(url)._asdict()
        except Exception:
            pass
    # fallback naive parse
    p = urlparse(url if "://" in url else "http://" + url)
    host = p.hostname or ""
    parts = host.split(".") if host else []
    return {
        "subdomain": ".".join(parts[:-2]),
        "domain": parts[-2] if len(parts) >= 2 else "",
        "suffix": parts[-1] if parts else "",
        "registered_domain": ".".join(parts[-2:]) if len(parts) >= 2 else host,
    }


def extract_url_features(url: str) -> dict:
    """Return a deterministic feature dict for a URL string."""
    if not isinstance(url, str):
        url = str(url)
    decoded = unquote(url)
    parsed = urlparse(decoded if "://" in decoded else "http://" + decoded)

    host = (parsed.hostname or "").lower()
    path = parsed.path or ""
    query = parsed.query or ""
    fragment = parsed.fragment or ""

    ext = _safe_extract(decoded)
    registered = (ext.get("registered_domain") or host).lower()
    subdomain = (ext.get("subdomain") or "").lower()
    tld = (ext.get("suffix") or "").lower()
    sld = (ext.get("domain") or "").lower()  # second-level

    subdomain_parts = [p for p in subdomain.split(".") if p]
    full = (host + path).lower()

    # ---- lexical / structural features ----
    feats: dict[str, float | int | str] = {
        "url_length": len(decoded),
        "host_length": len(host),
        "path_length": len(path),
        "query_length": len(query),
        "num_dots": host.count("."),
        "num_subdomains": max(0, len(subdomain_parts)),
        "num_dashes": host.count("-"),
        "num_digits": _count_digits(host),
        "digit_ratio": _count_digits(host) / max(len(host), 1),
        "num_special": sum(1 for c in decoded if c in "@!$&*+=?#%~|^`:"),
        "has_at": int("@" in decoded),
        "has_ip": int(_has_ip(host)),
        "has_punycode": int(_has_punycode(host)),
        "homoglyph_count": _homoglyph_count(host),
        "has_https": int(parsed.scheme == "https"),
        "has_port": int(parsed.port is not None),
        "num_path_segments": max(0, len([p for p in path.split("/") if p])),
        "num_query_params": len([p for p in query.split("&") if p]) if query else 0,
        "has_fragment": int(bool(fragment)),
        "entropy_host": _entropy(host),
        "entropy_path": _entropy(path),
        # ---- brand & word features ----
        "has_brand_keyword": int(any(b in full for b in BRAND_KEYWORDS)),
        "brand_in_subdomain": int(any(b in subdomain for b in BRAND_KEYWORDS)),
        "brand_in_sld": int(any(b in sld for b in BRAND_KEYWORDS)),
        "num_suspicious_words": sum(1 for w in SUSPICIOUS_WORDS if w in full),
        "suspicious_tld": int(tld in SUSPICIOUS_TLDS),
        # ---- ids ----
        "tld": tld or "unknown",
        "registered_domain": registered or "unknown",
    }
    return feats


def explain_url(features: dict, proba: float) -> list[dict]:
    """Generate human-readable reason codes from top features."""
    reasons: list[tuple[str, str, float]] = []
    if features.get("has_ip"):
        reasons.append(("IP_AS_HOST", "URL uses a raw IP address as host", 0.4))
    if features.get("has_punycode"):
        reasons.append(("PUNYCODE_HOST", "Hostname uses punycode (IDN homoglyph risk)", 0.3))
    if features.get("homoglyph_count", 0) > 0:
        reasons.append(("HOMOGLYPH", "Non-ASCII characters detected in host", 0.25))
    if features.get("suspicious_tld"):
        reasons.append(("SUSPICIOUS_TLD", f"TLD '.{features.get('tld')}' is statistically high-risk", 0.2))
    if features.get("brand_in_subdomain"):
        reasons.append(("BRAND_IN_SUBDOMAIN", "Brand name appears in subdomain (impersonation pattern)", 0.3))
    if features.get("brand_in_sld") and not features.get("registered_domain", "").endswith(tuple(BRAND_KEYWORDS)):
        reasons.append(("BRAND_LOOKALIKE_DOMAIN", "Brand name appears in domain part (lookalike)", 0.25))
    if features.get("num_suspicious_words", 0) >= 2:
        reasons.append(("URGENCY_KEYWORDS", "Multiple urgency/credential keywords in URL", 0.15))
    if features.get("has_at"):
        reasons.append(("AT_SYMBOL", "'@' in URL can disguise the true destination", 0.35))
    if features.get("num_dashes", 0) >= 3:
        reasons.append(("EXCESSIVE_DASHES", "Many hyphens in host (typosquatting pattern)", 0.15))
    if features.get("has_https") == 0:
        reasons.append(("NO_HTTPS", "URL is not HTTPS", 0.1))
    if features.get("entropy_host", 0) > 4.0:
        reasons.append(("HIGH_ENTROPY", "Host has high character entropy (random-looking)", 0.15))

    if not reasons:
        reasons.append(("NO_STRONG_SIGNAL", "No strong phishing signals detected", -0.1))
    # scale by probability delta
    delta = abs(proba - 0.5) * 2  # 0..1
    return [
        {"code": c, "description": d, "weight": round(w * delta, 3)}
        for c, d, w in reasons
    ]
