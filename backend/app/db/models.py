"""SQLAlchemy 2.0 models for PostgreSQL system of record and pgvector."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class ManifestRow(Base):
    __tablename__ = "manifests"

    manifest_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    ruleset_version: Mapped[str] = mapped_column(String(64), nullable=False)
    frozen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    frozen_by: Mapped[str] = mapped_column(String(128), nullable=False)
    synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    synthetic_notice: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    entries: Mapped[list[ManifestEntryRow]] = relationship(back_populates="manifest", order_by="ManifestEntryRow.id")


class ManifestEntryRow(Base):
    __tablename__ = "manifest_entries"
    __table_args__ = (UniqueConstraint("manifest_id", "doc_type", name="uq_manifest_entry_doc_type"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    manifest_id: Mapped[str] = mapped_column(ForeignKey("manifests.manifest_id"), nullable=False, index=True)
    doc_ref: Mapped[str] = mapped_column(String(128), nullable=False)
    doc_id: Mapped[str] = mapped_column(String(64), nullable=False)
    revision: Mapped[str] = mapped_column(String(16), nullable=False)
    doc_type: Mapped[str] = mapped_column(String(32), nullable=False)
    path: Mapped[str] = mapped_column(String(512), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    status_at_freeze: Mapped[str] = mapped_column(String(32), nullable=False)

    manifest: Mapped[ManifestRow] = relationship(back_populates="entries")


class ValidationReportRow(Base):
    __tablename__ = "validation_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    manifest_id: Mapped[str] = mapped_column(ForeignKey("manifests.manifest_id"), nullable=False, index=True)
    ruleset_version: Mapped[str] = mapped_column(String(64), nullable=False)
    error_count: Mapped[int] = mapped_column(Integer, nullable=False)
    gap_count: Mapped[int] = mapped_column(Integer, nullable=False)
    info_count: Mapped[int] = mapped_column(Integer, nullable=False)
    findings_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class GraphBuildRow(Base):
    __tablename__ = "graph_builds"

    build_id: Mapped[str] = mapped_column(String(96), primary_key=True)
    manifest_id: Mapped[str] = mapped_column(ForeignKey("manifests.manifest_id"), nullable=False, index=True)
    loader_version: Mapped[str] = mapped_column(String(64), nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)  # LOADING | COMPLETE | FAILED
    checksum: Mapped[str | None] = mapped_column(String(128), nullable=True)
    node_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rel_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LinkReviewRow(Base):
    __tablename__ = "link_reviews"
    __table_args__ = (Index("ix_link_reviews_ref_id", "evidence_ref", "review_id"),)

    review_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    evidence_ref: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    doc_ref: Mapped[str] = mapped_column(String(128), nullable=False)
    previous_status: Mapped[str] = mapped_column(String(32), nullable=False)
    new_status: Mapped[str] = mapped_column(String(32), nullable=False)
    reviewer_id: Mapped[str] = mapped_column(String(64), nullable=False)
    reviewer_role: Mapped[str] = mapped_column(String(64), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class EcoLifecycleRow(Base):
    __tablename__ = "eco_lifecycle"
    __table_args__ = (Index("ix_eco_lifecycle_ref_id", "eco_ref", "transition_id"),)

    transition_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    eco_ref: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    from_state: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_state: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(64), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(64), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class CcbDecisionRow(Base):
    __tablename__ = "ccb_decisions"

    decision_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    eco_ref: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("impact_runs.run_id"), nullable=False, index=True)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)  # APPROVED | REJECTED
    decided_by_id: Mapped[str] = mapped_column(String(64), nullable=False)
    decided_by_role: Mapped[str] = mapped_column(String(64), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class ImpactRunRow(Base):
    __tablename__ = "impact_runs"

    run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    manifest_id: Mapped[str] = mapped_column(ForeignKey("manifests.manifest_id"), nullable=False, index=True)
    eco_ref: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    eco_content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    build_id: Mapped[str] = mapped_column(ForeignKey("graph_builds.build_id"), nullable=False)
    graph_checksum: Mapped[str] = mapped_column(String(128), nullable=False)
    src_rules_version: Mapped[str] = mapped_column(String(64), nullable=False)
    impact_rules_version: Mapped[str] = mapped_column(String(64), nullable=False)
    status_high_water_mark: Mapped[int] = mapped_column(Integer, nullable=False)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    disclaimer: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class ImpactFindingRow(Base):
    __tablename__ = "impact_findings"
    __table_args__ = (UniqueConstraint("run_id", "finding_id", name="uq_run_finding_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("impact_runs.run_id"), nullable=False, index=True)
    finding_id: Mapped[str] = mapped_column(String(64), nullable=False)
    classification: Mapped[str] = mapped_column(String(32), nullable=False)
    subject_key: Mapped[str] = mapped_column(String(256), nullable=False)
    link_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    evidence_ref: Mapped[str] = mapped_column(String(256), nullable=False)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)


class FindingDecisionRow(Base):
    __tablename__ = "finding_decisions"

    decision_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("impact_runs.run_id"), nullable=False, index=True)
    finding_id: Mapped[str] = mapped_column(String(64), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)  # ACCEPTED | ACTIONED | DEFERRED | DISPUTED
    decided_by_id: Mapped[str] = mapped_column(String(64), nullable=False)
    decided_by_role: Mapped[str] = mapped_column(String(64), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class AuditEventRow(Base):
    __tablename__ = "audit_events"

    event_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    actor_id: Mapped[str] = mapped_column(String(64), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(64), nullable=False)
    subject: Mapped[str] = mapped_column(String(256), nullable=False)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class EmbeddingRow(Base):
    __tablename__ = "embeddings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_ref: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[Any] = mapped_column(Vector(1536).with_variant(JSON(), "sqlite"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)


class ImpactRunIdempotencyRow(Base):
    """Mutable operational lease/replay table for POST /impact-runs (outside APPEND_ONLY_TABLES)."""

    __tablename__ = "impact_run_idempotency"
    __table_args__ = (
        CheckConstraint("state IN ('IN_PROGRESS', 'COMPLETED')", name="ck_impact_run_idempotency_state"),
        CheckConstraint(
            "(state = 'COMPLETED' AND run_id IS NOT NULL) OR (state = 'IN_PROGRESS' AND run_id IS NULL)",
            name="ck_impact_run_idempotency_state_run_id",
        ),
        Index("ix_impact_run_idempotency_expires_at", "expires_at"),
    )

    scope: Mapped[str] = mapped_column(String(64), primary_key=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    claim_token: Mapped[str] = mapped_column(String(64), nullable=False)
    run_id: Mapped[str | None] = mapped_column(ForeignKey("impact_runs.run_id"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    lease_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
