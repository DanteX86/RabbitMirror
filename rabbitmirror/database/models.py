"""
Database models for RabbitMirror - Simplified for single-user YouTube history analysis.

Defines SQLAlchemy models for persistent storage of YouTube analysis results
and cache entries. Complex multi-user features have been removed.
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.sql import func
from sqlalchemy_utils import UUIDType

from ..exceptions import ValidationError


class Base(DeclarativeBase):
    """Declarative base with SQLAlchemy 2 typed mapped attributes."""


def _is_expired(expires_at: Optional[datetime]) -> bool:
    """Compare expiry with UTC, including UTC values loaded without an offset.

    RabbitMirror writes database expiration values in UTC. SQLite drops the
    timezone information on round-trip, whereas PostgreSQL preserves it.
    """
    if expires_at is None:
        return False
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) > expires_at


class TimestampMixin:
    """Mixin for adding timestamp fields to models."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=func.now(), nullable=False, index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=func.now(),
        onupdate=func.now(),
        nullable=False,
        index=True,
    )


class YouTubeAnalysis(Base, TimestampMixin):
    """Simplified model for storing YouTube history analysis results."""

    __tablename__ = "youtube_analyses"

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDType(binary=False), primary_key=True, default=uuid.uuid4
    )

    # File information
    filename: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    file_hash: Mapped[Optional[str]] = mapped_column(
        String(64), nullable=True, index=True
    )  # SHA-256 hash
    file_size: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Analysis metadata
    analysis_type: Mapped[str] = mapped_column(
        String(50), nullable=False, index=True
    )  # 'trend', 'cluster', 'pattern', etc.
    status: Mapped[str] = mapped_column(
        String(20), default="pending", nullable=False, index=True
    )  # pending, completed, failed

    # Results data
    results: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    summary: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    analysis_metadata: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON, nullable=True
    )

    # Performance metrics
    processing_time: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True
    )  # milliseconds
    data_points: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Simple retention (optional expiration)
    expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )

    def is_expired(self) -> bool:
        """Check if analysis result is expired."""
        return _is_expired(self.expires_at)

    def get_results(self) -> Dict[str, Any]:
        """Get results as dictionary."""
        return self.results or {}

    def set_results(self, results: Dict[str, Any]) -> None:
        """Set analysis results."""
        if not isinstance(results, dict):
            raise ValidationError("Results must be a dictionary")
        self.results = results

    def __repr__(self) -> str:
        return f"<YouTubeAnalysis(id={self.id}, filename={self.filename}, type={self.analysis_type})>"


class CacheEntry(Base, TimestampMixin):
    """Model for caching analysis results and computed data."""

    __tablename__ = "cache_entries"

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDType(binary=False), primary_key=True, default=uuid.uuid4
    )

    # Cache key and namespace
    cache_key: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    namespace: Mapped[str] = mapped_column(
        String(100), nullable=False, default="default", index=True
    )

    # Cached data
    data: Mapped[Optional[bytes]] = mapped_column(
        LargeBinary, nullable=True
    )  # Serialized cache data
    data_type: Mapped[str] = mapped_column(
        String(50), nullable=False, default="json"
    )  # json/text; legacy pickle entries are no longer loaded

    # Cache metadata
    ttl: Mapped[int] = mapped_column(Integer, nullable=False)  # Time to live in seconds
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    hit_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_accessed: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), default=func.now()
    )

    # Composite unique constraint
    __table_args__ = (
        Index("ix_cache_key_namespace", "cache_key", "namespace", unique=True),
    )

    def is_expired(self) -> bool:
        """Check if cache entry is expired."""
        return _is_expired(self.expires_at)

    def increment_hit_count(self) -> None:
        """Increment hit count and update last accessed time."""
        self.hit_count += 1
        self.last_accessed = datetime.now(timezone.utc)

    def __repr__(self) -> str:
        return f"<CacheEntry(key={self.cache_key}, namespace={self.namespace})>"


class DataRetentionPolicy(Base, TimestampMixin):
    """Model for managing data retention policies."""

    __tablename__ = "data_retention_policies"

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDType(binary=False), primary_key=True, default=uuid.uuid4
    )

    # Policy configuration
    name: Mapped[str] = mapped_column(
        String(100), unique=True, nullable=False, index=True
    )
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Target configuration
    target_table: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    target_column: Mapped[str] = mapped_column(
        String(100), nullable=False
    )  # Column to check for expiration

    # Retention settings
    retention_days: Mapped[int] = mapped_column(Integer, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Execution tracking
    last_run: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    next_run: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    run_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    def __repr__(self) -> str:
        return f"<DataRetentionPolicy(name={self.name}, table={self.target_table})>"


class Session(Base, TimestampMixin):
    """Model for user sessions."""

    __tablename__ = "sessions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDType(binary=False), primary_key=True, default=uuid.uuid4
    )

    # Session data
    session_key: Mapped[str] = mapped_column(
        String(255), unique=True, nullable=False, index=True
    )
    user_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # Session metadata
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    last_accessed: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), default=func.now()
    )

    def is_expired(self) -> bool:
        """Check if session is expired."""
        return _is_expired(self.expires_at)

    def __repr__(self) -> str:
        return f"<Session(id={self.id}, key={self.session_key})>"


class AnalysisResult(Base, TimestampMixin):
    """Model for storing analysis results - alias to YouTubeAnalysis for compatibility."""

    __tablename__ = "analysis_results"

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDType(binary=False), primary_key=True, default=uuid.uuid4
    )

    # Analysis metadata
    analysis_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        String(20), default="pending", nullable=False, index=True
    )

    # Results data
    results: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    analysis_metadata: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON, nullable=True
    )

    # Expiration
    expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )

    def is_expired(self) -> bool:
        """Check if analysis result is expired."""
        return _is_expired(self.expires_at)

    def __repr__(self) -> str:
        return f"<AnalysisResult(id={self.id}, type={self.analysis_type})>"


class AuditLog(Base, TimestampMixin):
    """Model for audit logging."""

    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDType(binary=False), primary_key=True, default=uuid.uuid4
    )

    # Audit data
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    resource: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    user_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # Log metadata
    details: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(
        String(45), nullable=True
    )  # IPv6 compatible

    def __repr__(self) -> str:
        return f"<AuditLog(id={self.id}, action={self.action})>"
