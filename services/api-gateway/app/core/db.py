"""
SQLAlchemy 2.0 ORM + session. Used for verdict persistence, feedback,
API key storage, and org management.
"""
from __future__ import annotations
import logging
from contextlib import contextmanager
from datetime import datetime
from typing import Iterator
from uuid import uuid4

from sqlalchemy import (
    BigInteger, Boolean, Column, DateTime, ForeignKey, Index, Integer,
    String, Text, create_engine, func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Session, relationship, sessionmaker

from .config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)

# Lazy engine: connect lazily so the service can boot without DB
_engine = None
_SessionLocal: sessionmaker | None = None


def get_engine():
    global _engine, _SessionLocal
    if _engine is None:
        try:
            _engine = create_engine(
                settings.database_url,
                pool_pre_ping=True,
                pool_size=10,
                max_overflow=20,
                future=True,
            )
            _SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False, future=True)
        except Exception as exc:
            logger.warning("DB engine init failed: %s", exc)
            _engine = None
            _SessionLocal = None
    return _engine


@contextmanager
def session_scope() -> Iterator[Session]:
    if _SessionLocal is None:
        get_engine()
    if _SessionLocal is None:
        # DB unavailable — yield a no-op
        yield None
        return
    s = _SessionLocal()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


class Base(DeclarativeBase):
    pass


class Organization(Base):
    __tablename__ = "organizations"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name = Column(Text, nullable=False)
    plan = Column(Text, nullable=False, default="free")
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class ApiKey(Base):
    __tablename__ = "api_keys"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    org_id = Column(UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    hashed_key = Column(Text, nullable=False, unique=True, index=True)
    scopes = Column(JSONB, nullable=False, default=list)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    revoked_at = Column(DateTime(timezone=True))


class Verdict(Base):
    __tablename__ = "verdicts"
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    org_id = Column(UUID(as_uuid=True), index=True, nullable=True)
    target_type = Column(String(16), nullable=False)  # 'url' | 'email'
    target_hash = Column(String(64), nullable=False)
    verdict = Column(String(16), nullable=False)
    confidence = Column(String(16), nullable=False)  # store as string to avoid rounding
    model_version = Column(String(64), nullable=False)
    reason_codes = Column(JSONB, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    __table_args__ = (Index("idx_verdicts_hash", "target_hash"),)


class AnalystFeedback(Base):
    __tablename__ = "analyst_feedback"
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    verdict_id = Column(BigInteger, ForeignKey("verdicts.id", ondelete="SET NULL"))
    analyst_id = Column(UUID(as_uuid=True), nullable=True)
    target_type = Column(String(16), nullable=False)
    target_hash = Column(String(64), nullable=False)
    corrected_label = Column(String(16), nullable=False)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Webhook(Base):
    __tablename__ = "webhooks"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    org_id = Column(UUID(as_uuid=True), nullable=False)
    url = Column(Text, nullable=False)
    events = Column(JSONB, nullable=False, default=list)
    enabled = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


def init_db() -> None:
    """Create tables (use Alembic in real production)."""
    engine = get_engine()
    if engine is None:
        logger.warning("Skipping init_db — no engine")
        return
    Base.metadata.create_all(engine)
    logger.info("DB schema initialized")
