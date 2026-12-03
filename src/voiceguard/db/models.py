"""SQLAlchemy 2.0 ORM models with uniqueness and audit completeness constraints."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _uuid_str() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    """Declarative base for all VoiceGuard ORM models."""


class PolicyVersionModel(Base):
    __tablename__ = "policy_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    version: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    config_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)

    audit_runs: Mapped[List["AuditRunModel"]] = relationship(back_populates="policy_version_rel")


class CallModel(Base):
    __tablename__ = "calls"
    __table_args__ = (
        UniqueConstraint("external_call_id", name="uq_calls_external_call_id"),
        Index("ix_calls_started_at", "started_at"),
        Index("ix_calls_agent_id", "agent_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    external_call_id: Mapped[str] = mapped_column(String(128), nullable=False)
    agent_id: Mapped[str] = mapped_column(String(64), nullable=False)
    channel: Mapped[str] = mapped_column(String(32), nullable=False, default="voice")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    turn_count: Mapped[int] = mapped_column(Integer, nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    metadata_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)

    turns: Mapped[List["CallTurnModel"]] = relationship(
        back_populates="call",
        cascade="all, delete-orphan",
        order_by="CallTurnModel.turn_index",
    )
    audit_runs: Mapped[List["AuditRunModel"]] = relationship(
        back_populates="call",
        cascade="all, delete-orphan",
        order_by="AuditRunModel.created_at.desc()",
    )


class CallTurnModel(Base):
    __tablename__ = "call_turns"
    __table_args__ = (
        UniqueConstraint("call_id", "turn_index", name="uq_call_turns_call_idx"),
        UniqueConstraint("call_id", "event_id", name="uq_call_turns_call_event"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    call_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("calls.id", ondelete="CASCADE"), nullable=False, index=True
    )
    turn_index: Mapped[int] = mapped_column(Integer, nullable=False)
    event_id: Mapped[str] = mapped_column(String(128), nullable=False)
    speaker: Mapped[str] = mapped_column(String(16), nullable=False)
    # Privacy-aware persistence: masked text stored for review; raw unmasked secrets not stored
    text_redacted: Mapped[str] = mapped_column(Text, nullable=False)
    timestamp_offset_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    call: Mapped["CallModel"] = relationship(back_populates="turns")


class AuditRunModel(Base):
    __tablename__ = "audit_runs"
    __table_args__ = (
        UniqueConstraint("call_id", "policy_version", name="uq_audit_runs_call_policy"),
        Index("ix_audit_runs_verdict_severity", "verdict", "highest_severity"),
        Index("ix_audit_runs_created_at", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    call_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("calls.id", ondelete="CASCADE"), nullable=False, index=True
    )
    policy_version_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("policy_versions.id"), nullable=False, index=True
    )
    policy_version: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    verdict: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    highest_severity: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    risk_score: Mapped[int] = mapped_column(Integer, nullable=False)
    finding_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    evaluation_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    semantic_status: Mapped[str] = mapped_column(String(32), nullable=False, default="disabled")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now, nullable=False)

    call: Mapped["CallModel"] = relationship(back_populates="audit_runs")
    policy_version_rel: Mapped["PolicyVersionModel"] = relationship(back_populates="audit_runs")
    findings: Mapped[List["AuditFindingModel"]] = relationship(
        back_populates="audit_run",
        cascade="all, delete-orphan",
    )


class AuditFindingModel(Base):
    __tablename__ = "audit_findings"
    __table_args__ = (
        Index("ix_audit_findings_category_severity", "category", "severity"),
        Index("ix_audit_findings_rule_id", "rule_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    audit_run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("audit_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    call_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("calls.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rule_id: Mapped[str] = mapped_column(String(32), nullable=False)
    category: Mapped[str] = mapped_column(String(48), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    turn_index: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    evidence_snippet: Mapped[str] = mapped_column(Text, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    detector_type: Mapped[str] = mapped_column(String(32), nullable=False, default="deterministic")

    audit_run: Mapped["AuditRunModel"] = relationship(back_populates="findings")
