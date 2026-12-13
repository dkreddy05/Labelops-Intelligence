"""Add impact_run_idempotency table for POST /impact-runs idempotency."""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0002_impact_run_idempotency"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "impact_run_idempotency",
        sa.Column("scope", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("claim_token", sa.String(length=64), nullable=False),
        sa.Column("run_id", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["impact_runs.run_id"]),
        sa.PrimaryKeyConstraint("scope", "idempotency_key"),
        sa.CheckConstraint("state IN ('IN_PROGRESS', 'COMPLETED')", name="ck_impact_run_idempotency_state"),
        sa.CheckConstraint(
            "(state = 'COMPLETED' AND run_id IS NOT NULL) OR (state = 'IN_PROGRESS' AND run_id IS NULL)",
            name="ck_impact_run_idempotency_state_run_id",
        ),
    )
    op.create_index("ix_impact_run_idempotency_run_id", "impact_run_idempotency", ["run_id"], unique=False)
    op.create_index("ix_impact_run_idempotency_expires_at", "impact_run_idempotency", ["expires_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_impact_run_idempotency_expires_at", table_name="impact_run_idempotency")
    op.drop_index("ix_impact_run_idempotency_run_id", table_name="impact_run_idempotency")
    op.drop_table("impact_run_idempotency")
