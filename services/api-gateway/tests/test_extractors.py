"""
Tests for the lexical feature extractor and the rule-based fallback.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.ml.extractors import extract_url_features, explain_url
from app.ml.email_features import extract_email_features, extract_email_text, explain_email
from app.ml.predictor import _rule_score, _email_rule_score


def test_ip_url():
    f = extract_url_features("http://192.168.0.1/login")
    assert f["has_ip"] == 1
    assert _rule_score(f) > 0.5


def test_punycode_url():
    f = extract_url_features("http://xn--pypal-4ve.com/login")
    assert f["has_punycode"] == 1


def test_brand_in_subdomain():
    f = extract_url_features("http://paypal-secure-login.suspicious.tk/account")
    assert f["brand_in_subdomain"] == 1


def test_legit_url_low_score():
    f = extract_url_features("https://news.ycombinator.com/item?id=1")
    assert _rule_score(f) < 0.15


def test_explain_url_reasons():
    f = extract_url_features("http://paypal-verify.tk/login")
    reasons = explain_url(f, 0.9)
    assert len(reasons) > 0
    assert all("code" in r and "description" in r for r in reasons)


def test_email_features_reply_to_mismatch():
    feats = extract_email_features({
        "subject": "hi", "sender": "ceo@yourcompany.com", "reply_to": "ceo@gmail.com",
        "body": "hi", "headers": {},
    })
    assert feats["reply_to_mismatch"] == 1


def test_email_features_urgency():
    feats = extract_email_features({
        "subject": "URGENT account suspended",
        "sender": "x@y.com", "body": "verify immediately or your account will be closed",
        "headers": {},
    })
    assert feats["num_urgency_keywords"] >= 1
    assert _email_rule_score(feats) > 0.1


def test_email_text_combiner():
    t = extract_email_text({"subject": "s", "body": "b", "sender": "a@b.com"})
    assert "s" in t and "b" in t and "a@b.com" in t
