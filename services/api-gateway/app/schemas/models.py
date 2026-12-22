"""
Pydantic v2 schemas — these are the public contract.
"""
from __future__ import annotations
from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, EmailStr, Field, HttpUrl, field_validator


# ----- URL -----
class UrlCheckRequest(BaseModel):
    url: str = Field(..., description="The URL to check", examples=["http://example.com/login"])
    include_features: bool = Field(default=False, description="Include extracted features in the response")

    @field_validator("url")
    @classmethod
    def _strip_url(cls, v: str) -> str:
        return v.strip()


class ReasonCode(BaseModel):
    code: str
    description: str
    weight: float


class UrlCheckResponse(BaseModel):
    url: str
    verdict: Literal["phishing", "suspicious", "legitimate"]
    confidence: float = Field(..., ge=0.0, le=1.0)
    model_version: str
    reason_codes: list[ReasonCode] = []
    features: Optional[dict] = None
    cached: bool = False
    latency_ms: float


class UrlBatchRequest(BaseModel):
    urls: list[str] = Field(..., min_length=1, max_length=500)


class UrlBatchResponse(BaseModel):
    job_id: str
    accepted: int
    status: Literal["queued"] = "queued"


# ----- Email -----
class EmailCheckRequest(BaseModel):
    subject: str = Field(default="")
    sender: str = Field(default="", description="RFC5322 From: address")
    reply_to: Optional[str] = None
    body: str = Field(default="")
    headers: dict[str, str] = Field(default_factory=dict)
    attachments: list[dict] = Field(default_factory=list)


class EmailCheckResponse(BaseModel):
    verdict: Literal["phishing", "suspicious", "legitimate"]
    confidence: float = Field(..., ge=0.0, le=1.0)
    model_version: str
    reason_codes: list[ReasonCode] = []
    header_score: float
    body_score: float


# ----- Feedback -----
class FeedbackRequest(BaseModel):
    target_type: Literal["url", "email"]
    target_hash: str
    corrected_label: Literal["phishing", "legitimate", "suspicious"]
    notes: Optional[str] = None


# ----- Jobs -----
class JobStatus(BaseModel):
    job_id: str
    status: Literal["queued", "running", "done", "failed"]
    progress: float = 0.0
    result: Optional[dict] = None
    error: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime] = None


# ----- Models registry -----
class ModelInfo(BaseModel):
    name: str
    version: str
    stage: Literal["staging", "production", "archived"]
    metrics: dict
    created_at: datetime


# ----- Webhook -----
class WebhookRegister(BaseModel):
    url: HttpUrl
    events: list[Literal["phishing.detected", "drift.alert", "model.promoted"]]


# ----- Auth -----
class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class ApiKeyCreateResponse(BaseModel):
    api_key: str
    org_id: str
    scopes: list[str]


# ----- Health -----
class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    components: dict
