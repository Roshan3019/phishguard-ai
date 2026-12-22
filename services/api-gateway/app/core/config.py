"""
Application configuration loaded from environment / .env.
Centralizing here keeps secrets out of code paths and makes the
"12-factor" boundary explicit.
"""
from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- Service ---
    app_name: str = "phishing-detection-api"
    app_version: str = "1.0.0"
    environment: str = Field(default="development")
    log_level: str = "INFO"

    # --- API ---
    api_prefix: str = "/v1"
    cors_origins: list[str] = ["*"]

    # --- Security ---
    jwt_secret: str = "change-me-in-production-please-use-32-bytes-min"
    jwt_algorithm: str = "HS256"
    jwt_access_ttl_minutes: int = 60

    # --- Database ---
    database_url: str = "postgresql+psycopg2://phish:phish@postgres:5432/phish"

    # --- Redis ---
    redis_url: str = "redis://redis:6379/0"
    cache_ttl_unknown_seconds: int = 15 * 60       # 15 min for unknown domains
    cache_ttl_known_good_seconds: int = 24 * 60 * 60  # 24h for known-good

    # --- Models ---
    url_model_path: str = "/app/data/models/url_xgb.joblib"
    email_model_path: str = "/app/data/models/email_lr.joblib"
    url_vectorizer_path: str = "/app/data/models/url_vectorizer.joblib"
    model_threshold_url: float = 0.5
    model_threshold_email: float = 0.5

    # --- Rate limiting ---
    rate_limit_per_minute: int = 600
    rate_limit_burst: int = 2000

    # --- Feature extraction budgets ---
    whois_timeout_ms: int = 100
    dns_timeout_ms: int = 100
    page_fetch_timeout_ms: int = 2500
    total_feature_budget_ms: int = 150


@lru_cache
def get_settings() -> Settings:
    return Settings()
