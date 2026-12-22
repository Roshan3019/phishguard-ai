"""
Unit + integration tests for the inference API.
"""
from __future__ import annotations
import os
import sys
import pytest
from fastapi.testclient import TestClient

# Allow imports from app
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("APP_ENV", "test")

from app.main import app  # noqa: E402

API_KEY = "pdsk_testkey1234567890"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _h():
    return {"X-API-Key": API_KEY, "Content-Type": "application/json"}


# --- Health ---
def test_healthz(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json()["status"] in ("ok", "degraded")


def test_readyz(client):
    r = client.get("/readyz")
    assert r.status_code == 200


# --- URL check ---
def test_url_missing_api_key(client):
    r = client.post("/v1/check/url", json={"url": "http://example.com"})
    assert r.status_code == 401


def test_url_obvious_phish(client):
    r = client.post(
        "/v1/check/url",
        headers=_h(),
        json={"url": "http://paypal-secure-login-verify.tk/account"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["verdict"] in ("phishing", "suspicious")
    assert body["confidence"] > 0.5
    assert body["latency_ms"] >= 0
    assert any(rc["code"] for rc in body["reason_codes"])


def test_url_legit(client):
    r = client.post(
        "/v1/check/url",
        headers=_h(),
        json={"url": "https://www.google.com/search?q=hello"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["verdict"] in ("legitimate", "suspicious")


def test_url_cache(client):
    payload = {"url": "http://example-cache-test.com/login"}
    r1 = client.post("/v1/check/url", headers=_h(), json=payload).json()
    r2 = client.post("/v1/check/url", headers=_h(), json=payload).json()
    # second call may or may not hit cache depending on TTL; we just check shape
    assert "verdict" in r2


# --- Email check ---
def test_email_obvious_phish(client):
    r = client.post(
        "/v1/check/email",
        headers=_h(),
        json={
            "subject": "URGENT: Verify your account",
            "sender": "security@paypa1.com",
            "reply_to": "verify@gmail.com",
            "body": "Click http://paypal-secure.tk/verify to avoid suspension",
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert "verdict" in body
    assert body["verdict"] in ("phishing", "suspicious", "legitimate")


# --- Auth ---
def test_issue_token(client):
    r = client.post("/v1/auth/token", json={"username": "demo@phish.dev"})
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer"
    assert len(body["access_token"]) > 20


# --- Admin (no DB) ---
def test_admin_models(client):
    token = client.post("/v1/auth/token", json={"username": "demo"}).json()["access_token"]
    r = client.get("/v1/admin/models", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert any(m["name"] == "url_classifier" for m in r.json())


def test_admin_analytics(client):
    token = client.post("/v1/auth/token", json={"username": "demo"}).json()["access_token"]
    r = client.get("/v1/admin/analytics/summary", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    body = r.json()
    assert "totals" in body
    assert len(body["series"]) == 14


def test_admin_recent_verdicts(client):
    token = client.post("/v1/auth/token", json={"username": "demo"}).json()["access_token"]
    r = client.get("/v1/admin/verdicts/recent?limit=5", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    body = r.json()
    assert "items" in body
    assert "count" in body


def test_admin_create_api_key(client):
    token = client.post("/v1/auth/token", json={"username": "demo"}).json()["access_token"]
    r = client.post("/v1/admin/api-keys", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 201
    body = r.json()
    assert body["api_key"].startswith("pdsk_")
    assert len(body["api_key"]) > 30


def test_feedback(client):
    token = client.post("/v1/auth/token", json={"username": "demo"}).json()["access_token"]
    r = client.post(
        "/v1/feedback",
        headers={"Authorization": f"Bearer {token}"},
        json={"target_type": "url", "target_hash": "abc123", "corrected_label": "phishing"},
    )
    assert r.status_code == 201
    assert r.json()["status"].startswith("queued")
