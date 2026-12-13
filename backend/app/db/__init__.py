"""PostgreSQL + pgvector persistence layer (ADR-0001, ADR-0002, ADR-0004)."""

from app.db.engine import (
    APPEND_ONLY_TABLES,
    create_db_engine,
    ensure_append_only_triggers,
    ensure_append_only_triggers_on_conn,
    init_schema,
    init_schema_on_conn,
)
from app.db.models import Base
from app.db.stores import PostgresAuditStore, PostgresBuildStore, PostgresManifestStore

__all__ = [
    "APPEND_ONLY_TABLES",
    "Base",
    "PostgresAuditStore",
    "PostgresBuildStore",
    "PostgresManifestStore",
    "create_db_engine",
    "ensure_append_only_triggers",
    "ensure_append_only_triggers_on_conn",
    "init_schema",
    "init_schema_on_conn",
]
