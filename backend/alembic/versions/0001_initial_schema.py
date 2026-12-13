"""Initial PostgreSQL + pgvector schema and append-only triggers."""

from __future__ import annotations

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

from alembic import op
from app.db.engine import ensure_append_only_triggers_on_conn

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "manifests",
        sa.Column("manifest_id", sa.String(length=32), nullable=False),
        sa.Column("ruleset_version", sa.String(length=64), nullable=False),
        sa.Column("frozen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("frozen_by", sa.String(length=128), nullable=False),
        sa.Column("synthetic", sa.Boolean(), nullable=False),
        sa.Column("synthetic_notice", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("manifest_id"),
    )

    op.create_table(
        "manifest_entries",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("manifest_id", sa.String(length=32), nullable=False),
        sa.Column("doc_ref", sa.String(length=128), nullable=False),
        sa.Column("doc_id", sa.String(length=64), nullable=False),
        sa.Column("revision", sa.String(length=16), nullable=False),
        sa.Column("doc_type", sa.String(length=32), nullable=False),
        sa.Column("path", sa.String(length=512), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("status_at_freeze", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(["manifest_id"], ["manifests.manifest_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("manifest_id", "doc_type", name="uq_manifest_entry_doc_type"),
    )
    op.create_index("ix_manifest_entries_manifest_id", "manifest_entries", ["manifest_id"], unique=False)

    op.create_table(
        "validation_reports",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("manifest_id", sa.String(length=32), nullable=False),
        sa.Column("ruleset_version", sa.String(length=64), nullable=False),
        sa.Column("error_count", sa.Integer(), nullable=False),
        sa.Column("gap_count", sa.Integer(), nullable=False),
        sa.Column("info_count", sa.Integer(), nullable=False),
        sa.Column("findings_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["manifest_id"], ["manifests.manifest_id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_validation_reports_manifest_id", "validation_reports", ["manifest_id"], unique=False)

    op.create_table(
        "graph_builds",
        sa.Column("build_id", sa.String(length=96), nullable=False),
        sa.Column("manifest_id", sa.String(length=32), nullable=False),
        sa.Column("loader_version", sa.String(length=64), nullable=False),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("checksum", sa.String(length=128), nullable=True),
        sa.Column("node_count", sa.Integer(), nullable=True),
        sa.Column("rel_count", sa.Integer(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["manifest_id"], ["manifests.manifest_id"]),
        sa.PrimaryKeyConstraint("build_id"),
    )
    op.create_index("ix_graph_builds_manifest_id", "graph_builds", ["manifest_id"], unique=False)

    op.create_table(
        "link_reviews",
        sa.Column("review_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("evidence_ref", sa.String(length=256), nullable=False),
        sa.Column("doc_ref", sa.String(length=128), nullable=False),
        sa.Column("previous_status", sa.String(length=32), nullable=False),
        sa.Column("new_status", sa.String(length=32), nullable=False),
        sa.Column("reviewer_id", sa.String(length=64), nullable=False),
        sa.Column("reviewer_role", sa.String(length=64), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("review_id"),
    )
    op.create_index("ix_link_reviews_evidence_ref", "link_reviews", ["evidence_ref"], unique=False)
    op.create_index("ix_link_reviews_ref_id", "link_reviews", ["evidence_ref", "review_id"], unique=False)

    op.create_table(
        "eco_lifecycle",
        sa.Column("transition_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("eco_ref", sa.String(length=128), nullable=False),
        sa.Column("from_state", sa.String(length=32), nullable=True),
        sa.Column("to_state", sa.String(length=32), nullable=False),
        sa.Column("actor_id", sa.String(length=64), nullable=False),
        sa.Column("actor_role", sa.String(length=64), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("transition_id"),
    )
    op.create_index("ix_eco_lifecycle_eco_ref", "eco_lifecycle", ["eco_ref"], unique=False)
    op.create_index("ix_eco_lifecycle_ref_id", "eco_lifecycle", ["eco_ref", "transition_id"], unique=False)

    op.create_table(
        "impact_runs",
        sa.Column("run_id", sa.String(length=64), nullable=False),
        sa.Column("manifest_id", sa.String(length=32), nullable=False),
        sa.Column("eco_ref", sa.String(length=128), nullable=False),
        sa.Column("eco_content_hash", sa.String(length=64), nullable=False),
        sa.Column("build_id", sa.String(length=96), nullable=False),
        sa.Column("graph_checksum", sa.String(length=128), nullable=False),
        sa.Column("src_rules_version", sa.String(length=64), nullable=False),
        sa.Column("impact_rules_version", sa.String(length=64), nullable=False),
        sa.Column("status_high_water_mark", sa.Integer(), nullable=False),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("synthetic", sa.Boolean(), nullable=False),
        sa.Column("disclaimer", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["build_id"], ["graph_builds.build_id"]),
        sa.ForeignKeyConstraint(["manifest_id"], ["manifests.manifest_id"]),
        sa.PrimaryKeyConstraint("run_id"),
    )
    op.create_index("ix_impact_runs_eco_ref", "impact_runs", ["eco_ref"], unique=False)
    op.create_index("ix_impact_runs_manifest_id", "impact_runs", ["manifest_id"], unique=False)

    op.create_table(
        "ccb_decisions",
        sa.Column("decision_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("eco_ref", sa.String(length=128), nullable=False),
        sa.Column("run_id", sa.String(length=64), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("decided_by_id", sa.String(length=64), nullable=False),
        sa.Column("decided_by_role", sa.String(length=64), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["impact_runs.run_id"]),
        sa.PrimaryKeyConstraint("decision_id"),
    )
    op.create_index("ix_ccb_decisions_eco_ref", "ccb_decisions", ["eco_ref"], unique=False)
    op.create_index("ix_ccb_decisions_run_id", "ccb_decisions", ["run_id"], unique=False)

    op.create_table(
        "impact_findings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("run_id", sa.String(length=64), nullable=False),
        sa.Column("finding_id", sa.String(length=64), nullable=False),
        sa.Column("classification", sa.String(length=32), nullable=False),
        sa.Column("subject_key", sa.String(length=256), nullable=False),
        sa.Column("link_key", sa.String(length=128), nullable=True),
        sa.Column("evidence_ref", sa.String(length=256), nullable=False),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["impact_runs.run_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "finding_id", name="uq_run_finding_id"),
    )
    op.create_index("ix_impact_findings_run_id", "impact_findings", ["run_id"], unique=False)

    op.create_table(
        "finding_decisions",
        sa.Column("decision_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("run_id", sa.String(length=64), nullable=False),
        sa.Column("finding_id", sa.String(length=64), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("decided_by_id", sa.String(length=64), nullable=False),
        sa.Column("decided_by_role", sa.String(length=64), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["impact_runs.run_id"]),
        sa.PrimaryKeyConstraint("decision_id"),
    )
    op.create_index("ix_finding_decisions_run_id", "finding_decisions", ["run_id"], unique=False)

    op.create_table(
        "audit_events",
        sa.Column("event_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("actor_id", sa.String(length=64), nullable=False),
        sa.Column("actor_role", sa.String(length=64), nullable=False),
        sa.Column("subject", sa.String(length=256), nullable=False),
        sa.Column("details_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("event_id"),
    )
    op.create_index("ix_audit_events_event_type", "audit_events", ["event_type"], unique=False)

    op.create_table(
        "embeddings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("source_ref", sa.String(length=256), nullable=False),
        sa.Column("chunk_text", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(1536).with_variant(sa.JSON(), "sqlite"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_embeddings_source_ref", "embeddings", ["source_ref"], unique=False)

    ensure_append_only_triggers_on_conn(bind)


def downgrade() -> None:
    raise NotImplementedError("Append-only audit schema does not support destructive downgrade")
